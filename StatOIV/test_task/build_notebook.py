#!/usr/bin/env python3
"""Собирает research.ipynb: markdown из NOTES.md + код eda/cluster/hidden/forecast.

Перед каждой код-ячейкой ставится markdown-ячейка с пояснением (EDA_MD[i] и т.д.).
"""

import ast
import io
import os
import shutil
import sys
import tempfile

import nbformat
import pandas as pd
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

HERE = os.path.dirname(os.path.abspath(__file__))
RAW_NAME = 'Dataset Test - Dataset.csv'


def read_src(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as f:
        return f.read()


def split_off_main(src):
    lines = src.splitlines()
    idx = next(i for i, l in enumerate(lines) if l.startswith('if __name__'))
    helper = '\n'.join(lines[:idx]).strip('\n')
    body = []
    for l in lines[idx + 1:]:
        if l.strip() == '':
            body.append('')
        elif l.startswith('    '):
            body.append(l[4:])
        else:
            body.append(l)
    return helper, '\n'.join(body).strip('\n')


def drop_base(src):
    keep = [l for l in src.splitlines()
            if not l.strip().startswith('BASE = os.path.dirname(os.path.abspath(__file__')]
    return '\n'.join(keep)


def split_markers(src, markers, expect):
    lines = src.splitlines()
    chunks, cur = [], []
    for l in lines:
        s = l.strip()
        if any(s.startswith(m) for m in markers):
            if cur:
                chunks.append('\n'.join(cur).strip('\n'))
            cur = []
        cur.append(l)
    if cur:
        chunks.append('\n'.join(cur).strip('\n'))
    if expect is not None and len(chunks) != expect:
        raise SystemExit(f'ожидалось {expect} чанков, получено {len(chunks)}: маркеры {markers}')
    return chunks


def load_notes():
    lines = read_src('NOTES.md').splitlines()
    title = lines[0].lstrip('#').strip()
    first_h2 = next(i for i, l in enumerate(lines) if l.startswith('## '))
    intro = '\n'.join(lines[1:first_h2]).strip()
    secs, cur, buf = {}, None, []
    for l in lines[first_h2:]:
        if l.startswith('## '):
            if cur is not None:
                secs[cur] = '\n'.join(buf).strip()
            cur, buf = l[3:].strip(), []
        else:
            buf.append(l)
    secs[cur] = '\n'.join(buf).strip()
    return title, intro, secs


SETUP_SRC = r'''
import glob
import io
import os
import shutil
import subprocess
import sys

BASE = os.getcwd()
print('Рабочий каталог (BASE):', BASE)
print('Python:', sys.version.split()[0])

RAW_NAME = 'Dataset Test - Dataset.csv'
if not os.path.exists(os.path.join(BASE, RAW_NAME)):
    inputs = sorted(glob.glob('/kaggle/input/*'))
    print('Монтированные входы:', inputs)
    for cand in inputs:
        print('  ', os.path.basename(cand), '->',
              sorted(os.listdir(cand))[:10])
    found = glob.glob(f'/kaggle/input/**/{RAW_NAME}', recursive=True)
    print('Найдено копий исходника:', found)
    if found:
        shutil.copy(found[0], os.path.join(BASE, RAW_NAME))
        print('Скопирован вход:', found[0])
assert os.path.exists(os.path.join(BASE, RAW_NAME)), f'нет файла {RAW_NAME}'

import pandas as pd
import numpy as np
import sklearn
import matplotlib
import seaborn

print('pandas', pd.__version__, '| numpy', np.__version__,
      '| sklearn', sklearn.__version__, '| matplotlib', matplotlib.__version__,
      '| seaborn', seaborn.__version__)
try:
    import xgboost
    print('xgboost', xgboost.__version__)
except Exception as e:
    print('xgboost:', e)
try:
    import statsmodels
    print('statsmodels', statsmodels.__version__)
except Exception as e:
    print('statsmodels:', e)

try:
    import umap  # noqa: F401
    print('umap-learn: уже установлен')
except Exception:
    r = subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'umap-learn'],
                       capture_output=True, text=True, timeout=600)
    print('pip install umap-learn ->', r.returncode)

import matplotlib.figure as _mf
from IPython.display import Image as _NotebookImage, display

_orig_savefig = _mf.Figure.savefig


def _savefig_to_output(self, *args, **kwargs):
    _orig_savefig(self, *args, **kwargs)
    try:
        buf = io.BytesIO()
        _orig_savefig(self, buf, format='png')
        display(_NotebookImage(data=buf.getvalue()))
    except Exception as e:
        print('не удалось показать график:', e)


_mf.Figure.savefig = _savefig_to_output
print('savefig -> вывод ноутбука: включено')
'''.strip('\n')

SETUP_MD = '''Настройка окружения: рабочий каталог, версии библиотек, поиск и
копирование исходного файла (в том числе с Kaggle-монтирований) и перехват
`savefig` — все графики скриптов будут выводиться прямо в ноутбуке.'''

PARSER_SRC = r'''
import io
import os

import pandas as pd

RAW_PATH = os.path.join(BASE, 'Dataset Test - Dataset.csv')

# Каждая строка исходника обёрнута в кавычки целиком: "0,0,24.34,1,...".
# Внутри — обычный CSV без кавычек, перевод строк \r\n,
# у последней строки завершающего перевода нет.
with open(RAW_PATH, encoding='utf-8', newline='') as f:
    raw_text = f.read()
lines = [ln for ln in raw_text.replace('\r\n', '\n').split('\n') if ln.strip()]


def _unwrap(ln):
    ln = ln.strip()
    if len(ln) >= 2 and ln.startswith('"') and ln.endswith('"'):
        ln = ln[1:-1]
    return ln


body = '\n'.join(_unwrap(ln) for ln in lines)
df_raw = pd.read_csv(io.StringIO(body))
df_raw.to_csv(os.path.join(BASE, 'dataset_parsed.csv'), index=False)

print('Строк:', len(df_raw), '| колонок:', df_raw.shape[1])
print('Колонки:', list(df_raw.columns))
print('Пропуски:', df_raw.isnull().sum().sum())
print('Полных дублей строк:', int(df_raw.duplicated().sum()))
assert len(df_raw) == 116342, f'ожидалось 116342 строки, получено {len(df_raw)}'
df_raw.head(3)
'''.strip('\n')

PARSER_MD = '''Разбор нестандартного исходника (каждая строка CSV обёрнута в
кавычки целиком): снимаем внешние кавычки, читаем внутренний CSV, сохраняем
`dataset_parsed.csv` и проверяем 116 342 строки без пропусков и полных
дублей.'''

TITLE_SRC = '''# Исследование данных продаж и прогноз на квартал вперёд

**Задание** (TASK.md): провести анализ файла продаж, получить из него как можно
больше информации и оформить результат в виде небольшого исследования; попытаться
предвидеть продажи в будущем на квартал вперёд; представить результат в виде
Jupyter Notebook, сконвертированного в PDF.

- данные: `{raw}`, период 2023-08-01 → 2024-07-31 (12 месяцев, 116 342 строки);
- структура: формат исходника → разбор данных и EDA → кластерный анализ →
  скрытые зависимости (ML с учителем + снижение размерности) → прогноз квартала
  вперёд → заключение;
- инструменты: pandas / numpy / scikit-learn / XGBoost / statsmodels /
  matplotlib / seaborn; отдельные скрипты собраны в один ноутбук без изменения
  логики: markdown-секции — из NOTES.md, перед каждой код-ячейкой — краткое
  пояснение, что она делает, подписи графиков — по-русски.

{intro}
'''.strip('\n')

CONCLUSION_SRC = '''## Заключение

- Нестандартный формат исходника (строки целиком в кавычках) разобран без
  потерь: все 116 342 строки, пропусков и полных дублей нет.
- Ключевые допущения: `price`/`profit_per_item` — значения на единицу;
  деньги за `Returned` возвращаются, поэтому касса — только Shipped
  (нетто): год 3.55M выручки и 1.40M прибыли против валовых 4.79M / 1.91M
  (старые суммарные таблицы завышали выручку ~на 35%).
- Главная структура данных — связка `is_rental` × `status` (Cramér's V=0.74):
  30% возвратов — это преимущественно штатный возврат аренды, а не рефанды
  (рефанды — 1.3% продаж).
- Линейные корреляции занижали связь `price`/`count` с выручкой: парциальная
  корреляция при контроле поднимает r с 0.79 → 0.89 (price → revenue) и
  0.70 → 0.85 (price → revenue_net).
- Кластерный анализ: прогон A (строки) k=2 — чистый разрез «дешёвый/дорогой»
  (силуэт 0.615); прогон B (заказы) k=5 — вдобавок разводит мульти-заказы по
  чеку и частично переизобретает механику аренды (силуэт 0.618).
  DBSCAN-best: A — ms=20, eps 0.464 (3 кластера, силуэт 0.699);
  B — ms=5, eps 0.283 (45 кластеров, силуэт 0.537).
- ML-секция: прибыль строки на 97% определяется `profit_per_item`
  (RF R²=0.863 на holdout); возвраты предсказываются с ROC-AUC ≈ 0.93, но
  почти целиком через `is_rental` (без него — ≈ 0.80).
- Прогноз (дневной уровень, 10 методов, бэктест 3 × ~92 дня, 7 таргетов):
  по WAPE побеждают `xgb_cal` (выручка 29.9%, продажи 30.4%, строки 37.6%,
  аренда 51.3%) и `naive_dow` (прибыль 43.2%, возврат 20.3%, аренда 17.2%);
  финальный прогноз — `holt_winters`: продолжает уровень/тренд последних
  недель, а не календарную синусоиду 2023 (Prophet и Holt-Winters добавлены
  в гонку, HW бьёт Prophet по всем таргетам). Правая цензура: нетто-ряды и
  ставка возврата обучаются до 09.06 — возвраты июньских заказов ещё не
  обработаны.
- Итог Q3'24 (08–10.2024, holt_winters): нетто-выручка **1.34M**
  (продажи 1.15M + аренда 196k), прибыль **411k**, объём **40.9k** строк,
  ставка возврата **24.5%** [23.0–26.0], доля аренды **30.5%** — г/г +67%
  выручки и +5% прибыли (факт Q3'23: 802k / 393k / 29.8k, возврат 33.3%,
  аренда 41.7%).
- Ограничения: регион и производственный календарь неизвестны (календарь
  приближённый, ориентир СНГ); возвраты за июль 2024 цензурированы справа
  (поэтому ставка возврата обучается только до 30.06.2024);
  доверительные интервалы — бутстрэп остатков бэктеста (остатки со смещением,
  поэтому CI может не покрывать point).
'''.strip('\n')

# --- маркеры нарезки кода на ячейки ---
EDA_MARKERS = ['# ---']
CL_H_MARKERS = ['def pca_search', 'def stratified_positions',
                'def linkage_compare', 'def kdist', 'def dbscan_compare',
                '# --- Графики кластерного анализа', 'def run(']
CL_M_MARKERS = ["df['is_returned_row']", 'summary = pd.concat']
HD_H_MARKERS = ['def run_regression', 'def plot_importance']
HD_M_MARKERS = ['# --- Классификация возвратов', '# --- Графики: важность',
                '# --- PDP/ICE', '# ================= Блок B: расчёт',
                '# ================= Блок B: графики']
FC_H_MARKERS = ['def load_daily():']
FC_M_MARKERS = ['# ---------- финал', '# ---------- графики']

# --- пояснения перед каждой код-ячейкой ---
EDA_HELPERS_MD = '''Вспомогательный код EDA: словари русских подписей и
функции двойных подписей — на графиках поле выводится как «price (Цена за
единицу)»: английское имя + русское в скобках; календарь международных
праздников и функции диаграмм (корреляционные пары, нелинейный отчёт).'''

EDA_MD = [
    'Чтение `dataset_parsed.csv` и первичный осмотр: типы, describe, пропуски, '
    'дубли, число уникальных заказов и позиций.',
    'Обогащение датасета: календарные признаки (день недели, сезон, выходные, '
    'международные праздники), `revenue`/`profit`, нетто-версии кассы и квартал — '
    'база для всех дальнейших разборов. В конце — список добавленных полей и '
    'шапка таблицы с новыми колонками; `is_returned` — числовая маска `status` '
    '(нужна формулам нетто и как таргет ML), не отдельное поле данных.',
    'Диагностика календаря и активности: доля выходных, строки по праздникам, '
    'дням недели и сезонам, средний чек будни vs выходные.',
    'Статусы и аренда: доли Shipped/Returned, распределение аренды, таблица '
    'сопряженности «аренда × статус», убыточные строки.',
    'Тепловая карта таблицы сопряженности «аренда × статус» — как статусы '
    'распределены между покупками и арендой.',
    'Агрегация до заказа: размер корзины, суммы, доли возвратов и аренды → '
    '`orders.csv`; на строки добавлены `basket_size`, `order_revenue`, '
    '`order_profit`.',
    'Структура заказов по размеру корзины — кольцевая диаграмма с легендой '
    'справа (бакет, число заказов и доля в каждой подписи; проценты на кольце '
    'только для долей ≥ 2,5%, чтобы подписи не налезали друг на друга); рядом '
    'средний чек одиночных против мульти-заказов.',
    'Аренда × статус: четыре группы — строки, деньги и помесячная динамика.',
    'Графики четырёх групп «аренда × статус»: стопчатая динамика по месяцам и '
    'распределения цены/маржи по группам.',
    'Помесячная агрегация: строки, выручка, прибыль → `monthly.csv`.',
    'График помесячной валовой выручки.',
    'Расширенная помесячная агрегация: нетто-касса, прибыль, доли возвратов и '
    'аренды, средний чек → перезапись `monthly.csv`.',
    'Графики расширенной помесячной агрегации (2×2): нетто-выручка и прибыль '
    'столбцами, средний чек, доли возвратов и аренды по месяцам.',
    'Графики по месяцам: вал vs нетто и оплаченные заказы vs возвраты.',
    'Квартальная агрегация тех же метрик → `quarterly.csv`.',
    'Графики по кварталам: валовые выручка/прибыль, касса рядом с номинальной '
    'стоимостью возвратов, доли кварталов в нетто-выручке (круговая) и '
    'нетто-метрики 2×2 (деньги, средний чек, доли возвратов и аренды).',
    'Разбивка monthly/quarterly на продажи и аренду (`sale_*`, '
    '`rental_shipped_*`, `rental_returned_*`) и проверка рекуррентности '
    'арендных заказов — «капает ли каждый месяц».',
    'Распределения цены, выручки и прибыли (гистограмма + оценка плотности).',
    'Попарные корреляции (regplot + Pearson): цена, количество и день недели '
    'против выручки и прибыли.',
    'Нелинейный анализ тех же пар: Pearson против Spearman/Kendall и R² '
    'линейной против квадратичной регрессии.',
    'Расчёт взаимной информации — в печать не выводится, только графики ниже: '
    'выручка, прибыль и два «почему»: возвраты и аренда. Читать: чем длиннее '
    'столбик, тем сильнее признак снимает неопределённость в таргете; '
    'сравнивать столбцы можно только внутри одного графика.',
    'Важность признаков по взаимной информации — столбчатые диаграммы для '
    'выручки, прибыли и двух «почему»: возвратов и аренды.',
    'Расширенная матрица корреляций с one-hot сезоном — единственная полная '
    'карта линейных связей.',
    'Тепловая карта расширенной матрицы (все переменные + сезон) — главная '
    'карта линейных связей.',
    'Парциальная корреляция: остатки регрессии на контроли, r против r|ctrl → '
    '`partial_corr.csv`.',
    'Диаграмма парциальной корреляции: для каждой пары исходная r и r при '
    'контроле третьей переменной — видно, на сколько контроли меняют связь.',
    'Доли годовой выручки по статусам заказа — круговая диаграмма с долями '
    'и суммами в подписях.',
    'Все метрики по статусу собраны в одном месте: единая сводка (строки, '
    'доли, деньги вал/нетто, средние), тест Манна–Уитни, доли возвратов по '
    'срезам с хи-квадратом → `return_rates.csv`, упущенная выручка и '
    'убыточные строки.',
    'Графики статусов и долей возвратов: распределения ключевых величин по '
    'статусу и доли возвратов в разрезах (горизонтальные диаграммы с '
    'процентами).',
    'Три переменные: сводные таблицы (сезон × день недели, аренда × тип '
    'позиции, день недели × статус) и регрессия прибыли с интеракцией '
    'цена×количество (F-тест).',
    'Графики по трём переменным: тепловые карты доли возвратов и средней '
    'выручки, распределение цены по сезонам и статусам, попарные скаттеры '
    'с раскраской по статусу заказа.',
    'Сохранение обогащённого датасета `dataset_enriched.csv` (22 колонки) — '
    'входа для кластеризации, ML-секции и прогноза.',
]

CL_H_MD = [
    'Импорты, константы и базовые функции: колено по кривой инерции, силуэт на '
    'стратифицированном сэмпле, автоподбор k и единая оценка кластеров '
    '(силуэт, Davies–Bouldin, Calinski–Harabasz плюс ARI/NMI против '
    'псевдо-истин).',
    'Подбор PCA: перебор порогов (без сжатия, 0.80–0.95) с автоподбором k для '
    'каждого, выбор лучшего варианта по силуэту.',
    'Стратифицированный сэмпл 30 000 строк (квинтили первых двух компонент) '
    'для иерархической кластеризации и KS-проверка его представительности.',
    'Сравнение четырёх linkage: одна попарная матрица расстояний на сэмпле, '
    'метки срезом по fcluster, оценка каждой разбивки.',
    'Вспомогательные функции DBSCAN: расстояние до k-го соседа и поиск '
    '«колена» кривой для порога eps.',
    'Крест перебора DBSCAN: min_samples × стратегии eps (колено, квантиль '
    '0.90, лучший силуэт по сетке) с защитой от взрыва окрестностей.',
    'Функции графиков (все картинки сохраняются в `figs/cluster_*.png`): '
    'подбор PCA, кривые инерции и силуэта, дендрограммы, k-distance и перебор '
    'eps, рассеяния компонент, размеры и профили кластеров.',
    'Оркестратор одного прогона: масштабирование → PCA → автоподбор k → '
    'KMeans, сравнение linkage и DBSCAN, итоговая таблица метрик и профили '
    'кластеров.',
]

CL_M_MD = [
    'Прогон A — строки (116 342): фичи цена/количество/маржа/выручка/прибыль, '
    'псевдо-истины `status` и аренда; полный конвейер, метки строк → '
    '`clusters.csv`.',
    'Прогон B — заказы (104 183): агрегация до `order_id` (размер, суммы, доли '
    'возвратов и аренды), тот же конвейер; метки заказов → '
    '`orders_clusters.csv`.',
    'Сводные результаты обоих прогонов: `cluster_summary.csv` (средние и доли '
    'по кластерам) и `cluster_results.csv` (метрики всех алгоритмов).',
]

HD_H_MD = [
    'Импорты и матрица фичей без leakage (месяц — sin/cos, сезон — one-hot, '
    'целевые колонки исключены), словари русских подписей для графиков и '
    'проба GPU для XGBoost (device=cuda → cpu, один раз на процесс).',
    'Модели с учителем: регрессия нетто-прибыли/выручки и классификация '
    'возврата (со всеми фичами и без аренды) — MDI- и permutation-важность '
    'для каждой модели.',
    'Функции графиков важности (нормировка внутри модели) и ручного PDP/ICE '
    'для бинарного классификатора.',
]

HD_M_MD = [
    'Данные, фичи и временной сплит (обучение 08.2023–04.2024, holdout '
    '05–06.2024), регрессия нетто-прибыли и нетто-выручки тремя моделями.',
    'Классификация возврата: со всеми фичами и без аренды — чтобы вытащить '
    'вторичные факторы; все метрики важности → `hidden_importance.csv`.',
    'Диаграммы важности признаков: встроенная (MDI) и permutation, '
    'нормированные по модели, для всех четырёх задач.',
    'PDP/ICE: топ-3 признака нетто-прибыли (HGB) и топ-2 признака возврата '
    '(HGB, ручной расчёт для классификатора).',
    'Снижение размерности — расчёт: стратифицированный сэмпл 10k, '
    'масштабирование, PCA (дисперсия и нагрузки), t-SNE и UMAP с сохранением '
    'эмбеддингов.',
    'Снижение размерности — графики: scree-plot, нагрузки, biplot, t-SNE и '
    'UMAP в трёх раскрасках (статус заказа, аренда, кластер KMeans-A).',
]

FC_H_MD = [
    'Импорты и константы: семь таргетов (пять сумм + ставка возврата и '
    'доля аренды в %), десять методов (наивы, бустинги, SARIMAX, Prophet, '
    'Holt-Winters), горизонт прогноза, эпизоды бэктеста, правая цензура '
    '(нетто-ряды и возврат — до 09.06.2024), международные праздники и '
    'проба GPU для XGBoost (device=cuda → cpu, один раз на процесс).',
    'Функции: дневная агрегация без дыр, календарные признаки, лаговая '
    'матрица, предсказатели всех методов (рекурсивные, прямые, Prophet, '
    'Holt-Winters, SARIMAX) и метрика WAPE.',
]

FC_M_MD = [
    'Бэктест rolling origin: 3 эпизода × ~92 дня для 10 методов × 7 таргетов, '
    'метрики дневного и месячного WAPE и MAE → `forecast_backtest.csv`; '
    'по WAPE побеждают xgb_cal и naive_dow, финальный прогноз — '
    'holt_winters (продолжение тренда, а не календарной синусоиды).',
    'Финальный прогноз: обучение до 31.07.2024 (нетто-ряды и ставка '
    'возврата — до 09.06.2024: возвраты июньских заказов ещё не '
    'обработаны), горизонт 01.08–31.10.2024, бутстрэп центрированных '
    'остатков бэктеста → интервалы 5/95 на день, месяц (для ставок — '
    'среднее, не сумма) и квартал → `forecast_daily.csv`, `forecast.csv`.',
    'Графики: heatmap дневного WAPE бэктеста; для каждого таргета — полная '
    'история с финальным прогнозом и CI, отдельный график каждого из 10 '
    'методов с врезкой его метрик бэктеста, overlay всех методов поверх '
    'факта и месячная сводка «факт + прогноз Q3\'24»; общий график '
    'квартальных итогов всех методов против факта Q3\'23. У нетто-рядов и '
    'возврата серым показан цензурный участок с 10.06.',
]


def sec(secs, prefix):
    keys = [k for k in secs if k.startswith(prefix)]
    if len(keys) != 1:
        raise SystemExit(f'секция NOTES.md по префиксу {prefix!r}: найдено {len(keys)}')
    text = secs[keys[0]]
    if prefix.startswith('Прогноз'):
        text = '\n'.join(l for l in text.splitlines()
                         if not l.startswith('Ноутбук пока')).strip()
    return '## ' + keys[0] + '\n\n' + text


def check_len(name, chunks, descs):
    if len(chunks) != len(descs):
        raise SystemExit(f'{name}: чанков {len(chunks)}, описаний {len(descs)}')
    return list(zip(descs, chunks))


def build():
    title, intro, secs = load_notes()

    eda = read_src('eda.py')
    cluster = read_src('cluster.py')
    hidden = read_src('hidden.py')
    forecast = read_src('forecast.py')

    eda_h, eda_m = split_off_main(eda)
    cl_h, cl_m = split_off_main(cluster)
    hd_h, hd_m = split_off_main(hidden)
    fc_h, fc_m = split_off_main(forecast)

    eda_h = drop_base(eda_h)
    cl_h = drop_base(cl_h)
    hd_h = drop_base(hd_h)
    fc_h = drop_base(fc_h)
    eda_m = drop_base(eda_m)
    cl_m = drop_base(cl_m)
    hd_m = drop_base(hd_m)
    fc_m = drop_base(fc_m)

    eda_pairs = check_len('eda', split_markers(eda_m, EDA_MARKERS, expect=32),
                          EDA_MD)
    cl_h_pairs = check_len('cl_h', split_markers(cl_h, CL_H_MARKERS, expect=8),
                           CL_H_MD)
    cl_m_pairs = check_len('cl_m', split_markers(cl_m, CL_M_MARKERS, expect=3),
                           CL_M_MD)
    hd_h_pairs = check_len('hd_h', split_markers(hd_h, HD_H_MARKERS, expect=3),
                           HD_H_MD)
    hd_m_pairs = check_len('hd_m', split_markers(hd_m, HD_M_MARKERS, expect=6),
                           HD_M_MD)
    fc_h_pairs = check_len('fc_h', split_markers(fc_h, FC_H_MARKERS, expect=2),
                           FC_H_MD)
    fc_m_pairs = check_len('fc_m', split_markers(fc_m, FC_M_MARKERS, expect=3),
                           FC_M_MD)

    cells = []

    def md(text):
        cells.append(new_markdown_cell(text.strip('\n')))

    def code(text):
        cells.append(new_code_cell(text.strip('\n')))

    def cell(desc, src):
        """Ровно одна markdown-ячейка-пояснение перед каждой код-ячейкой."""
        md(desc)
        code(src)

    def sec_md(prefix):
        md(sec(secs, prefix))

    md(TITLE_SRC.format(raw=RAW_NAME, intro=intro))
    cell(SETUP_MD, SETUP_SRC)

    sec_md('Формат исходника')
    sec_md('Колонки исходника')
    cell(PARSER_MD, PARSER_SRC)

    # --- EDA ---
    eda_before = {1: ['Праздники', 'Выручка'],
                  4: ['Статус на графиках'],
                  20: ['Матрицы'],
                  24: ['Парциальная'],
                  29: ['Три и более']}
    eda_after = {3: ['Связка'],
                 28: ['Прочие']}
    cell(EDA_HELPERS_MD, eda_h)
    for i, (desc, chunk) in enumerate(eda_pairs):
        for p in eda_before.get(i, []):
            sec_md(p)
        cell(desc, chunk)
        for p in eda_after.get(i, []):
            sec_md(p)

    # --- Кластерный анализ ---
    sec_md('Кластерный анализ')
    for desc, chunk in cl_h_pairs:
        cell(desc, chunk)
    for desc, chunk in cl_m_pairs:
        cell(desc, chunk)

    # --- Скрытые зависимости ---
    sec_md('Скрытые зависимости')
    for desc, chunk in hd_h_pairs:
        cell(desc, chunk)
    for desc, chunk in hd_m_pairs:
        cell(desc, chunk)

    # --- Прогноз ---
    sec_md('Прогноз на квартал вперёд')
    for desc, chunk in fc_h_pairs:
        cell(desc, chunk)
    for desc, chunk in fc_m_pairs:
        cell(desc, chunk)

    md(CONCLUSION_SRC)
    return cells


def validate(cells):
    for i, c in enumerate(cells):
        if c.cell_type != 'code':
            continue
        if any(l.lstrip().startswith(('!', '%')) for l in c.source.splitlines()):
            continue
        try:
            ast.parse(c.source)
        except SyntaxError as e:
            raise SystemExit(f'ячейка {i}: SyntaxError {e}\n{c.source[:500]}')

    # требование: перед каждой код-ячейкой markdown-пояснение
    prev_md = True
    for i, c in enumerate(cells):
        if c.cell_type == 'markdown':
            prev_md = True
        else:
            if not prev_md:
                raise SystemExit(f'ячейка {i}: перед код-ячейкой нет markdown')
            prev_md = False

    srcs = [c.source for c in cells if c.cell_type == 'code']
    checks = [
        ("'dataset_enriched.csv' сохраняется", "'dataset_enriched.csv'"),
        ('cluster сохраняет clusters.csv', "os.path.join(BASE, 'clusters.csv')"),
        ('hidden читает clusters.csv', "os.path.join(BASE, 'clusters.csv')"),
        ('forecast читает enriched', "os.path.join(BASE, 'dataset_enriched.csv')"),
    ]
    joined = '\n@@@\n'.join(srcs)
    for name, needle in checks:
        if needle not in joined:
            raise SystemExit(f'проверка не прошла: {name}')

    parser_cell = next(c for c in cells
                       if c.cell_type == 'code' and 'dataset_parsed.csv' in c.source
                       and 'RAW_PATH' in c.source)
    td = tempfile.mkdtemp(prefix='parse_test_')
    try:
        shutil.copy(os.path.join(HERE, RAW_NAME), td)
        env = {'BASE': td, '__name__': '__main__'}
        buf = io.StringIO()
        old = sys.stdout
        sys.stdout = buf
        try:
            exec(parser_cell.source, env)
        finally:
            sys.stdout = old
        got = pd.read_csv(os.path.join(td, 'dataset_parsed.csv'))
        exp = pd.read_csv(os.path.join(HERE, 'dataset_parsed.csv'))
        pd.testing.assert_frame_equal(got, exp)
        print('парсер: round-trip с dataset_parsed.csv — OK')
    finally:
        shutil.rmtree(td, ignore_errors=True)


def main():
    cells = build()
    validate(cells)
    nb = new_notebook(
        cells=cells,
        metadata={
            'kernelspec': {'display_name': 'Python 3', 'language': 'python',
                           'name': 'python3'},
            'language_info': {'name': 'python', 'version': '3.10.12',
                              'mimetype': 'text/x-python',
                              'file_extension': '.py',
                              'pygments_lexer': 'ipython3'},
        },
    )
    nbformat.validate(nb)
    out = os.path.join(HERE, 'research.ipynb')
    with open(out, 'w', encoding='utf-8') as f:
        nbformat.write(nb, f)
    n_md = sum(1 for c in cells if c.cell_type == 'markdown')
    n_code = len(cells) - n_md
    print(f'research.ipynb: {len(cells)} ячеек ({n_md} md, {n_code} code), '
          f'{os.path.getsize(out) / 1024:.0f} КБ')


if __name__ == '__main__':
    main()
