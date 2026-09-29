"""Скрытые зависимости: Feature Importance (с учителем) + снижение размерности.

Блок A — важность признаков:
  регрессия profit_net / revenue_net (RF, HistGradientBoosting, XGBoost),
  классификация is_returned (те же три; два варианта — со всеми фичами и без
  is_rental, иначе аренда с Cramer's V=0.74 забивает всё остальное).
  MDI-важность + permutation importance + PDP/ICE для топ-признаков.
Блок B — снижение размерности:
  PCA (scree, нагрузки, biplot), t-SNE и UMAP с раскраской по
  status / is_rental / кластерам KMeans из cluster.py (прогон A).

Защита от leakage: из фичей исключены прямые функции таргетов
(revenue, profit, revenue_net, profit_net, is_returned, status),
идентификаторы (order_id, product_id), сырые дата/месяц/квартал
(месяц — только sin/cos). Июль 2024 исключён из обучения с учителем:
возвраты за него цензурированы справа (4% вместо ~30%).
Сплит временной: train 2023-08..2024-04, holdout 2024-05..2024-06.
XGBoost: device пробуется один раз на процесс (cuda → cpu, при отсутствии
GPU или старом xgboost без параметра device — откат на дефолт CPU).
Headless: только savefig в figs/, таблицы — в CSV.
"""

import os

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns

from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
from sklearn.ensemble import (RandomForestRegressor, RandomForestClassifier,
                              HistGradientBoostingRegressor,
                              HistGradientBoostingClassifier)
from sklearn.inspection import permutation_importance, PartialDependenceDisplay
from sklearn.metrics import (r2_score, mean_absolute_error, roc_auc_score,
                             average_precision_score, f1_score)
from xgboost import XGBRegressor, XGBClassifier

try:
    import umap

    HAS_UMAP = True
except ImportError:
    HAS_UMAP = False

pd.set_option("display.max_columns", None)
plt.style.use('seaborn-v0_8')
sns.set_palette("husl")
plt.rcParams['figure.figsize'] = (10, 6)

BASE = os.path.dirname(os.path.abspath(__file__))
FIGS = os.path.join(BASE, 'figs')
os.makedirs(FIGS, exist_ok=True)

RS = 42
rng = np.random.default_rng(RS)


def _xgb_device_kw():
    """Проба GPU для XGBoost один раз на процесс: cuda → cpu → без device.

    Пробный fit на микроданных: если cuda недоступна (нет GPU/драйвера) —
    пробуем cpu; на старом xgboost параметр device не существует
    (TypeError) — возвращаем пустой dict, конструктор вызывается без device.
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

# Подписи для графиков/отчётов: на графиках и в заголовках — по-русски,
# без имён колонок (is_rental, profit_net и т.п.).
RU_TGT = {'profit_net': 'Прибыль (нетто)', 'revenue_net': 'Выручка (нетто)',
          'is_returned': 'Возврат',
          'is_returned_norental': 'Возврат (без аренды)'}
RU_FEAT = {
    'price': 'Цена за единицу',
    'count': 'Количество',
    'profit_per_item': 'Прибыль на единицу',
    'is_rental': 'Аренда',
    'weekday': 'День недели',
    'is_weekend': 'Выходной',
    'is_holiday_intl': 'Праздник',
    'basket_size': 'Позиций в заказе',
    'order_revenue': 'Сумма заказа',
    'order_profit': 'Прибыль заказа',
    'month_sin': 'Месяц (синус)',
    'month_cos': 'Месяц (косинус)',
    'season_winter': 'Сезон: зима',
    'season_spring': 'Сезон: весна',
    'season_summer': 'Сезон: лето',
    'season_autumn': 'Сезон: осень',
}
STATUS_RU = {'Shipped': 'Отправлен', 'Returned': 'Возврат'}


def ru_feat(name):
    return RU_FEAT.get(name, name)


def build_features(df):
    """Матрица фичей без leakage + циклический месяц + one-hot сезона."""
    df = df.copy()
    df['date_confirm'] = pd.to_datetime(df['date_confirm'])
    m = df['date_confirm'].dt.month.to_numpy()
    df['month_sin'] = np.sin(2 * np.pi * m / 12)
    df['month_cos'] = np.cos(2 * np.pi * m / 12)
    season_d = pd.get_dummies(df['season'], prefix='season').astype(int)
    feats = pd.concat([df[['price', 'count', 'profit_per_item', 'is_rental',
                           'weekday', 'is_weekend', 'is_holiday_intl',
                           'basket_size', 'order_revenue', 'order_profit',
                           'month_sin', 'month_cos']],
                       season_d], axis=1)
    # float для всех: PDP в sklearn>=1.9 не принимает int-колонки
    return feats.astype(float)


def mdi_of(model):
    if hasattr(model, 'feature_importances_'):
        return np.asarray(model.feature_importances_, dtype=float)
    return np.full(len(model.feature_names_in_), np.nan)


def run_regression(name, y, X_tr, y_tr, X_te, y_te, feat_names, imp_rows):
    models = {
        'RF': RandomForestRegressor(n_estimators=200, n_jobs=-1,
                                    random_state=RS),
        'HGB': HistGradientBoostingRegressor(random_state=RS),
        'XGB': XGBRegressor(n_estimators=300, learning_rate=0.05, max_depth=6,
                            subsample=0.8, colsample_bytree=0.8,
                            n_jobs=-1, random_state=RS, **XGB_DEVICE),
    }
    print(f"\n=== Регрессия {RU_TGT.get(name, name)} "
          f"(train={len(X_tr)}, test={len(X_te)}) ===")
    for mname, model in models.items():
        model.fit(X_tr, y_tr)
        pred = model.predict(X_te)
        r2 = r2_score(y_te, pred)
        mae = mean_absolute_error(y_te, pred)
        print(f"{mname}: R2={r2:.4f} MAE={mae:.2f}")
        mdi = mdi_of(model)
        # permutation на сэмпле holdout (скорость), scoring=R2
        idx = rng.choice(len(X_te), size=min(10000, len(X_te)),
                         replace=False)
        y_arr = np.asarray(y_te)
        # n_jobs=1: большой RF не пролезает в pickle воркеров (квота диска)
        perm = permutation_importance(model, X_te.iloc[idx], y_arr[idx],
                                      n_repeats=5, random_state=RS, n_jobs=1)
        for f, m, p in zip(feat_names, mdi, perm.importances_mean):
            imp_rows.append({'target': name, 'model': mname, 'feature': f,
                             'mdi': m, 'perm': p})
    return models


def run_classification(name, y, X_tr, y_tr, X_te, y_te, feat_names, imp_rows):
    models = {
        'RF': RandomForestClassifier(n_estimators=200, n_jobs=-1,
                                     random_state=RS),
        'HGB': HistGradientBoostingClassifier(random_state=RS),
        'XGB': XGBClassifier(n_estimators=300, learning_rate=0.05, max_depth=6,
                             subsample=0.8, colsample_bytree=0.8,
                             n_jobs=-1, random_state=RS,
                             eval_metric='logloss', **XGB_DEVICE),
    }
    print(f"\n=== Классификация {RU_TGT.get(name, name)} "
          f"(train={len(X_tr)}, test={len(X_te)}, "
          f"доля positive в тесте={y_te.mean():.3f}) ===")
    for mname, model in models.items():
        model.fit(X_tr, y_tr)
        proba = model.predict_proba(X_te)[:, 1]
        pred = (proba >= 0.5).astype(int)
        print(f"{mname}: ROC-AUC={roc_auc_score(y_te, proba):.4f} "
              f"PR-AUC={average_precision_score(y_te, proba):.4f} "
              f"F1={f1_score(y_te, pred):.4f}")
        mdi = mdi_of(model)
        idx = rng.choice(len(X_te), size=min(10000, len(X_te)),
                         replace=False)
        y_arr = np.asarray(y_te)
        # n_jobs=1: см. выше (pickle большого RF упирается в квоту диска)
        perm = permutation_importance(model, X_te.iloc[idx], y_arr[idx],
                                      n_repeats=5, random_state=RS, n_jobs=1,
                                      scoring='roc_auc')
        for f, m, p in zip(feat_names, mdi, perm.importances_mean):
            imp_rows.append({'target': name, 'model': mname, 'feature': f,
                             'mdi': m, 'perm': p})
    return models


def plot_importance(imp, target, fname):
    sub = imp[imp['target'] == target].copy()
    # нормируем MDI и perm внутри каждой модели для сопоставимости
    for col in ['mdi', 'perm']:
        sub[col] = sub.groupby('model')[col].transform(
            lambda s: s / s.sum() if s.sum() > 0 else s)
    order = sub.groupby('feature')['perm'].mean().sort_values(
        ascending=False).index
    fig, axes = plt.subplots(1, 2, figsize=(16, max(6, 0.45 * len(order))))
    for ax, col, title in zip(axes, ['mdi', 'perm'],
                              ['MDI (встроенная)', 'Permutation']):
        piv = sub.pivot_table(index='feature', columns='model', values=col)
        piv = piv.reindex(order)
        piv.index = [ru_feat(f) for f in piv.index]
        piv.plot(kind='barh', ax=ax)
        ax.set_title(f'{RU_TGT.get(target, target)}: {title}')
        ax.set_xlabel('нормированная важность')
        ax.set_ylabel('Признак')
        ax.legend(title='Модель')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, fname))
    plt.close()
    top = list(order[:5])
    print(f"Топ-5 «{RU_TGT.get(target, target)}» по permutation: "
          f"{', '.join(ru_feat(f) for f in top)}")
    return top


def pdp_ice_binary(model, X, features, n_ice=2000):
    """Ручной PDP + ICE для бинарного классификатора.

    Замена PartialDependenceDisplay для классификатора: в sklearn 1.6
    from_estimator падает на одиночном бинарном признаке (эвристика
    shape[0] == 2 путает 2 точки сетки с 2 классами). Считаем напрямую:
    P(positive) при подмене признака значением сетки. Сетка как в sklearn:
    уникальные значения (<100) либо 100 точек между 5/95 перцентилями.
    Возвращает {признак: (grid, pdp_mean, ice (G, n))}.
    """
    sub = X.sample(n=min(n_ice, len(X)), random_state=RS)
    out = {}
    for feat in features:
        col = sub[feat].to_numpy()
        uniq = np.unique(col)
        if len(uniq) < 100:
            grid = uniq
        else:
            lo, hi = np.percentile(col, [5, 95])
            grid = np.linspace(lo, hi, num=100)
        ice = np.stack([model.predict_proba(
            sub.assign(**{feat: float(v)}))[:, 1] for v in grid])
        out[feat] = (grid, ice.mean(axis=1), ice)
    return out


if __name__ == "__main__":
    # --- Чтение данных, фичи и временной сплит ---
    df = pd.read_csv(os.path.join(BASE, 'dataset_enriched.csv'))
    df['date_confirm'] = pd.to_datetime(df['date_confirm'])
    print(f"Строк: {len(df)}, период: {df['date_confirm'].min().date()} -> "
          f"{df['date_confirm'].max().date()}")

    X = build_features(df)
    feat_names = list(X.columns)
    print("Фичи:", feat_names)

    # Июль 2024 — вон (цензура возвратов); временной сплит
    learn = df[df['date_confirm'] < '2024-07-01'].reset_index(drop=True)
    XL = X.loc[learn.index]
    tr_mask = learn['date_confirm'] < '2024-05-01'
    te_mask = ~tr_mask
    print(f"Обучение с учителем: train={int(tr_mask.sum())} "
          f"(08.23-04.24), holdout={int(te_mask.sum())} (05-06.24)")

    imp_rows = []
    reg_models = {}
    for tgt in ['profit_net', 'revenue_net']:
        reg_models[tgt] = run_regression(
            tgt, learn[tgt].to_numpy(),
            XL[tr_mask], learn.loc[tr_mask, tgt].to_numpy(),
            XL[te_mask], learn.loc[te_mask, tgt].to_numpy(),
            feat_names, imp_rows)

    # --- Классификация возвратов и сохранение важности ---
    y_ret = learn['is_returned'].to_numpy()
    clf_full = run_classification(
        'is_returned', y_ret, XL[tr_mask], y_ret[tr_mask],
        XL[te_mask], y_ret[te_mask], feat_names, imp_rows)
    # вариант без is_rental — вытащить вторичные факторы
    no_rent = [c for c in feat_names if c != 'is_rental']
    clf_norent = run_classification(
        'is_returned_norental', y_ret, XL[tr_mask][no_rent], y_ret[tr_mask],
        XL[te_mask][no_rent], y_ret[te_mask], no_rent, imp_rows)

    imp = pd.DataFrame(imp_rows)
    imp.to_csv(os.path.join(BASE, 'hidden_importance.csv'), index=False)
    print("\nСохранено: hidden_importance.csv")

    # --- Графики: важность ---
    top_profit = plot_importance(imp, 'profit_net',
                                 'hidden_importance_profit.png')
    plot_importance(imp, 'revenue_net', 'hidden_importance_revenue.png')
    plot_importance(imp, 'is_returned', 'hidden_importance_return.png')
    plot_importance(imp, 'is_returned_norental',
                    'hidden_importance_return_norental.png')

    # --- PDP/ICE для топ-3 profit_net (HGB) и топ-2 возврата (HGB, full) ---
    hgb_profit = reg_models['profit_net']['HGB']
    disp = PartialDependenceDisplay.from_estimator(
        hgb_profit, XL[te_mask],
        features=[feat_names.index(f) for f in top_profit[:3]],
        feature_names=[ru_feat(f) for f in feat_names], kind='both',
        subsample=2000, random_state=RS, n_jobs=-1)
    disp.figure_.suptitle(
        f"PDP/ICE: топ-3 признака — {RU_TGT['profit_net']} (HGB)", y=1.02)
    disp.figure_.tight_layout()
    disp.figure_.savefig(os.path.join(FIGS, 'hidden_pdp_profit.png'))
    plt.close('all')

    hgb_ret = clf_full['HGB']
    top_ret = (imp[imp['target'] == 'is_returned']
               .groupby('feature')['perm'].mean()
               .sort_values(ascending=False).index[:2].tolist())
    pdp_res = pdp_ice_binary(hgb_ret, XL[te_mask], top_ret)
    fig, axes = plt.subplots(1, len(top_ret), figsize=(13, 5))
    for ax, feat in zip(np.atleast_1d(axes), top_ret):
        grid, mean, ice = pdp_res[feat]
        for row in ice.T:
            ax.plot(grid, row, color='steelblue', alpha=0.05, lw=0.7)
        ax.plot(grid, mean, color='darkorange', lw=2.5, marker='o', ms=4,
                label='PDP (среднее)')
        ax.set_xlabel(ru_feat(feat))
        ax.set_ylabel('Вероятность возврата')
        ax.set_title(ru_feat(feat))
        ax.legend(fontsize=9)
    fig.suptitle(f"PDP/ICE: топ-2 признака — {RU_TGT['is_returned']} (HGB)",
                 y=1.02)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, 'hidden_pdp_return.png'))
    plt.close('all')

    # ================= Блок B: расчёт =================
    # сэмпл для нелинейных методов (стратификация по status x is_rental)
    df['stratum'] = (df['is_returned'].astype(str) + '_'
                     + df['is_rental'].astype(str))
    n_emb = 10000
    samp_idx = (df.groupby('stratum', group_keys=False)
                  .apply(lambda g: g.sample(
                      n=max(1, int(round(len(g) * n_emb / len(df)))),
                      random_state=RS), include_groups=False).index)
    samp_idx = np.sort(rng.choice(samp_idx.to_numpy(),
                                  size=min(n_emb, len(samp_idx)),
                                  replace=False))
    Xs = StandardScaler().fit_transform(X.iloc[samp_idx])
    print(f"\nЭмбеддинги: сэмпл {len(samp_idx)} строк")

    pca = PCA(random_state=RS)
    Xp = pca.fit_transform(Xs)
    cumvar = np.cumsum(pca.explained_variance_ratio_)
    k90 = int(np.searchsorted(cumvar, 0.90) + 1)
    print(f"PCA: дисперсия PC1={pca.explained_variance_ratio_[0]:.3f}, "
          f"PC1-2={cumvar[1]:.3f}, 90% на {k90} компонентах")

    loadings = pd.DataFrame(pca.components_[:6].T, index=feat_names,
                            columns=[f'PC_{i+1}' for i in range(6)])

    # метки для раскраски
    lab_status = df['status'].iloc[samp_idx].to_numpy()
    lab_status_ru = pd.Series(lab_status).map(STATUS_RU).to_numpy()
    lab_rent = df['is_rental'].iloc[samp_idx].to_numpy()
    lab_rent_ru = pd.Series(lab_rent).map(
        {0: 'Покупка', 1: 'Аренда'}).to_numpy()
    cl = pd.read_csv(os.path.join(BASE, 'clusters.csv'), index_col='row_id')
    lab_km = cl['kmeans_label'].iloc[samp_idx].astype(str).to_numpy()

    # t-SNE
    tsne = TSNE(n_components=2, perplexity=30, random_state=RS,
                init='pca', learning_rate='auto').fit_transform(Xs)
    pd.DataFrame({'x': tsne[:, 0], 'y': tsne[:, 1], 'status': lab_status,
                  'is_rental': lab_rent, 'kmeans': lab_km}).to_csv(
        os.path.join(BASE, 'hidden_embed_tsne.csv'), index=False)

    # UMAP
    emb = None
    if HAS_UMAP:
        emb = umap.UMAP(n_neighbors=15, min_dist=0.1,
                        random_state=RS).fit_transform(Xs)
        pd.DataFrame({'x': emb[:, 0], 'y': emb[:, 1], 'status': lab_status,
                      'is_rental': lab_rent, 'kmeans': lab_km}).to_csv(
            os.path.join(BASE, 'hidden_embed_umap.csv'), index=False)
    else:
        print("UMAP не установлен — пропущен (есть t-SNE).")

    # ================= Блок B: графики =================
    plt.figure(figsize=(10, 6))
    plt.bar(range(1, len(pca.explained_variance_ratio_) + 1),
            pca.explained_variance_ratio_, color='steelblue')
    plt.plot(range(1, len(cumvar) + 1), cumvar, marker='o', color='salmon')
    plt.axhline(0.90, color='gray', ls='--')
    plt.xlabel('компонента')
    plt.ylabel('доля дисперсии')
    plt.title('PCA: scree-plot (синее) и накопленная дисперсия (красное)')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'hidden_pca_scree.png'))
    plt.close()

    plt.figure(figsize=(10, 8))
    sns.heatmap(loadings.rename(index=ru_feat), annot=True, fmt='.2f',
                cmap='coolwarm', center=0)
    plt.title('PCA: нагрузки признаков на первые 6 компонент')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'hidden_pca_loadings.png'))
    plt.close()
    print("\nНагрузки PC1/PC2:")
    print(loadings[['PC_1', 'PC_2']].to_string())

    # biplot PC1-PC2
    fig, ax = plt.subplots(figsize=(11, 8))
    sns.scatterplot(x=Xp[:, 0], y=Xp[:, 1], hue=lab_status_ru, alpha=0.4,
                    s=15, ax=ax, hue_order=list(STATUS_RU.values()))
    scale = np.abs(Xp[:, :2]).max() / np.abs(loadings[['PC_1', 'PC_2']]
                                             .to_numpy()).max() * 0.8
    for f in feat_names:
        ax.arrow(0, 0, loadings.loc[f, 'PC_1'] * scale,
                 loadings.loc[f, 'PC_2'] * scale, color='black',
                 head_width=0.15, length_includes_head=True)
        ax.text(loadings.loc[f, 'PC_1'] * scale * 1.05,
                loadings.loc[f, 'PC_2'] * scale * 1.05, ru_feat(f),
                fontsize=9)
    ax.set_xlabel(f"Компонента 1 ({pca.explained_variance_ratio_[0]:.1%})")
    ax.set_ylabel(f"Компонента 2 ({pca.explained_variance_ratio_[1]:.1%})")
    ax.set_title('PCA biplot: точки (цвет — статус заказа), стрелки — нагрузки')
    ax.legend(title='Статус заказа')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'hidden_pca_biplot.png'))
    plt.close()

    # t-SNE: три раскраски — статус, аренда, кластер KMeans
    emb_panels = [('Статус заказа', lab_status_ru),
                  ('Аренда', lab_rent_ru),
                  ('Кластер KMeans-A', lab_km)]
    fig, axes = plt.subplots(1, 3, figsize=(20, 6))
    for ax, (lab_title, lab) in zip(axes, emb_panels):
        sns.scatterplot(x=tsne[:, 0], y=tsne[:, 1], hue=lab, alpha=0.5,
                        s=15, ax=ax, palette='viridis')
        ax.set_title(f't-SNE, цвет: {lab_title}')
        ax.set_xlabel('компонента t-SNE 1')
        ax.set_ylabel('компонента t-SNE 2')
    plt.suptitle('t-SNE (перплексивность=30, сэмпл 10k)', y=0.98)
    plt.tight_layout(rect=(0, 0, 1, 0.95))
    plt.savefig(os.path.join(FIGS, 'hidden_tsne.png'))
    plt.close()

    # UMAP
    if HAS_UMAP:
        fig, axes = plt.subplots(1, 3, figsize=(20, 6))
        for ax, (lab_title, lab) in zip(axes, emb_panels):
            sns.scatterplot(x=emb[:, 0], y=emb[:, 1], hue=lab, alpha=0.5,
                            s=15, ax=ax, palette='viridis')
            ax.set_title(f'UMAP, цвет: {lab_title}')
            ax.set_xlabel('компонента UMAP 1')
            ax.set_ylabel('компонента UMAP 2')
        plt.suptitle('UMAP (число соседей=15, сэмпл 10k)', y=0.98)
        plt.tight_layout(rect=(0, 0, 1, 0.95))
        plt.savefig(os.path.join(FIGS, 'hidden_umap.png'))
        plt.close()

    print(f"\nГрафики сохранены в {FIGS}")
