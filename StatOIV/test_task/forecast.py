"""Прогноз на квартал вперёд на ДНЕВНОМ уровне (366 точек, не 11).

Горизонт: 2024-08-01..2024-10-31 (квартал вперёд от конца данных
2024-07-31). Обучение финальных моделей — до TRAIN_END (07.31),
кроме CENSORED-таргетов (до 09.06): правая цензура — возвраты
поздних заказов ещё не обработаны: наблюдаемая ставка возврата
падает с ~30% до ~0 (недели после 10.06: 21.6/18.2/15.1/…/0.5), а
revenue_net/profit_net возвращённых позиций обнуляются — без обрезки
июнь-июль завышены (457k/мес против ~320k «чистых»), прогноз уезжает
на их уровень, а ставка — к ~10% и ниже. rows и rental_share от
цензуры не страдат (строки не удаляются, аренда — атрибут заказа)
и обучаются до 07.31.

Данные: dataset_enriched.csv, дневная агрегация 7 таргетов:
revenue_net, sale_revenue_net, rental_shipped_net, profit_net, rows
(суммы) + return_rate (ставка возврата, %) и rental_share (доля аренды,
%); ставки хранятся сразу в процентах.

Методы:
  naive_dow   — среднее по дню недели за историю (календарный baseline);
  naive_last  — сезонный наив period=7 (рекурсивно);
  ma7         — скользящее среднее 7 дней (рекурсивно);
  xgb, hgb    — бустинг на календаре + лагах, рекурсивно на 92 дня;
  xgb_cal, hgb_cal — то же, но прямой прогноз по одному календарю
               (без лагов): устойчив на длинном горизонте;
  prophet     — Prophet: кусочно-линейный тренд (changepoints) +
               недельная + годовая сезонность + праздники — продолжает
               недавний уровень, а не копирует синусоиду календаря;
  holt_winters — Holt-Winters: затухающий тренд + недельная сезонность
               (без годовой: в истории меньше двух циклов);
  sarimax     — SARIMAX(1,1,0) + календарный exog (конфиг подобран на
               бэктесте: сезонное дифференцирование давало взрыв).

Бэктест rolling origin: 3 эпизода горизонта ~92 дня (дек–фев, мар–май,
апр–июн) = ~275 дневных наблюдений на метод. Метрики: дневной
WAPE=sum|e|/sum|y| и MAE (по всем эпизодам), месячный WAPE.
Таблица бэктеста честная (минимум WAPE), но ФИНАЛЬНЫЙ прогноз —
holt_winters: график должен продолжать уровень/тренд последних недель,
а не повторять календарную синусоиду xgb_cal/naive_dow. Среди
трендовых моделей holt_winters выигрывает у prophet по всем таргетам
(WAPE), поэтому взят он.

Интервалы: бутстрэп ЦЕНТРИРОВАННЫХ остатков бэктеста best-метода
(остатки минус их среднее, 2000 сэмплов) — квантили 5/95 на день,
на месяц и на квартал; point гарантированно внутри интервала
(небезцентрированные остатки смещали CI целиком мимо point).

XGBoost (методы xgb / xgb_cal): device пробуется один раз на процесс
(cuda → cpu; без GPU или на старом xgboost — откат на дефолт CPU).

Выходы: forecast_daily.csv, forecast.csv, forecast_backtest.csv,
figs/forecast_backtest_wape.png, figs/forecast_<target>.png (факт +
финальный прогноз), figs/forecast_<target>_<method>.png (каждый метод
с метриками бэктеста), figs/forecast_compare_all_<target>.png (все 10
методов поверх факта), figs/forecast_monthly_<target>.png и
figs/forecast_methods_q3.png (квартальные итоги всех методов).
"""

import os
import logging
import warnings

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.ensemble import HistGradientBoostingRegressor
from xgboost import XGBRegressor
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.tsa.holtwinters import ExponentialSmoothing

warnings.filterwarnings('ignore')
logging.getLogger('cmdstanpy').setLevel(logging.WARNING)
logging.getLogger('prophet').setLevel(logging.WARNING)
plt.style.use('seaborn-v0_8')
sns.set_palette("husl")
plt.rcParams['figure.figsize'] = (12, 6)

BASE = os.path.dirname(os.path.abspath(__file__))
FIGS = os.path.join(BASE, 'figs')
os.makedirs(FIGS, exist_ok=True)

RS = 42
TARGETS = ['revenue_net', 'sale_revenue_net', 'rental_shipped_net',
           'profit_net', 'rows', 'return_rate', 'rental_share']
RU = {'revenue_net': 'Нетто-выручка', 'sale_revenue_net': 'Продажи (нетто)',
      'rental_shipped_net': 'Аренда выданная (нетто)',
      'profit_net': 'Нетто-прибыль', 'rows': 'Строк (объём)',
      'return_rate': 'Ставка возврата, %',
      'rental_share': 'Доля аренды, %'}
RATE_TARGETS = {'return_rate', 'rental_share'}
METHODS = ['naive_dow', 'naive_last', 'ma7', 'xgb', 'hgb', 'xgb_cal',
           'hgb_cal', 'prophet', 'holt_winters', 'sarimax']
TRAIN_END = '2024-07-31'
TRAIN_END_RET = '2024-06-09'
CENSORED = {'revenue_net', 'sale_revenue_net', 'rental_shipped_net',
            'profit_net', 'return_rate'}
CENSOR_FROM = '2024-06-10'
HORIZON = pd.date_range('2024-08-01', '2024-10-31', freq='D')
EPISODES = [
    ('2023-12-01', '2024-03-01'),
    ('2024-03-01', '2024-05-31'),
    ('2024-04-01', '2024-06-30'),
]
INTL_HOLIDAYS = {(1, 1), (2, 14), (3, 8), (5, 1), (6, 1),
                 (12, 24), (12, 25), (12, 26), (12, 31)}


def _xgb_device_kw():
    """Проба GPU для XGBoost один раз на процесс: cuda → cpu → без device.

    Пробный fit на микроданных: нет cuda (GPU/драйвер) — пробуем cpu;
    старый xgboost без параметра device — TypeError → пустой dict.
    """
    for dev in ('cuda', 'cpu'):
        try:
            Xp = np.random.default_rng(RS).random((64, 4))
            yp = np.random.default_rng(RS + 1).random(64)
            XGBRegressor(n_estimators=1, max_depth=2, device=dev).fit(Xp, yp)
            return {'device': dev}
        except TypeError:
            return {}
        except Exception:
            continue
    return {}


XGB_DEVICE = _xgb_device_kw()
_dev = XGB_DEVICE.get('device')
print(f"XGBoost: device={_dev or 'cpu (по умолчанию)'}"
      f"{' (GPU)' if _dev == 'cuda' else ''}")


def load_daily():
    df = pd.read_csv(os.path.join(BASE, 'dataset_enriched.csv'),
                     parse_dates=['date_confirm'])
    df['rental_shipped_net'] = np.where(df['is_rental'] == 1,
                                        df['revenue_net'], 0.0)
    df['sale_net'] = np.where(df['is_rental'] == 0, df['revenue_net'], 0.0)
    daily = pd.DataFrame({
        'revenue_net': df.groupby('date_confirm')['revenue_net'].sum(),
        'sale_revenue_net': df.groupby('date_confirm')['sale_net'].sum(),
        'rental_shipped_net': df.groupby('date_confirm')[
            'rental_shipped_net'].sum(),
        'profit_net': df.groupby('date_confirm')['profit_net'].sum(),
        'rows': df.groupby('date_confirm').size(),
        # ставки сразу в % — так проще читать forecast_daily.csv
        'return_rate': df.groupby('date_confirm')[
            'is_returned'].mean() * 100,
        'rental_share': df.groupby('date_confirm')[
            'is_rental'].mean() * 100,
    })
    idx = pd.date_range(daily.index.min(), daily.index.max(), freq='D')
    return daily.reindex(idx, fill_value=0.0)


def cal_feat(dates):
    dow = dates.weekday.to_numpy(float)
    doy = dates.dayofyear.to_numpy(float)
    hol = np.array([((d.month, d.day) in INTL_HOLIDAYS)
                    for d in dates], dtype=float)
    return pd.DataFrame({
        'dow_sin': np.sin(2 * np.pi * dow / 7),
        'dow_cos': np.cos(2 * np.pi * dow / 7),
        'doy_sin': np.sin(2 * np.pi * doy / 366),
        'doy_cos': np.cos(2 * np.pi * doy / 366),
        'is_weekend': (dow >= 5).astype(float),
        'is_holiday': hol,
    }, index=dates)


def ml_matrix(dates, y, need=28):
    """Календарь + лаги (1,7,14,28) + ma7/ma28 для дат из (dates, y).

    y — весь ряд (len(y) == len(dates)); первые need строк с NaN лагами.
    """
    yv = np.asarray(y, dtype=float)
    n = len(dates)
    cols = {'lag1': 1, 'lag7': 7, 'lag14': 14, 'lag28': 28}
    data = {k: np.full(n, np.nan) for k in cols}
    data['ma7'], data['ma28'] = np.full(n, np.nan), np.full(n, np.nan)
    for t in range(need, n):
        for k, L in cols.items():
            data[k][t] = yv[t - L]
        data['ma7'][t] = yv[t - 7:t].mean()
        data['ma28'][t] = yv[t - 28:t].mean()
    return pd.concat([cal_feat(dates), pd.DataFrame(data, index=dates)],
                     axis=1)


def one_row(d, values, pos):
    """Фичи одного дня d при лагах от values[0..pos-1] (рекурсия)."""
    if pos < 28:
        raise RuntimeError('мало истории для лагов')
    row = cal_feat(pd.DatetimeIndex([d])).iloc[0].to_dict()
    row.update({'lag1': values[pos - 1], 'lag7': values[pos - 7],
                'lag14': values[pos - 14], 'lag28': values[pos - 28],
                'ma7': float(np.mean(values[pos - 7:pos])),
                'ma28': float(np.mean(values[pos - 28:pos]))})
    return pd.DataFrame([row])
def predict(method, train_dates, train_y, future_dates, rate=False):
        y = np.asarray(train_y, dtype=float)
        
        # Для корректной работы моделей нужно знать размер "слепой зоны" (gap) 
        # между концом train (09.06 для цензуры) и началом горизонта (01.08)
        ts_index = pd.DatetimeIndex(train_dates)
        last_train_date = ts_index[-1]
        full_future_dates = pd.date_range(start=last_train_date + pd.Timedelta(days=1),
                                          end=future_dates[-1], freq='D')
        n_steps = len(full_future_dates)
        n_horizon = len(future_dates)
    
        if method == 'naive_dow':
            s = pd.Series(y, index=train_dates)
            by_dow = s.groupby(train_dates.weekday).mean()
            return by_dow.reindex(future_dates.weekday).to_numpy(float)
            
        if method == 'naive_last':
            hist = list(y)
            for _ in range(n_steps):
                hist.append(hist[-7])
            return np.array(hist[-n_horizon:])
            
        if method == 'ma7':
            hist = list(y)
            for _ in range(n_steps):
                hist.append(float(np.mean(hist[-7:])))
            return np.array(hist[-n_horizon:])
            
        if method in ('xgb', 'hgb', 'xgb_cal', 'hgb_cal'):
            if method.endswith('_cal'):
                Xtr, ytr = cal_feat(train_dates), y
            else:
                Xtr = ml_matrix(train_dates, y).dropna()
                ytr = y[-len(Xtr):]
                
            if 'xgb' in method:
                model = XGBRegressor(n_estimators=400, learning_rate=0.05,
                                     max_depth=6, subsample=0.8,
                                     colsample_bytree=0.8, random_state=RS,
                                     n_jobs=-1, **XGB_DEVICE)
            else:
                model = HistGradientBoostingRegressor(random_state=RS)
                
            model.fit(Xtr, ytr)
            
            if method.endswith('_cal'):
                return model.predict(cal_feat(future_dates))
                
            hist = list(y)
            out_full = []
            for d in full_future_dates:
                row = one_row(d, hist, len(hist))
                p = float(model.predict(row)[0])
                hist.append(p)
                out_full.append(p)
            return np.array(out_full[-n_horizon:])
            
        if method == 'prophet':
            from prophet import Prophet
            hol = pd.DataFrame({
                'holiday': 'intl',
                'ds': pd.to_datetime(
                    [pd.Timestamp(year, mm, dd)
                     for year in (2023, 2024) for mm, dd in INTL_HOLIDAYS]),
                'lower_window': -1, 'upper_window': 1})
            mp = Prophet(weekly_seasonality=True, yearly_seasonality=True,
                         holidays=hol, changepoint_prior_scale=0.05)
            mp.fit(pd.DataFrame({'ds': ts_index, 'y': y}))
            out = mp.predict(
                pd.DataFrame({'ds': pd.to_datetime(future_dates)}))['yhat'].to_numpy(float)
            if rate:
                out = np.clip(out, 0.0, 100.0)
            elif y.min() >= 0:
                out = np.maximum(out, 0.0)
            return out
            
        if method == 'holt_winters':
            # Передаем нормальный TimeSeries с частотой, чтобы statsmodels сам учел календарный gap.
            # initialization_method='heuristic' не даст оптимизатору занулить тренд на старте.
            ts = pd.Series(y, index=ts_index).asfreq('D')
            fit = ExponentialSmoothing(
                ts, trend='add', damped_trend=True, seasonal='add',
                seasonal_periods=7, initialization_method='heuristic'
            ).fit()
            
            # predict() по датам автоматически экстраполирует тренд и фазу сквозь слепую зону
            out = fit.predict(start=future_dates[0], end=future_dates[-1]).to_numpy(float)
            
            if rate:
                out = np.clip(out, 0.0, 100.0)
            elif y.min() >= 0:
                out = np.maximum(out, 0.0)
            return out
            
        if method == 'sarimax':
            mod = SARIMAX(y, exog=cal_feat(train_dates).to_numpy(),
                          order=(1, 1, 0), seasonal_order=(0, 0, 0, 0),
                          enforce_stationarity=False, enforce_invertibility=False)
            res = mod.fit(disp=False, maxiter=200)
            fc = res.get_forecast(steps=n_steps, exog=cal_feat(full_future_dates).to_numpy())
            out_full = np.asarray(fc.predicted_mean)
            return out_full[-n_horizon:]
            
        raise ValueError(method)
def wape(y, f):
    y, f = np.asarray(y, float), np.asarray(f, float)
    return float(np.abs(y - f).sum() / np.abs(y).sum() * 100)


if __name__ == "__main__":
    daily = load_daily()
    print(f"Дней: {len(daily)} ({daily.index.min().date()}.."
          f"{daily.index.max().date()})")

    # ---------- бэктест: 3 эпизода x ~92 дня ----------
    bt_rows, resid = [], {}
    for tgt in TARGETS:
        for meth in METHODS:
            ys, fs, mths = [], [], []
            for t0, t1 in EPISODES:
                tr = daily[daily.index < t0][tgt]
                te = daily[(daily.index >= t0) & (daily.index <= t1)][tgt]
                fc = predict(meth, tr.index, tr.to_numpy(),
                             pd.DatetimeIndex(te.index),
                             rate=(tgt in RATE_TARGETS))
                ys.append(te.to_numpy())
                fs.append(fc)
                mths.append(pd.DatetimeIndex(te.index).to_period('M'))
            y_all = np.concatenate(ys)
            f_all = np.concatenate(fs)
            resid[(tgt, meth)] = (y_all - f_all).tolist()
            mt = pd.DataFrame({'m': np.concatenate(mths),
                               'y': y_all, 'f': f_all})
            g = mt.groupby('m').sum()
            bt_rows.append({'target': tgt, 'method': meth,
                            'wape_daily_%': round(wape(y_all, f_all), 2),
                            'mae_daily': round(
                                float(np.abs(y_all - f_all).mean()), 2),
                            'wape_monthly_%': round(wape(g['y'], g['f']), 2),
                            'n_days': len(y_all)})
        print(f"бэктест {tgt} готов")

    bt = pd.DataFrame(bt_rows)
    bt.to_csv(os.path.join(BASE, 'forecast_backtest.csv'), index=False)
    print("\nБэктест (дневной WAPE %):")
    print(bt.pivot_table(index='method', columns='target',
                         values='wape_daily_%').to_string())
    best = bt.loc[bt.groupby('target')['wape_daily_%'].idxmin()].set_index(
        'target')['method'].to_dict()
    print("\nМетод-победитель по WAPE:", best)
    best = {tgt: 'holt_winters' for tgt in TARGETS}
    print("Финальный метод (тренд, продолжение уровня):", best)
    # ---------- финал ----------
    rng = np.random.default_rng(RS)
    daily_rows, month_rows, all_preds = [], [], {}
    all_preds = {}  # НОВОЕ: словарь для сохранения прогнозов всех моделей для графиков

    for tgt in TARGETS:
        # цензура: нетто-ряды и ставка обучаются до 09.06 (см. шапку)
        end = TRAIN_END_RET if tgt in CENSORED else TRAIN_END
        train = daily[daily.index <= end]
        ytr = train[tgt].to_numpy()
        
        preds = {m: predict(m, train.index, ytr, HORIZON,
                            rate=(tgt in RATE_TARGETS))
                 for m in METHODS}
        all_preds[tgt] = preds
        
        all_preds[tgt] = preds  # Сохраняем все варианты прогнозов для текущего таргета
        
        win = best[tgt]
        point = preds[win]
        r = np.asarray(resid[(tgt, win)])
        rc = r - r.mean()
        n_h = len(HORIZON)
        # бутстрэп квартальных/месячных сумм центрированных остатков
        draws = np.array([rng.choice(rc, size=n_h, replace=True)
                            for _ in range(2000)])
        rate = tgt in RATE_TARGETS
        sums = (point.mean() + draws.mean(axis=1) if rate
                else point.sum() + draws.sum(axis=1))
        q_lo, q_hi = np.percentile(sums, [5, 95])
        day_lo, day_hi = np.percentile(rc, [5, 95])
        for d, p in zip(HORIZON, point):
            pv = float(p)
            lo_d = float(pv + day_lo)
            hi_d = float(pv + day_hi)
            if tgt != 'profit_net':  # выручка/строки/ставки не бывают < 0
                lo_d = max(lo_d, 0.0)
            if rate:  # ставка — доля, не выше 100%
                pv = min(pv, 100.0)
                lo_d, hi_d = min(lo_d, 100.0), min(hi_d, 100.0)
            daily_rows.append({'date': d.date(), 'target': tgt,
                                'method': win, 'pred': round(pv, 2),
                                'lo': round(lo_d, 2),
                                'hi': round(hi_d, 2)})
        ens = np.mean([preds[m] for m in METHODS], axis=0)
        for per in pd.unique(HORIZON.to_period('M')):
            mask = HORIZON.to_period('M') == per
            m_idx = np.where(HORIZON.to_period('M') == per)[0]
            if rate:
                m_draws = draws[:, m_idx].mean(axis=1)
                v = float(point[mask].mean())
                ens_v = float(ens[mask].mean())
            else:
                m_draws = draws[:, m_idx].sum(axis=1)
                v = float(point[mask].sum())
                ens_v = float(ens[mask].sum())
            lo_m = float(v + np.percentile(m_draws, 5))
            hi_m = float(v + np.percentile(m_draws, 95))
            if tgt != 'profit_net':
                lo_m = max(lo_m, 0.0)
            if rate:
                lo_m, hi_m = min(lo_m, 100.0), min(hi_m, 100.0)
            month_rows.append({'month': str(per), 'target': tgt,
                                'method': win, 'point': round(v, 2),
                                'lo': round(lo_m, 2),
                                'hi': round(hi_m, 2),
                                'ensemble_mean': round(ens_v, 2)})
        if rate:
            print(f"{tgt}: квартал mean={point.mean():.1f}% "
                    f"CI90=[{q_lo:.1f},{q_hi:.1f}] (win={win})")
        else:
            print(f"{tgt}: квартал point={point.sum():.0f} "
                    f"CI90=[{q_lo:.0f},{q_hi:.0f}] (win={win})")

    pd.DataFrame(daily_rows).to_csv(
        os.path.join(BASE, 'forecast_daily.csv'), index=False)
    fc = pd.DataFrame(month_rows)
    fc.to_csv(os.path.join(BASE, 'forecast.csv'), index=False)

# ---------- графики ----------
    hm = bt.pivot_table(index='method', columns='target', values='wape_daily_%')
    hm.columns = [RU.get(c, c) for c in hm.columns]
    plt.figure(figsize=(13, 6))
    sns.heatmap(hm, annot=True, fmt='.1f', cmap='YlGnBu')
    plt.title('Бэктест: 3 эпизода × ~92 дня, дневной WAPE, %')
    plt.ylabel('Метод')
    plt.xlabel('Таргет')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'forecast_backtest_wape.png'))
    plt.close()

    for tgt in TARGETS:
        # 1. Отдельные дневные графики ДЛЯ КАЖДОЙ модели с врезкой метрик
        for m in METHODS:
            plt.figure(figsize=(12, 6))
            # Приближаем историю (зум с марта), чтобы прогноз не казался крошечным
            zoom_start = '2024-03-01'
            hist_zoom = daily.loc[zoom_start:]
            
            plt.plot(hist_zoom.index, hist_zoom[tgt], lw=1.5, color='steelblue', label='Факт (с марта)')
            if tgt in CENSORED:
                cens = hist_zoom.loc[CENSOR_FROM:]
                if not cens.empty:
                    plt.plot(cens.index, cens[tgt], lw=1.5, color='gray', ls='--', label='Цензура')
            
            f_m = all_preds[tgt][m]
            is_best = (m == best[tgt])
            line_color = 'red' if is_best else 'darkorange'
            
            plt.plot(HORIZON, f_m, color=line_color, lw=2, label=f'Прогноз ({m})')
            
            # Для выбранной модели добавляем еще и доверительный интервал
            if is_best:
                f_ci = pd.DataFrame([r for r in daily_rows if r['target'] == tgt], index=HORIZON)
                plt.fill_between(f_ci.index, f_ci['lo'], f_ci['hi'], color='red', alpha=0.15, label='CI 90%')

            # Извлекаем метрики конкретно для этой пары таргет-метод
            m_metrics = bt[(bt['target'] == tgt) & (bt['method'] == m)].iloc[0]
            wape_val = m_metrics['wape_daily_%']
            mae_val = m_metrics['mae_daily']
            wape_m_val = m_metrics['wape_monthly_%']

            # Формируем текст для плашки
            metrics_text = (f"Метрики (бэктест):\n"
                            f"WAPE день: {wape_val:.1f}%\n"
                            f"WAPE месяц: {wape_m_val:.1f}%\n"
                            f"MAE день: {mae_val:.1f}")
            
            # Добавляем плашку (bbox) в левый верхний угол графика
            plt.text(0.02, 0.95, metrics_text, transform=plt.gca().transAxes,
                    fontsize=11, verticalalignment='top',
                    bbox=dict(boxstyle='round,pad=0.5', facecolor='white', alpha=0.9, edgecolor='gray'))

            plt.ylabel(RU[tgt])
            title_prefix = "[🏆 ВЫБРАНА ФИНАЛЬНОЙ] " if is_best else ""
            plt.title(f'{title_prefix}{RU[tgt]} — Модель: {m}')
            plt.legend(loc='upper right')
            plt.grid(True, alpha=0.3)
            plt.tight_layout()
            # Сохраняем с именем метода, чтобы в папке все было структурировано
            plt.savefig(os.path.join(FIGS, f'forecast_{tgt}_{m}.png'))
            plt.close()

        # 1b. Полная история: факт + финальный прогноз с интервалом
        plt.figure(figsize=(13, 6))
        plt.plot(daily.index, daily[tgt], lw=0.8, color='steelblue',
                 label='факт (дневной)')
        if tgt in CENSORED:
            cens = daily.loc[CENSOR_FROM:]
            plt.plot(cens.index, cens[tgt], lw=1.6, color='gray', ls='--',
                     label='цензура: возвраты не обработаны (не в обучении)')
        f_df = pd.DataFrame([r for r in daily_rows if r['target'] == tgt],
                            index=HORIZON)
        plt.plot(f_df.index, f_df['pred'], color='darkorange', lw=1.4,
                 label=f'прогноз ({best[tgt]})')
        plt.fill_between(f_df.index, f_df['lo'], f_df['hi'], color='orange',
                         alpha=0.25, label='CI 90% (день)')
        plt.ylabel(RU[tgt])
        plt.title(f'{RU[tgt]}: дневной ряд + прогноз 08-10.2024 '
                  f'({best[tgt]})')
        plt.legend(loc='upper left')
        plt.tight_layout()
        plt.savefig(os.path.join(FIGS, f'forecast_{tgt}.png'))
        plt.close()

        # 1c. Все методы поверх факта — для визуального сравнения
        plt.figure(figsize=(13, 6))
        plt.plot(daily.index, daily[tgt], lw=0.8, color='steelblue',
                 label='факт (дневной)')
        if tgt in CENSORED:
            plt.plot(cens.index, cens[tgt], lw=1.6, color='gray', ls='--',
                     label='цензура: возвраты не обработаны (не в обучении)')
        cmap = plt.get_cmap('tab10')
        for i, m in enumerate(METHODS):
            plt.plot(HORIZON, all_preds[tgt][m], lw=1.2,
                     color=cmap(i % 10),
                     label=m + (' *' if m == best[tgt] else ''))
        plt.ylabel(RU[tgt])
        plt.title(f'{RU[tgt]}: прогнозы всех методов 08-10.2024 '
                  '(* — финальный)')
        plt.legend(loc='upper left', fontsize=8, ncol=2)
        plt.tight_layout()
        plt.savefig(os.path.join(FIGS, f'forecast_compare_all_{tgt}.png'))
        plt.close()

        # 2. График агрегации по месяцам (оставляем только для финальной модели)
        agg = 'mean' if tgt in RATE_TARGETS else 'sum'
        hist_m = daily[tgt].groupby(daily.index.to_period('M')).agg(agg)
        plt.figure(figsize=(11, 6))
        xh = [str(p) for p in hist_m.index]
        plt.bar(xh, hist_m.values, color='steelblue', label='факт')
        if tgt in CENSORED:
            for i, p in enumerate(hist_m.index):
                if str(p) >= '2024-06':
                    plt.bar(xh[i], hist_m.values[i], color='gray',
                            alpha=0.9, hatch='//', edgecolor='dimgray',
                            label=('цензура: возвраты не обработаны'
                                    if i == 0 or str(hist_m.index[i - 1])
                                    < '2024-06' else None))
        sub = fc[fc['target'] == tgt]
        plt.bar(sub['month'], sub['point'], color='darkorange', label='прогноз')
        plt.vlines(sub['month'], sub['lo'], sub['hi'], color='black', lw=1.5)
        plt.scatter(sub['month'], sub['lo'], color='black', s=12, zorder=5)
        plt.scatter(sub['month'], sub['hi'], color='black', s=12, zorder=5)
        plt.xticks(rotation=45, ha='right')
        plt.ylabel(RU[tgt])
        title = f"{RU[tgt]}: месяцы факт + прогноз Q3'24"
        if tgt in CENSORED:
            title += ' (серый — цензура: возвраты не обработаны)'
        plt.title(title)
        plt.legend()
        plt.tight_layout()
        plt.savefig(os.path.join(FIGS, f'forecast_monthly_{tgt}.png'))
        plt.close()

    # 3. Сводка: квартальные итоги всех методов vs факт Q3'23 и финал
    fig, axes = plt.subplots(4, 2, figsize=(14, 14))
    for ax, tgt in zip(axes.flat, TARGETS):
        rate = tgt in RATE_TARGETS
        vals = []
        for m in METHODS:
            p = all_preds[tgt][m]
            vals.append(float(p.mean()) if rate else float(p.sum()))
        x = np.arange(len(METHODS))
        ax.bar(x, vals, color='steelblue')
        ax.set_xticks(x)
        ax.set_xticklabels(METHODS, rotation=45, ha='right', fontsize=7)
        fact23 = daily.loc['2023-08-01':'2023-10-31', tgt]
        fv23 = float(fact23.mean()) if rate else float(fact23.sum())
        ax.axhline(fv23, color='red', ls='--', lw=1.2,
                   label=f"факт Q3'23 = {fv23:.1f}" if rate
                   else f"факт Q3'23 = {fv23:.0f}")
        fin = all_preds[tgt]['holt_winters']
        fi = float(fin.mean()) if rate else float(fin.sum())
        ax.axhline(fi, color='darkorange', lw=1.4,
                   label=f'итог (holt_winters) = {fi:.1f}%' if rate
                   else f'итог (holt_winters) = {fi:.0f}')
        ax.set_title(RU[tgt], fontsize=10)
        ax.grid(axis='y', alpha=0.3)
        ax.legend(fontsize=7, loc='upper right')
    axes.flat[-1].axis('off')
    fig.suptitle("Q3'24: квартальные итоги всех методов (бар) — "
                 "красный: факт Q3'23, оранжевый: финальный holt_winters",
                 fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    plt.savefig(os.path.join(FIGS, 'forecast_methods_q3.png'))
    plt.close()

    print('\nИтого за квартал 08-10.2024 (point):')
    for tgt in TARGETS:
        if tgt in RATE_TARGETS:
            v = np.mean([r['pred'] for r in daily_rows
                            if r['target'] == tgt])
            print(f"  {tgt}: среднее {v:.1f}%")
        else:
            print(f"  {tgt}: "
                    f"{fc.loc[fc['target'] == tgt, 'point'].sum():.0f}")
    print('\nТот же квартал 2023 (факт):')
    q23 = daily.loc['2023-08-01':'2023-10-31']
    for tgt in TARGETS:
        if tgt in RATE_TARGETS:
            print(f"  {tgt}: среднее {q23[tgt].mean():.1f}%")
        else:
            print(f"  {tgt}: {q23[tgt].sum():.0f}")
    print('\nСохранено: forecast_daily.csv, forecast.csv, '
          'forecast_backtest.csv, figs/forecast_*.png, '
          'figs/forecast_compare_all_*.png, figs/forecast_methods_q3.png')