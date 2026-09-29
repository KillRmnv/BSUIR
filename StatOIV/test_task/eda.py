import os

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.stats import pearsonr, spearmanr, kendalltau, chi2_contingency, mannwhitneyu, f as f_dist
from sklearn.feature_selection import mutual_info_regression, mutual_info_classif
from sklearn.preprocessing import PolynomialFeatures
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score

pd.set_option("display.max_columns", None)
pd.set_option("display.max_rows", None)

plt.style.use('seaborn-v0_8')
sns.set_palette("husl")
plt.rcParams['figure.figsize'] = (10, 6)
plt.rcParams['font.size'] = 12

BASE = os.path.dirname(os.path.abspath(__file__))
# Общепризнанные международные праздники с фиксированной датой
# (месяц, день). Не зависят от региона и от того, выходной ли день, —
# это именно флаг даты-повода (8 марта, Новый год и т.п.).
# Скользящие (Пасха, Рамадан, китайский НГ) сюда не входят.
INTL_HOLIDAYS = {
    (1, 1): 'Новый год',
    (2, 14): 'День святого Валентина',
    (3, 8): 'Международный женский день',
    (5, 1): 'День труда',
    (6, 1): 'День защиты детей',
    (12, 24): 'Сочельник',
    (12, 25): 'Рождество',
    (12, 26): 'День подарков',
    (12, 31): 'Канун Нового года',
}

# Подписи для графиков: никаких is_rental / revenue_net —
# человек читает «Аренда», «Выручка (нетто)» и т.д.
RU = {
    'price': 'Цена за единицу',
    'count': 'Количество',
    'profit_per_item': 'Прибыль на единицу',
    'revenue': 'Выручка: вал',
    'profit': 'Прибыль: вал',
    'revenue_net': 'Выручка: нетто',
    'profit_net': 'Прибыль: нетто',
    'is_rental': 'Аренда',
    'is_weekend': 'Выходной',
    'is_holiday_intl': 'Праздник',
    'weekday': 'День недели',
    'season': 'Сезон',
    'status': 'Статус заказа',
    'basket_size': 'Позиций в заказе',
    'n_lines': 'Позиций в заказе',
    'order_revenue': 'Сумма заказа',
    'order_profit': 'Прибыль заказа',
    'return_share': 'Доля возвратов',
    'return_rate': 'Доля возвратов',
    'avg_check': 'Средний чек',
    'rows': 'Число строк',
    'rental_share': 'Доля аренды',
    'weekday_name': 'День недели',
    'is_single': 'Тип позиции',
    'rent_status': 'Группа',
}
STATUS_RU = {'Shipped': 'Отправлен', 'Returned': 'Возврат'}
SEASON_RU = {'winter': 'зима', 'spring': 'весна',
             'summer': 'лето', 'autumn': 'осень'}
WEEKDAYS_RU = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
DAYNAME_RU = {'Monday': 'Понедельник', 'Tuesday': 'Вторник',
              'Wednesday': 'Среда', 'Thursday': 'Четверг',
              'Friday': 'Пятница', 'Saturday': 'Суббота',
              'Sunday': 'Воскресенье'}
# Подписи делений для срезов «доля возвратов по X»
SPLIT_RU = {'is_weekend': {0: 'Будни', 1: 'Выходной'},
            'is_holiday_intl': {0: 'Обычный день', 1: 'Праздник'},
            'is_rental': {0: 'Покупка', 1: 'Аренда'},
            'is_single': {0: 'Мульти-заказ', 1: 'Одиночная позиция'}}
# Компактные подписи — для матриц корреляций, где колонки стоят вплотную
RU_SHORT = dict(RU, **{
    'price': 'Цена', 'count': 'Кол-во', 'profit_per_item': 'Маржа/ед',
    'revenue': 'Выручка', 'profit': 'Прибыль',
    'revenue_net': 'Выручка нетто', 'profit_net': 'Прибыль нетто',
    'weekday': 'День нед.', 'is_holiday_intl': 'Праздник',
    'basket_size': 'Корзина', 'is_returned': 'Возврат',
    'season_winter': 'Сезон: зима', 'season_spring': 'Сезон: весна',
    'season_summer': 'Сезон: лето', 'season_autumn': 'Сезон: осень',
    'weekday_name': 'День недели', 'is_single': 'Одиночная позиция',
})


def ru(col):
    return RU.get(col, col)


def ru_short(col):
    return RU_SHORT.get(col, col)


def du(col):
    """Двойная подпись поля: английское имя + русское в скобках."""
    r = ru(col)
    return f'{col} ({r})' if r != col else col


def du_short(col):
    """Компактная двойная подпись (для heatmap, pairplot)."""
    r = RU_SHORT.get(col, col)
    return f'{col} ({r})' if r != col else col


def split_ticks(col, idx):
    """Русские подписи делений для срезов (день недели, сезон, флаги 0/1)."""
    if col == 'weekday_name':
        return [DAYNAME_RU.get(str(v), str(v)) for v in idx]
    if col == 'season':
        return [SEASON_RU.get(str(v), str(v)) for v in idx]
    m = SPLIT_RU.get(col)
    if m:
        return [m.get(v, str(v)) for v in idx]
    return [str(v) for v in idx]


FIGS = os.path.join(BASE, 'figs')
os.makedirs(FIGS, exist_ok=True)


def get_season(month):
    if month in [12, 1, 2]:
        return 'winter'
    elif month in [3, 4, 5]:
        return 'spring'
    elif month in [6, 7, 8]:
        return 'summer'
    else:
        return 'autumn'


def nonlinear_report(df, column_x, column_y):
    """Линейная vs нелинейная связь: Pearson, Spearman, Kendall,
    R^2 линейной и квадратичной регрессий."""
    x = df[column_x].to_numpy().reshape(-1, 1)
    y = df[column_y].to_numpy()
    pear, p_pear = pearsonr(df[column_x], df[column_y])
    spear, p_spear = spearmanr(df[column_x], df[column_y])
    kend, p_kend = kendalltau(df[column_x], df[column_y])
    r2_lin = r2_score(y, LinearRegression().fit(x, y).predict(x))
    x_poly = PolynomialFeatures(degree=2, include_bias=False).fit_transform(x)
    r2_poly = r2_score(y, LinearRegression().fit(x_poly, y).predict(x_poly))
    print(f"--- {du(column_x)} vs {du(column_y)} ---")
    print(f"Pearson: {pear:.4f} (p={p_pear:.2e}) | Spearman: {spear:.4f} (p={p_spear:.2e}) | Kendall: {kend:.4f} (p={p_kend:.2e})")
    print(f"R2 linear: {r2_lin:.4f} | R2 poly(deg=2): {r2_poly:.4f} | delta: {r2_poly - r2_lin:.4f}")


def find_correlation(df, column_x, column_y):
    plt.figure(figsize=(10, 6))
    sns.regplot(x=column_x, y=column_y, data=df, scatter_kws={'s': 50}, line_kws={'color': 'red'})
    plt.xlabel(du(column_x))
    plt.ylabel(du(column_y))
    plt.title(f'Корреляционная прямая: {du(column_x)} и {du(column_y)}')
    if column_x == 'weekday':
        plt.xticks(range(7), WEEKDAYS_RU)
    plt.grid(True)
    plt.savefig(os.path.join(FIGS, f'reg_{column_x}_vs_{column_y}.png'))
    plt.close()

    corr_coef, p_value = pearsonr(df[column_x], df[column_y])
    print(f"Коэффициент корреляции для {du(column_x)} к {du(column_y)}: {corr_coef}\np-value: {p_value}")


if __name__ == "__main__":
    # --- Чтение и первичный осмотр ---
    df = pd.read_csv(os.path.join(BASE, 'dataset_parsed.csv'))

    print("Table:")
    print(df.info())
    print("\nMain info:")
    print(df.describe(include='all'))
    print("\nHeader:")
    print(df.head())
    print(f"\nРазмер датасета: {df.shape}\n")
    print(df.dtypes)
    print("\nПоиск пропусков:")
    print(df.isnull().sum())
    print(df.isnull().sum() / len(df) * 100)
    print(f"Количество дубликатов: {df.duplicated().sum()}")
    print(f"Уникальных order_id: {df['order_id'].nunique()}")
    print(f"Уникальных product_id: {df['product_id'].nunique()}")

    # --- Обогащение: производные признаки ---
    cols_before = list(df.columns)
    df['date_confirm'] = pd.to_datetime(df['date_confirm'], errors='coerce')
    print("\nНераспознанных дат:", int(df['date_confirm'].isna().sum()))
    print("Период:", df['date_confirm'].min(), "->", df['date_confirm'].max())
    df['weekday'] = df['date_confirm'].dt.weekday  # 0=пн ... 6=вс
    df['season'] = df['date_confirm'].dt.month.apply(get_season)
    df['is_weekend'] = (df['weekday'] >= 5).astype(int)  # сб, вс
    md = list(zip(df['date_confirm'].dt.month, df['date_confirm'].dt.day))
    df['is_holiday_intl'] = pd.Series(md).isin(INTL_HOLIDAYS).astype(int).to_numpy()
    df['month'] = df['date_confirm'].dt.to_period('M').astype(str)
    df['revenue'] = df['price'] * df['count']
    df['profit'] = df['profit_per_item'] * df['count']
    # Деньги за Returned возвращаются покупателю, поэтому для выручки/прибыли
    # считаем нетто (только Shipped); вал оставляем как верхнюю оценку спроса.
    # is_returned — не отдельное поле данных, а числовая маска status
    # (1 = Returned): нужна для формул нетто, агрегаций и как таргет
    # классификации в hidden.py; дублирует status намеренно.
    df['is_returned'] = (df['status'] == 'Returned').astype(int)
    df['revenue_net'] = df['revenue'] * (1 - df['is_returned'])
    df['profit_net'] = df['profit'] * (1 - df['is_returned'])
    df['quarter'] = df['date_confirm'].dt.to_period('Q').astype(str)
    added = [c for c in df.columns if c not in cols_before]
    print("\nДобавленные поля:", ', '.join(added))
    print("\nШапка обогащённой таблицы (новые поля):")
    print(df[added].head())

    # --- Диагностика: календарь и активность ---
    print("\nДоля строк на выходных (сб/вс):")
    print(df['is_weekend'].value_counts(normalize=True))
    print("\nСтрок на международные праздники:", int(df['is_holiday_intl'].sum()))
    print("\nАктивность по международным праздникам:")
    hol_name = [INTL_HOLIDAYS.get(x, '') for x in md]
    print(df.assign(hol=hol_name).groupby('hol').agg(rows=('price', 'size'), revenue=('revenue', 'sum'), profit=('profit', 'sum')))
    print("\nПраздник vs обычный день:")
    print(df.groupby('is_holiday_intl').agg(rows=('price', 'size'), revenue=('revenue', 'sum'), profit=('profit', 'sum')))
    print("\nАктивность по дням недели:")
    print(df.assign(weekday_name=df['date_confirm'].dt.day_name()).groupby(
        ['weekday', 'weekday_name']).agg(rows=('price', 'size'), revenue=('revenue', 'sum'), profit=('profit', 'sum')))
    print("\nАктивность по сезонам:")
    print(df.groupby('season').agg(rows=('price', 'size'), revenue=('revenue', 'sum'), profit=('profit', 'sum')))
    print("\nСредний чек/прибыль: будни vs выходные:")
    print(df.groupby('is_weekend').agg(rows=('price', 'size'), revenue=('revenue', 'sum'), profit=('profit', 'sum')))

    # --- Статусы и аренда: первичная связка ---
    print("\nСтатусы:")
    print(df['status'].value_counts())
    print(df['status'].value_counts(normalize=True))
    print("\nis_rental:")
    print(df['is_rental'].value_counts())
    print("\nСвязка is_rental x status:")
    print(pd.crosstab(df['is_rental'], df['status']))
    print("\nСтрок с отрицательной прибылью:", int((df['profit'] < 0).sum()))

    # --- Графики: таблица сопряженности аренда × статус ---
    contingency_table = pd.crosstab(df['is_rental'], df['status'])
    ct_disp = contingency_table.rename(index={0: 'Покупка', 1: 'Аренда'},
                                       columns=STATUS_RU)
    plt.figure(figsize=(10, 6))
    sns.heatmap(ct_disp, annot=True, fmt='d', cmap='Blues', cbar_kws={'label': 'Частота'})
    plt.xlabel('Статус заказа')
    plt.ylabel('Покупка или аренда')
    plt.title('Таблица сопряженности: аренда × статус')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'heatmap_rental_status.png'))
    plt.close()

    # --- Корзины: агрегация до заказа по order_id ---
    # product_id не трогаем (id позиции, уникален построчно).
    # order_id=0 остаётся на общих основаниях, без флагов.
    orders = df.groupby('order_id').agg(
        n_lines=('price', 'size'),
        order_revenue=('revenue', 'sum'),
        order_profit=('profit', 'sum'),
        order_revenue_net=('revenue_net', 'sum'),
        order_profit_net=('profit_net', 'sum'),
        n_returned=('is_returned', 'sum'),
        n_rental=('is_rental', 'sum'),
        date_confirm=('date_confirm', 'min')).reset_index()
    orders['is_multi'] = (orders['n_lines'] > 1).astype(int)
    print(f"\nЗаказов: {len(orders)}, многострочных: {int(orders['is_multi'].sum())}")
    print(f"Средний размер корзины: {orders['n_lines'].mean():.3f}, max: {int(orders['n_lines'].max())}")
    print(f"Средняя сумма заказа (вал): {orders['order_revenue'].mean():.2f}, нетто: {orders['order_revenue_net'].mean():.2f}")
    print("\nРаспределение размера корзины (топ):")
    print(orders['n_lines'].value_counts().head(10))
    print("\nОдиночные vs мульти:")
    print(orders.groupby('is_multi').agg(orders=('order_id', 'size'),
          avg_revenue=('order_revenue', 'mean'), avg_profit=('order_profit', 'mean')))
    orders.to_csv(os.path.join(BASE, 'orders.csv'), index=False)

    basket = orders.set_index('order_id')[['n_lines', 'order_revenue', 'order_profit']]
    df['basket_size'] = df['order_id'].map(basket['n_lines'])
    df['order_revenue'] = df['order_id'].map(basket['order_revenue'])
    df['order_profit'] = df['order_id'].map(basket['order_profit'])

    # --- Графики: корзины ---
    # Размер корзины — доли заказов (части одного целого). Кольцо + легенда:
    # подписи вынесены из-под секторов в легенду, чтобы не налезали друг на
    # друга; проценты на кольце — только для долей ≥ 2,5%.
    def basket_bucket(n):
        if n == 1:
            return '1 позиция'
        if n == 2:
            return '2 позиции'
        if n == 3:
            return '3 позиции'
        if n <= 5:
            return '4–5 позиций'
        if n <= 10:
            return '6–10 позиций'
        return 'Более 10 позиций'

    bb = (orders['n_lines'].map(basket_bucket).value_counts()
          .reindex(['1 позиция', '2 позиции', '3 позиции', '4–5 позиций',
                    '6–10 позиций', 'Более 10 позиций']).dropna())
    bb_total = bb.sum()
    fig, ax = plt.subplots(figsize=(12, 7))
    wedges, _, autotexts = ax.pie(
        bb.values, startangle=90,
        colors=sns.color_palette('husl', len(bb)),
        wedgeprops={'edgecolor': 'white', 'linewidth': 2, 'width': 0.45},
        autopct=lambda p: f'{p:.1f}%' if p >= 2.5 else '',
        pctdistance=0.78)
    for t in autotexts:
        t.set_color('white')
        t.set_fontweight('bold')
        t.set_fontsize(10)
    ax.text(0, 0, f'{int(bb_total)}\nзаказов',
            ha='center', va='center', fontsize=12)
    ax.legend(wedges,
              [f'{k} — {int(v)} шт. ({v / bb_total * 100:.1f}%)'
               for k, v in bb.items()],
              title='Размер корзины', loc='center left',
              bbox_to_anchor=(1.0, 0.5), fontsize=10, frameon=False)
    ax.set_title('Структура заказов по размеру корзины', fontsize=13)
    plt.savefig(os.path.join(FIGS, 'pie_basket_size.png'),
                bbox_inches='tight')
    plt.close()

    plt.figure(figsize=(12, 6))
    sns.barplot(x='is_multi', y='order_revenue', data=orders, estimator='mean', errorbar=None)
    plt.xticks([0, 1], ['Одиночные', 'Мульти'])
    plt.xlabel('Тип заказа')
    plt.ylabel('Средняя сумма заказа (вал)')
    plt.title('Средняя сумма заказа: одиночные vs мульти')
    plt.savefig(os.path.join(FIGS, 'bar_basket_single_multi.png'))
    plt.close()

    # --- Аренда × статус: расчёт (4 группы, деньги, рекуррентность) ---
    rent_status = (np.where(df['is_rental'] == 1, 'Аренда', 'Покупка')
                   + ' · ' + df['status'].map(STATUS_RU))
    print(df.assign(rent_status=rent_status).groupby('rent_status').agg(rows=('price', 'size'),
          revenue_net=('revenue_net', 'sum'), profit_net=('profit_net', 'sum'),
          avg_net=('revenue_net', 'mean')))

    rs_month = df.assign(rent_status=rent_status).groupby(['month', 'rent_status']).agg(
        rows=('price', 'size'), revenue_net=('revenue_net', 'sum')).reset_index()
    rs_pivot = rs_month.pivot_table(index='month', columns='rent_status',
                                    values='rows', fill_value=0)

    # --- Графики: группы «аренда × статус» ---
    rs_pivot.plot(kind='bar', stacked=True, figsize=(14, 6), colormap='viridis')
    plt.title('Динамика 4 групп «аренда × статус» по месяцам (строки)')
    plt.xlabel('Месяц')
    plt.ylabel('Число строк')
    plt.xticks(rotation=45, ha='right')
    plt.legend(title='Группа')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'bar_stacked_rent_status_monthly.png'))
    plt.close()

    # Профили групп: распределения цены и маржи (без диаграмм размаха)
    sub_rs = df.assign(rent_status=rent_status).rename(
        columns={'rent_status': du('rent_status')})
    rs_order = ['Покупка · Отправлен', 'Покупка · Возврат',
                'Аренда · Отправлен', 'Аренда · Возврат']
    for col in ['price', 'profit_per_item']:
        plt.figure(figsize=(11, 6))
        sns.histplot(data=sub_rs, x=col, hue=du('rent_status'), bins=50,
                     hue_order=rs_order, stat='density', common_norm=False,
                     element='step', kde=True)
        plt.title(f'Распределение: {du(col)} по 4 группам «аренда × статус» '
                  f'(до 99-го перцентиля)')
        plt.xlabel(du(col))
        plt.ylabel('Плотность')
        plt.xlim(df[col].min(), df[col].quantile(0.99))
        plt.xticks(rotation=15, ha='right')
        plt.tight_layout()
        plt.savefig(os.path.join(FIGS, f'hist_{col}_rent_status.png'))
        plt.close()

    # --- Помесячная агрегация ---
    monthly = df.groupby('month').agg(rows=('price', 'size'), revenue=('revenue', 'sum'), profit=('profit', 'sum')).reset_index()
    print("\nПомесячная агрегация:")
    print(monthly.to_string())
    monthly.to_csv(os.path.join(BASE, 'monthly.csv'), index=False)

    # --- График: выручка по месяцам ---
    plt.figure(figsize=(12, 6))
    sns.lineplot(x='month', y='revenue', data=monthly, marker='o')
    plt.xticks(rotation=45)
    plt.xlabel('Месяц')
    plt.ylabel('Выручка (вал)')
    plt.title('Выручка по месяцам')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'line_revenue_monthly.png'))
    plt.close()

    # --- Расширенная помесячная агрегация ---
    monthly_full = df.groupby('month').agg(
        rows=('price', 'size'), revenue=('revenue', 'sum'), profit=('profit', 'sum'),
        revenue_net=('revenue_net', 'sum'), profit_net=('profit_net', 'sum'),
        returned=('is_returned', 'sum'), rental=('is_rental', 'sum')).reset_index()
    monthly_full['avg_check'] = monthly_full['revenue_net'] / monthly_full['rows']
    monthly_full['return_share'] = monthly_full['returned'] / monthly_full['rows']
    monthly_full['rental_share'] = monthly_full['rental'] / monthly_full['rows']
    print("\nПомесячная агрегация (расширенная, revenue_net/profit_net = только Shipped):")
    print(monthly_full.to_string())
    monthly_full.to_csv(os.path.join(BASE, 'monthly.csv'), index=False)

    # --- Графики: расширенная помесячная агрегация ---
    # 2×2: нетто-деньги, средний чек и две доли — всё, что печаталось выше.
    x_m = np.arange(len(monthly_full))
    w_m = 0.38
    fig, axes = plt.subplots(2, 2, figsize=(16, 10))
    axes[0, 0].bar(x_m - w_m / 2, monthly_full['revenue_net'], w_m,
                   label='Выручка (нетто)', color='steelblue')
    axes[0, 0].bar(x_m + w_m / 2, monthly_full['profit_net'], w_m,
                   label='Прибыль (нетто)', color='teal')
    axes[0, 0].set_title('Нетто-выручка и нетто-прибыль по месяцам')
    axes[0, 0].set_ylabel('Сумма')
    axes[0, 0].legend()
    axes[0, 1].plot(x_m, monthly_full['avg_check'], marker='o', color='darkorange')
    axes[0, 1].set_title('Средний чек (нетто на строку) по месяцам')
    axes[0, 1].set_ylabel('Средний чек')
    axes[1, 0].plot(x_m, monthly_full['return_share'] * 100, marker='o',
                    color='salmon')
    axes[1, 0].set_title('Доля возвратов по месяцам')
    axes[1, 0].set_ylabel('Доля, %')
    axes[1, 1].plot(x_m, monthly_full['rental_share'] * 100, marker='o',
                    color='mediumpurple')
    axes[1, 1].set_title('Доля аренды по месяцам')
    axes[1, 1].set_ylabel('Доля, %')
    for ax in axes.flat:
        ax.set_xticks(x_m)
        ax.set_xticklabels(monthly_full['month'], rotation=45, ha='right')
        ax.grid(True, alpha=0.3)
    fig.suptitle('Расширенная помесячная агрегация', fontsize=14)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'monthly_full.png'))
    plt.close()

    # --- Графики: выручка по месяцам (вал/нетто и статусы) ---
    mg = monthly_full.melt(id_vars='month', value_vars=['revenue', 'revenue_net'],
                           var_name='kind', value_name='rev')
    mg['kind'] = mg['kind'].map(ru)
    plt.figure(figsize=(12, 6))
    sns.lineplot(x='month', y='rev', hue='kind', data=mg, marker='o')
    plt.xticks(rotation=45)
    plt.xlabel('Месяц')
    plt.ylabel('Выручка')
    plt.title('Выручка по месяцам: вал (все заказы) vs нетто (только оплаченные)')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'line_revenue_gross_net.png'))
    plt.close()

    ms = df.groupby(['month', 'status']).agg(revenue=('revenue', 'sum'), profit=('profit', 'sum')).reset_index()
    ms = ms.rename(columns={'status': du('status')})
    ms[du('status')] = ms[du('status')].map(STATUS_RU)
    plt.figure(figsize=(12, 6))
    sns.lineplot(x='month', y='revenue', hue=du('status'), data=ms, marker='o',
                 hue_order=list(STATUS_RU.values()))
    plt.xticks(rotation=45)
    plt.xlabel('Месяц')
    plt.ylabel('Выручка (вал)')
    plt.title('Выручка по месяцам: оплаченные vs возвраты')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'line_revenue_monthly_status.png'))
    plt.close()

    # --- Квартальная агрегация ---
    quarterly = df.groupby('quarter').agg(
        rows=('price', 'size'), revenue=('revenue', 'sum'), profit=('profit', 'sum'),
        revenue_net=('revenue_net', 'sum'), profit_net=('profit_net', 'sum'),
        returned=('is_returned', 'sum'), rental=('is_rental', 'sum')).reset_index()
    quarterly['avg_check'] = quarterly['revenue_net'] / quarterly['rows']
    quarterly['return_share'] = quarterly['returned'] / quarterly['rows']
    quarterly['rental_share'] = quarterly['rental'] / quarterly['rows']
    print("\nКвартальная агрегация (календарная):")
    print(quarterly.to_string())
    quarterly.to_csv(os.path.join(BASE, 'quarterly.csv'), index=False)

    # --- Графики: кварталы ---
    # Общая картина по кварталам (валовая выручка и прибыль)
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    sns.barplot(x='quarter', y='revenue', data=quarterly, ax=axes[0], color='steelblue')
    axes[0].set_title('Выручка по кварталам (вал)')
    axes[0].set_ylabel('Выручка (вал)')
    axes[0].tick_params(axis='x', rotation=30)
    sns.barplot(x='quarter', y='profit', data=quarterly, ax=axes[1], color='teal')
    axes[1].set_title('Прибыль по кварталам (вал)')
    axes[1].set_ylabel('Прибыль (вал)')
    axes[1].tick_params(axis='x', rotation=30)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'bar_quarterly.png'))
    plt.close()

    # Returned-бар = номинальная стоимость возвращённых позиций (не доход:
    # деньги возвращены, в кассу идут только Shipped, там revenue_net=0).
    ret_mask = df['status'] == 'Returned'
    qstat = pd.DataFrame({
        'Нетто (оплачено, касса)': df.groupby('quarter')['revenue_net'].sum(),
        'Возвраты (номинал, НЕ доход)': df[ret_mask].groupby('quarter')['revenue'].sum(),
    }).fillna(0)
    qstat.plot(kind='bar', figsize=(12, 6), color=['steelblue', 'salmon'])
    plt.title('Выручка по кварталам: касса vs номинальная стоимость возвратов')
    plt.ylabel('Выручка')
    plt.xlabel('Квартал')
    plt.xticks(rotation=30, ha='right')
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'bar_quarterly_status.png'))
    plt.close()

    # Доли кварталов в нетто-выручке года — круговая (части одного целого)
    q_share = quarterly.set_index('quarter')['revenue_net']
    q_share = q_share / q_share.sum() * 100
    plt.figure(figsize=(9, 7))
    plt.pie(q_share.values, startangle=90,
            labels=[f'{q}\n{p:.1f}%' for q, p in zip(q_share.index, q_share.values)],
            colors=['#4c72b0', '#55a868', '#c44e52', '#8172b3'],
            wedgeprops={'edgecolor': 'white', 'linewidth': 2},
            textprops={'fontsize': 12})
    plt.title('Доля кварталов в нетто-выручке года', fontsize=13)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'pie_quarter_revenue.png'))
    plt.close()

    # Нетто-метрики квартального отчёта: деньги, чек и две доли
    x_q = np.arange(len(quarterly))
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    axes[0, 0].bar(x_q - 0.2, quarterly['revenue_net'], 0.4,
                   label='Выручка (нетто)', color='steelblue')
    axes[0, 0].bar(x_q + 0.2, quarterly['profit_net'], 0.4,
                   label='Прибыль (нетто)', color='teal')
    axes[0, 0].set_title('Нетто-выручка и нетто-прибыль по кварталам')
    axes[0, 0].set_ylabel('Сумма')
    axes[0, 0].legend()
    axes[0, 1].bar(x_q, quarterly['avg_check'], 0.5, color='darkorange')
    axes[0, 1].set_title('Средний чек (нетто на строку) по кварталам')
    axes[0, 1].set_ylabel('Средний чек')
    axes[1, 0].bar(x_q, quarterly['return_share'] * 100, 0.5, color='salmon')
    axes[1, 0].set_title('Доля возвратов по кварталам')
    axes[1, 0].set_ylabel('Доля, %')
    axes[1, 1].bar(x_q, quarterly['rental_share'] * 100, 0.5, color='mediumpurple')
    axes[1, 1].set_title('Доля аренды по кварталам')
    axes[1, 1].set_ylabel('Доля, %')
    for ax in axes.flat:
        ax.set_xticks(x_q)
        ax.set_xticklabels(quarterly['quarter'], rotation=30, ha='right')
        ax.grid(True, axis='y', alpha=0.3)
    fig.suptitle('Квартальный отчёт: нетто-метрики', fontsize=14)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'quarterly_net.png'))
    plt.close()

    # --- Разбивка агрегатов: аренда × статус ---
    # Разбивка аренды/продаж в месячные и квартальные агрегаты
    for agg_file, key in (('monthly.csv', 'month'), ('quarterly.csv', 'quarter')):
        base = pd.read_csv(os.path.join(BASE, agg_file))
        spl = df.groupby(key).apply(
            lambda g: pd.Series({
                'sale_rows': int((g['is_rental'] == 0).sum()),
                'sale_revenue_net': float(g.loc[g['is_rental'] == 0, 'revenue_net'].sum()),
                'rental_shipped_rows': int(((g['is_rental'] == 1) & (g['status'] == 'Shipped')).sum()),
                'rental_shipped_net': float(g.loc[(g['is_rental'] == 1) & (g['status'] == 'Shipped'), 'revenue_net'].sum()),
                'rental_returned_rows': int(((g['is_rental'] == 1) & (g['status'] == 'Returned')).sum()),
            }), include_groups=False).reset_index()
        base = base.merge(spl, on=key, how='left')
        base.to_csv(os.path.join(BASE, agg_file), index=False)
    print("\nВ monthly.csv/quarterly.csv добавлена разбивка: sale_* vs rental_shipped_* vs rental_returned_*")

    # Проверка «капает каждый месяц»: distinct-месяцев на order_id среди арендных заказов
    ord_months = df[df['is_rental'] == 1].groupby('order_id')['month'].nunique()
    print("\nАрендные заказы: distinct-месяцев на заказ:")
    print(ord_months.value_counts().head(10))
    print(f"Арендных заказов с >1 месяца: {int((ord_months > 1).sum())} из {len(ord_months)}")
    multi_m = ord_months[ord_months > 1].index[:5]
    if len(multi_m):
        print(df[df['order_id'].isin(multi_m)].sort_values(['order_id', 'date_confirm']).to_string())

    # --- Графики: распределения ---
    for col in ['price', 'revenue', 'profit']:
        plt.figure(figsize=(10, 6))
        sns.histplot(data=df, x=col, kde=True, bins=50)
        plt.title(f'Распределение: {du(col)}')
        plt.xlabel(du(col))
        plt.ylabel('Число строк')
        plt.savefig(os.path.join(FIGS, f'hist_{col}.png'))
        plt.close()

    # --- Корреляции (как в lab1: regplot + pearsonr) ---
    find_correlation(df, 'price', 'profit_per_item')
    find_correlation(df, 'count', 'profit')
    find_correlation(df, 'price', 'revenue')
    find_correlation(df, 'weekday', 'revenue')

    # --- Нелинейные зависимости: Pearson vs Spearman/Kendall + R2 linear vs poly ---
    print("\nНелинейный анализ пар (Pearson/Spearman/Kendall, R2 lin vs poly2):")
    for x, y in [('price', 'profit_per_item'), ('count', 'profit'),
                 ('price', 'revenue'), ('weekday', 'revenue'),
                 ('price', 'profit'), ('count', 'revenue')]:
        nonlinear_report(df, x, y)

    # --- Расчёт: взаимная информация ---
    num_cols = ['price', 'count', 'profit_per_item', 'is_rental', 'is_weekend',
                'is_holiday_intl', 'weekday', 'is_returned', 'revenue', 'profit',
                'revenue_net', 'profit_net', 'basket_size']
    # Mutual information: любая (в т.ч. немонотонная) зависимость от признаков.
    # Таргеты — выручка, прибыль и два «почему»: почему возвращают
    # (is_returned) и почему берут в аренду (is_rental); сама целевая
    # переменная из фичей для неё исключается. Для бинарных таргетов —
    # MI для классификации. В печать не выводим — ниже только графики.
    MI_FEATURES = ['price', 'count', 'profit_per_item', 'is_rental',
                   'is_returned', 'weekday', 'is_weekend', 'is_holiday_intl',
                   'basket_size']
    mi_all = {}
    for target in ['revenue', 'profit', 'is_returned', 'is_rental']:
        cols = [c for c in MI_FEATURES if c != target]
        X_mi = df[cols].copy()
        X_mi['season'] = pd.Categorical(
            df['season'], categories=['winter', 'spring', 'summer',
                                      'autumn']).codes
        if target in ('is_returned', 'is_rental'):
            mi = mutual_info_classif(X_mi, df[target], random_state=42)
        else:
            mi = mutual_info_regression(X_mi, df[target], random_state=42)
        mi_all[target] = pd.Series(mi, index=X_mi.columns).sort_values(
            ascending=False)

    # --- Графики: взаимная информация ---
    for target, mi_s in mi_all.items():
        plt.figure(figsize=(10, 6))
        plot_s = mi_s.rename(index=du_short)
        sns.barplot(x=plot_s.values, y=plot_s.index, palette='viridis')
        plt.title(f'Взаимная информация: {du(target)}')
        plt.xlabel('Важность признака (взаимная информация)')
        plt.ylabel('Признак')
        plt.tight_layout()
        plt.savefig(os.path.join(FIGS, f'mi_{target}.png'))
        plt.close()

    # --- Расчёт: расширенные корреляции ---
    season_dummies = pd.get_dummies(df['season'], prefix='season').astype(int)
    corr_ext = pd.concat([df[num_cols], season_dummies], axis=1).corr()

    # --- Графики: расширенная матрица корреляций ---
    ext_disp = corr_ext.rename(columns=du_short, index=du_short)
    plt.figure(figsize=(16, 13))
    sns.heatmap(ext_disp, annot=True, cmap='coolwarm', center=0, fmt='.2f')
    plt.title('Матрица корреляций (все переменные + сезон)')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'corr_extended.png'))
    plt.close()

    # --- Парциальная корреляция (расчёт) ---
    def resid_of(v, controls):
        Z = np.column_stack([np.ones(len(v))] +
                            [df[z].to_numpy() for z in controls])
        beta, *_ = np.linalg.lstsq(Z, v, rcond=None)
        return v - Z @ beta

    print("\nПарциальная корреляция (r — грубая, r|ctrl — при контроле):")
    partial_rows = []
    partial_pairs = [
        ('price', 'revenue', ['count']),
        ('price', 'profit', ['count']),
        ('profit_per_item', 'profit', ['count', 'price']),
        ('price', 'revenue_net', ['count', 'is_returned']),
        ('count', 'revenue', ['price']),
    ]
    for x, y, ctrl in partial_pairs:
        r_raw, _ = pearsonr(df[x], df[y])
        rx = resid_of(df[x].to_numpy(), ctrl)
        ry = resid_of(df[y].to_numpy(), ctrl)
        r_part, p_part = pearsonr(rx, ry)
        print(f"{du(x)} <-> {du(y)} | контроли: {', '.join(du(c) for c in ctrl)} | r={r_raw:.4f} -> r|ctrl={r_part:.4f} (p={p_part:.2e})")
        partial_rows.append({
            'x': x, 'y': y, 'controls': '+'.join(ctrl),
            'r': r_raw, 'r_partial': r_part, 'p_partial': p_part,
            'pair': f'{du(x)} → {du(y)}\n(контроль: '
                    f'{" + ".join(du_short(c) for c in ctrl)})'})
    pd.DataFrame(partial_rows).to_csv(os.path.join(BASE, 'partial_corr.csv'),
                                      index=False)

    # --- Графики: парциальная корреляция ---
    # «Дамбл»: серая точка — исходная r, синяя — r при контроле; длина
    # отрезка показывает, на сколько третья переменная маскировала связь.
    pdf = pd.DataFrame(partial_rows).sort_values('r_partial').reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(11, 6))
    y_pos = np.arange(len(pdf))
    for y_, r0, r1 in zip(y_pos, pdf['r'], pdf['r_partial']):
        ax.plot([r0, r1], [y_, y_], color='gray', lw=2, zorder=1)
    ax.scatter(pdf['r'], y_pos, s=120, color='lightgray', edgecolor='gray',
               zorder=2, label='Исходная r')
    ax.scatter(pdf['r_partial'], y_pos, s=120, color='steelblue',
               zorder=3, label='r при контроле')
    ax.set_yticks(y_pos)
    ax.set_yticklabels(pdf['pair'], fontsize=10)
    ax.set_xlim(0, 1.05)
    ax.set_xlabel('Корреляция Пирсона')
    ax.set_title('Парциальная корреляция: как контроли меняют связь')
    ax.grid(True, axis='x', alpha=0.3)
    ax.legend(loc='lower right')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'partial_corr.png'))
    plt.close()

    # --- Графики: доли выручки по статусам ---
    # Круговая диаграмма: статусы — части одной годовой выручки.
    dstat = df.assign(status=df['status'].map(STATUS_RU))
    rev_stat = (dstat.groupby('status')['revenue'].sum()
                .reindex(list(STATUS_RU.values())))
    plt.figure(figsize=(9, 7))
    wedges, _, autotexts = plt.pie(
        rev_stat.values, startangle=90,
        colors=['steelblue', 'salmon'],
        autopct=lambda p: f'{p:.1f}%', pctdistance=0.72,
        wedgeprops={'edgecolor': 'white', 'linewidth': 2})
    for at in autotexts:
        at.set_color('white')
        at.set_fontweight('bold')
        at.set_fontsize(13)
    plt.legend(wedges,
               [f'{s}: {v / 1e6:.2f}M' for s, v in rev_stat.items()],
               title='Статус заказа', loc='lower left', fontsize=11)
    plt.title('Доля годовой выручки (вал) по статусам заказа', fontsize=13)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'pie_revenue_status.png'))
    plt.close()

    # --- Метрики по статусу: сводная таблица и тесты ---
    # Все цифры по status собраны в одном месте: сначала единая сводка,
    # затем попарные тесты (Mann-Whitney), ставки возвратов и потери.
    print("\n=== Метрики по статусу заказа (единая сводка) ===")
    status_summary = df.groupby('status').agg(
        rows=('price', 'size'),
        share=('price', lambda s: len(s) / len(df)),
        revenue=('revenue', 'sum'), profit=('profit', 'sum'),
        revenue_net=('revenue_net', 'sum'), profit_net=('profit_net', 'sum'),
        price_mean=('price', 'mean'), price_med=('price', 'median'),
        profit_mean=('profit', 'mean'), profit_med=('profit', 'median'),
        rental_share=('is_rental', 'mean')).round(4)
    print(status_summary)

    print("\nShipped vs Returned: средние/медианы:")
    print(df.groupby('status').agg(rows=('price', 'size'),
          price_mean=('price', 'mean'), price_med=('price', 'median'),
          profit_mean=('profit', 'mean'), profit_med=('profit', 'median'),
          revenue=('revenue', 'sum'), profit_sum=('profit', 'sum')))
    for col in ['price', 'profit_per_item', 'revenue', 'profit']:
        a = df.loc[df['status'] == 'Shipped', col]
        b = df.loc[df['status'] == 'Returned', col]
        _, p = mannwhitneyu(a, b)
        print(f"Mann-Whitney {du(col)} Shipped vs Returned: p={p:.2e}")

    # Доля возвратов в разрезах + хи-квадрат
    tmp = df.assign(weekday_name=df['date_confirm'].dt.day_name(),
                    is_single=(df['basket_size'] == 1).astype(int))
    rate_rows = []
    for col in ['weekday_name', 'season', 'is_weekend', 'is_holiday_intl',
                'is_rental', 'is_single']:
        ct = pd.crosstab(tmp[col], tmp['status'])
        _, p, _, _ = chi2_contingency(ct)
        rates = tmp.groupby(col)['is_returned'].mean()
        print(f"\nДоля возвратов по {du(col)} (chi2 p={p:.2e}):")
        print(rates)
        for val, r in rates.items():
            rate_rows.append({'split': col, 'value': val,
                              'return_rate': r, 'chi2_p': p})
    pd.DataFrame(rate_rows).to_csv(os.path.join(BASE, 'return_rates.csv'), index=False)

    print("\nУпущенная выручка/прибыль (суммы по Returned):")
    print(df.loc[df['status'] == 'Returned', ['revenue', 'profit']].sum())
    print("\nСтроки с отрицательной прибылью по статусам:")
    print(df[df['profit'] < 0]['status'].value_counts())
    print(df[df['profit'] < 0]['status'].value_counts(normalize=True))

    # --- Графики: статусы и доли возвратов ---
    dstat = df.assign(**{du('status'): df['status'].map(STATUS_RU)})
    for col in ['price', 'profit_per_item', 'revenue', 'profit']:
        plt.figure(figsize=(10, 6))
        sns.histplot(data=dstat, x=col, hue=du('status'), bins=50,
                     hue_order=list(STATUS_RU.values()), stat='density',
                     common_norm=False, element='step', kde=True)
        plt.title(f'Распределение: {du(col)} — оплаченные vs возвраты '
                  f'(до 99-го перцентиля)')
        plt.xlabel(du(col))
        plt.ylabel('Плотность')
        plt.xlim(df[col].min(), df[col].quantile(0.99))
        plt.tight_layout()
        plt.savefig(os.path.join(FIGS, f'hist_{col}_by_status.png'))
        plt.close()

    for col in ['weekday_name', 'season', 'is_weekend', 'is_holiday_intl',
                'is_rental', 'is_single']:
        rates = tmp.groupby(col)['is_returned'].mean()
        labs = split_ticks(col, rates.index)
        plt.figure(figsize=(10, 5))
        ax = sns.barplot(x=rates.values, y=labs, color='steelblue')
        for i, v in enumerate(rates.values):
            ax.text(v + 0.003, i, f'{v * 100:.1f}%', va='center', fontsize=11)
        plt.xlim(0, float(rates.max()) * 1.18)
        plt.title(f'Доля возвратов: {du(col)}')
        plt.xlabel('Доля возвратов')
        plt.ylabel(du(col))
        plt.tight_layout()
        plt.savefig(os.path.join(FIGS, f'bar_return_rate_{col}.png'))
        plt.close()

    # --- Расчёт: три и более переменных ---
    # 1) Сводная таблица: сезон x день недели -> доля возвратов
    sw = df.pivot_table(index='season', columns='weekday',
                        values='is_returned', aggfunc='mean')

    # 2) Доля возвратов: аренда/покупка x тип позиции (одиночная/мульти)
    rsi = df.assign(is_single=(df['basket_size'] == 1).astype(int)).pivot_table(
        index='is_rental', columns='is_single', values='is_returned',
        aggfunc='mean')

    # 3) Средняя выручка строки: день недели x статус заказа
    wst = df.pivot_table(index='weekday', columns='status',
                         values='revenue', aggfunc='mean')

    # 4) Регрессия с интеракцией price*count (цель — profit)
    y_ = df['profit'].to_numpy()
    p_ = df['price'].to_numpy()
    c_ = df['count'].to_numpy()

    def ols_r2(X):
        Xb = np.column_stack([np.ones(len(y_)), X])
        beta, *_ = np.linalg.lstsq(Xb, y_, rcond=None)
        resid = y_ - Xb @ beta
        tss = ((y_ - y_.mean()) ** 2).sum()
        return 1 - (resid ** 2).sum() / tss, (resid ** 2).sum(), Xb.shape[1]

    r2_0, sse0, k0 = ols_r2(np.column_stack([p_, c_]))
    r2_1, sse1, k1 = ols_r2(np.column_stack([p_, c_, p_ * c_]))
    n_ = len(y_)
    f_stat = ((sse0 - sse1) / (k1 - k0)) / (sse1 / (n_ - k1))
    p_f = f_dist.sf(f_stat, k1 - k0, n_ - k1)
    print(f"\nРегрессия profit ~ price + count: R2={r2_0:.4f}")
    print(f"Регрессия profit ~ price + count + price*count: R2={r2_1:.4f} (delta={r2_1 - r2_0:.4f})")
    print(f"F-тест на интеракцию: F={f_stat:.1f}, p={p_f:.2e}")

    # --- Графики: три переменные ---
    plt.figure(figsize=(9, 5))
    sns.heatmap(sw, annot=True, fmt='.1%', cmap='YlOrRd',
                yticklabels=[SEASON_RU[s] for s in sw.index],
                xticklabels=WEEKDAYS_RU)
    plt.title('Доля возвратов: сезон × день недели')
    plt.xlabel('День недели')
    plt.ylabel('Сезон')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'heatmap_return_season_weekday.png'))
    plt.close()

    plt.figure(figsize=(7, 5))
    sns.heatmap(rsi, annot=True, fmt='.1%', cmap='YlOrRd',
                yticklabels=['Покупка', 'Аренда'],
                xticklabels=['Мульти-заказ', 'Одиночная позиция'])
    plt.title('Доля возвратов: аренда/покупка × тип позиции')
    plt.xlabel('Тип позиции')
    plt.ylabel('Покупка или аренда')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'heatmap_return_rental_single.png'))
    plt.close()

    plt.figure(figsize=(8, 5))
    sns.heatmap(wst, annot=True, fmt='.0f', cmap='Blues',
                yticklabels=WEEKDAYS_RU,
                xticklabels=[STATUS_RU[s] for s in wst.columns])
    plt.title('Средняя выручка строки: день недели × статус заказа')
    plt.xlabel('Статус заказа')
    plt.ylabel('День недели')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, 'heatmap_revenue_weekday_status.png'))
    plt.close()

    # Распределение цены: сезон (колонки) × статус (цвет) — три переменные
    g = sns.displot(df.assign(**{du('status'): df['status'].map(STATUS_RU),
                                 du('season'): df['season'].map(SEASON_RU)}),
                    x='price', hue=du('status'), col=du('season'),
                    col_order=['зима', 'весна', 'лето', 'осень'],
                    hue_order=list(STATUS_RU.values()),
                    bins=60, kde=True, element='step', stat='density',
                    common_norm=False, height=4, aspect=1.1)
    for ax in g.axes.flat:
        ax.set_xlim(0, df['price'].quantile(0.99))
    g.figure.suptitle('Распределение цены: сезон × статус заказа '
                      '(до 99-го перцентиля)', y=1.03)
    g.figure.savefig(os.path.join(FIGS, 'hist_price_season_status.png'))
    plt.close('all')

    # Попарные скаттеры, третья переменная — hue=status
    pcols = ['price', 'profit_per_item', 'revenue', 'profit', 'basket_size']
    sample = df.sample(n=min(15000, len(df)), random_state=42)
    sample = sample.assign(status=sample['status'].map(STATUS_RU))
    g = sns.pairplot(sample.rename(columns=du), vars=[du(c) for c in pcols],
                     hue=du('status'), hue_order=list(STATUS_RU.values()),
                     corner=True,
                     plot_kws={'alpha': 0.4, 's': 15})
    g.figure.suptitle('Попарные зависимости, цвет — статус заказа', y=1.02)
    g.figure.savefig(os.path.join(FIGS, 'pairplot_status.png'))
    plt.close('all')

    # --- Сохранение обогащённого датасета ---
    enriched_path = os.path.join(BASE, 'dataset_enriched.csv')
    df.to_csv(enriched_path, index=False)
    print(f"\nОбогащённый датасет сохранён: {enriched_path}, shape={df.shape}")
    print(f"\nГрафики сохранены в {FIGS}")
