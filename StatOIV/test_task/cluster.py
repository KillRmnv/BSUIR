import os
import gc
import ctypes

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns

from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.cluster import KMeans, DBSCAN
from sklearn.metrics import (silhouette_score, davies_bouldin_score,
                             calinski_harabasz_score, adjusted_rand_score,
                             normalized_mutual_info_score)
from sklearn.neighbors import NearestNeighbors
from scipy.spatial.distance import pdist
from scipy.cluster.hierarchy import dendrogram, linkage, fcluster
from scipy.stats import ks_2samp

pd.set_option("display.max_columns", None)
plt.style.use('seaborn-v0_8')
plt.rcParams['figure.figsize'] = (10, 6)

BASE = os.path.dirname(os.path.abspath(__file__))
FIGS = os.path.join(BASE, 'figs')
os.makedirs(FIGS, exist_ok=True)

K_MAX = 10
N_SIL = 10000
N_AGGL = 30000
RS = 42
PCA_CANDIDATES = [None, 0.80, 0.85, 0.90, 0.95]
LINKAGES = ['ward', 'complete', 'average', 'single']
DBSCAN_MS = [5, 10, 20]
GRID_Q = np.linspace(0.60, 0.95, 12)
EPS_CAP_MULT = 4
STRAT_COLORS = {'knee': 'tab:red', 'q0.90': 'tab:blue', 'best-sil': 'tab:green'}
STRAT_RU = {'knee': 'колено', 'q0.90': 'квантиль 0.90',
            'best-sil': 'лучший силуэт'}

gc.set_threshold(200, 20, 10)


def _gc_trim():
    gc.collect()
    try:
        ctypes.CDLL('libc.so.6').malloc_trim(0)
    except OSError:
        pass


def elbow_k(inertias):
    ks = sorted(inertias)
    x = np.array(ks, dtype=float)
    y = np.array([inertias[k] for k in ks], dtype=float)
    xn = (x - x.min()) / (x.max() - x.min())
    yn = (y - y.min()) / (y.max() - y.min())
    dist = np.abs((yn[-1] - yn[0]) * xn - (xn[-1] - xn[0]) * yn
                  + xn[-1] * yn[0] - yn[-1] * xn[0]) \
        / np.hypot(yn[-1] - yn[0], xn[-1] - xn[0])
    return int(x[int(np.argmax(dist))])


def silhouette_sampled(X, y, size=N_SIL, rs=RS):
    y = np.asarray(y)
    if len(np.unique(y)) < 2:
        return np.nan
    n = len(y)
    if n <= size:
        return float(silhouette_score(X, y))
    rng = np.random.default_rng(rs)
    parts = []
    for lab in np.unique(y):
        idx = np.flatnonzero(y == lab)
        take = min(len(idx), max(20, int(round(size * len(idx) / n))))
        parts.append(rng.choice(idx, size=take, replace=False))
    pos = np.concatenate(parts)
    ys = y[pos]
    if len(np.unique(ys)) < 2:
        return float(silhouette_score(X, y))
    return float(silhouette_score(X[pos], ys))


def auto_k(X, quiet=False):
    inertias, sils = {}, {}
    for k in range(1, K_MAX + 1):
        km = KMeans(n_clusters=k, random_state=RS, n_init=10).fit(X)
        inertias[k] = km.inertia_
        if k >= 2:
            sils[k] = silhouette_sampled(X.to_numpy(), km.labels_)
    k_elbow = elbow_k(inertias)
    k_sil = max(sils, key=sils.get)
    if not quiet:
        print_auto_k(inertias, sils, k_elbow, k_sil)
    return k_sil, k_elbow, inertias, sils


def print_auto_k(inertias, sils, k_elbow, k_sil):
    ks = sorted(inertias)
    deltas = {k: inertias[k - 1] - inertias[k] for k in ks if k > 1}
    rel = {k: deltas[k] / inertias[k - 1] for k in deltas}
    print("\nИнерции и дельты (автоподбор k):")
    for k in ks:
        d = (f"дельта={deltas[k]:.1f} (отн.={rel[k]:.1%})" if k in deltas
             else "")
        s = f"силуэт={sils[k]:.4f}" if k in sils else ""
        print(f"  k={k}: инерция={inertias[k]:.1f}  {d}  {s}")
    print(f"Колено (макс. расстояние от хорды кривой инерции): k={k_elbow}")
    print(f"Максимум силуэта: k={k_sil} (силуэт={sils[k_sil]:.4f})")
    print(f"Финальный k: {k_sil}")


def evaluate(name, labels, X, truths, verbose=True):
    labels = np.asarray(labels)
    uniq = set(labels.tolist())
    n_cl = len(uniq - {-1})
    n_noise = int((labels == -1).sum())
    if verbose:
        print(f"\n>>> Оценка: {name}")
        print(f"Найдено кластеров: {n_cl}")
        print(f"Выбросов (шум): {n_noise} ({n_noise / len(labels) * 100:.2f}%)")
    row = {"Алгоритм": name, "Кластеров": n_cl,
           "Шум_%": round(n_noise / len(labels) * 100, 2),
           "Silhouette": np.nan, "Davies-Bouldin": np.nan,
           "Calinski-Harabasz": np.nan}
    for tname in truths:
        row[f"ARI_{tname}"] = np.nan
        row[f"NMI_{tname}"] = np.nan
    if n_cl < 2:
        if verbose:
            print("Слишком мало кластеров для оценки метрик.")
        return row
    mask = labels != -1
    X_sub = X.to_numpy()[mask] if hasattr(X, 'to_numpy') else X[mask]
    y_sub = labels[mask]
    if len(np.unique(y_sub)) < 2:
        if verbose:
            print("После удаления шума остался один кластер.")
        return row
    sil = silhouette_sampled(X_sub, y_sub)
    db = davies_bouldin_score(X_sub, y_sub)
    ch = calinski_harabasz_score(X_sub, y_sub)
    if verbose:
        print(f"Силуэт: {sil:.3f} (стратиф. сэмпл <= {N_SIL})")
        print(f"Davies-Bouldin: {db:.3f}")
        print(f"Calinski-Harabasz: {ch:.1f}")
    row.update({"Silhouette": round(sil, 3), "Davies-Bouldin": round(db, 3),
                "Calinski-Harabasz": round(ch, 1)})
    for tname, tvals in truths.items():
        t = np.asarray(tvals)[mask]
        ari = adjusted_rand_score(t, y_sub)
        nmi = normalized_mutual_info_score(t, y_sub)
        if verbose:
            print(f"ARI vs {tname}: {ari:.3f} | NMI vs {tname}: {nmi:.3f} "
                  f"(псевдо-истина)")
        row[f"ARI_{tname}"] = round(ari, 3)
        row[f"NMI_{tname}"] = round(nmi, 3)
    return row


def pca_search(feats_df, tag):
    Xs = StandardScaler().fit_transform(feats_df)
    results, best = [], None
    for thr in PCA_CANDIDATES:
        if thr is None:
            arr = Xs
        else:
            arr = PCA(n_components=thr, random_state=RS).fit_transform(Xs)
        cols = [f'PC_{i + 1}' for i in range(arr.shape[1])]
        X = pd.DataFrame(arr, columns=cols, index=feats_df.index)
        k_sil, k_elbow, inertias, sils = auto_k(X, quiet=True)
        score = sils[k_sil]
        results.append({'PCA': 'нет' if thr is None else thr,
                        'PC': arr.shape[1], 'k*': k_sil,
                        'силуэт': round(score, 4)})
        if best is None or score > best['score']:
            best = {'score': score, 'thr': thr, 'X': X, 'k': k_sil,
                    'k_elbow': k_elbow, 'inertias': inertias, 'sils': sils}
    print("\nПодбор PCA (каждый кандидат: перебор k=1..10, k по силуэту):")
    print(pd.DataFrame(results).to_string(index=False))
    label = 'нет' if best['thr'] is None else best['thr']
    print(f"Выбран PCA: {label} ({best['X'].shape[1]} PC), "
          f"силуэт={best['score']:.4f}, k={best['k']}")
    best['results'] = results
    return best


def stratified_positions(X, size):
    c1, c2 = X.columns[0], X.columns[1]
    q1 = pd.qcut(X[c1], 5, labels=False, duplicates='drop')
    q2 = pd.qcut(X[c2], 5, labels=False, duplicates='drop')
    keys = (q1.astype(str) + '_' + q2.astype(str)).to_numpy()
    uniq, inv = np.unique(keys, return_inverse=True)
    n = len(keys)
    counts = np.bincount(inv)
    rng = np.random.default_rng(RS)
    chosen = []
    for i in range(len(uniq)):
        pool = np.flatnonzero(inv == i)
        take = min(max(3, int(round(counts[i] * size / n))), len(pool))
        chosen.append(rng.choice(pool, size=take, replace=False))
    chosen = np.concatenate(chosen)
    if len(chosen) > size:
        chosen = rng.choice(chosen, size=size, replace=False)
    print(f"Стратифицированный сэмпл: {len(uniq)} страт "
          f"(квинтили {c1}×{c2}), {len(chosen)} строк")
    return np.sort(chosen)


def check_sample(raw, truths, sample_pos):
    sub = raw.iloc[sample_pos]
    print("Представительность сэмпла (оригинал vs сэмпл):")
    for col in raw.columns:
        a = raw[col].to_numpy()
        b = sub[col].to_numpy()
        ks = ks_2samp(a, b).statistic
        m0, m1 = a.mean(), b.mean()
        shift = (m1 - m0) / abs(m0) * 100 if m0 else 0.0
        flag = 'ок' if ks < 0.05 else 'ВНИМАНИЕ: KS>0.05'
        print(f"  {col}: KS={ks:.4f} ({flag}), ср. {m0:.3f} -> {m1:.3f} "
              f"({shift:+.1f}%)")
    for tname, tv in truths.items():
        tv = np.asarray(tv, dtype=float)
        p0, p1 = tv.mean(), tv[sample_pos].mean()
        dpp = (p1 - p0) * 100
        flag = 'ок' if abs(dpp) < 1.0 else 'ВНИМАНИЕ: >1 п.п.'
        print(f"  доля {tname}: {p0:.4f} -> {p1:.4f} ({dpp:+.2f} п.п.) ({flag})")


def linkage_compare(X, k, tag, raw, truths):
    n = min(N_AGGL, len(X))
    idx = stratified_positions(X, n)
    Xs = X.iloc[idx]
    check_sample(raw, truths, idx)
    agg_truths = {t: np.asarray(v)[idx] for t, v in truths.items()}
    print("\nСравнение linkage (pdist один раз, метки срезом fcluster):")
    Y = pdist(Xs.to_numpy())
    rows, trees, labels_all = [], {}, {}
    for m in LINKAGES:
        linked = linkage(Y, method=m)
        trees[m] = linked
        lab = fcluster(linked, k, criterion='maxclust')
        n_found = len(set(lab.tolist()))
        if n_found != k:
            print(f"Внимание: {m} дал {n_found} кластеров из {k} (ties в дереве)")
        labels_all[m] = lab
        rows.append(evaluate(f'Agglomerative {m} (сэмпл {n}, k={k})',
                             lab, Xs, agg_truths, verbose=False))
    del Y
    _gc_trim()
    table = pd.DataFrame(rows)
    print(table.to_string(index=False))
    valid = table.dropna(subset=['Silhouette'])
    best_name = valid.loc[valid['Silhouette'].idxmax(), 'Алгоритм'] \
        .split()[1]
    print(f"Лучший linkage по силуэту: {best_name}")

    full = np.full(len(X), np.nan)
    full[idx] = labels_all[best_name]
    return full, idx, labels_all[best_name], Xs, rows, best_name, trees, n


def kdist(X, ms):
    nn = NearestNeighbors(n_neighbors=ms)
    nn.fit(X)
    return np.sort(nn.kneighbors(X, return_distance=True)[0][:, -1])


def knee_eps(d):
    y = d.astype(float)
    if y.max() == y.min():
        return float(y[-1])
    x = np.arange(len(y), dtype=float)
    xn = (x - x[0]) / (x[-1] - x[0])
    yn = (y - y.min()) / (y.max() - y.min())
    dist = np.abs((yn[-1] - yn[0]) * xn - (xn[-1] - xn[0]) * yn
                  + xn[-1] * yn[0] - yn[-1] * xn[0]) \
        / np.hypot(yn[-1] - yn[0], xn[-1] - xn[0])
    return float(y[int(np.argmax(dist))])


def dbscan_compare(X, tag, truths):
    rows, sweep10 = [], []
    kdist_by_ms, eps_by_ms, eps10 = {}, {}, {}
    best = None
    for ms in DBSCAN_MS:
        d = kdist(X, ms)
        kdist_by_ms[ms] = d
        eps = {'knee': knee_eps(d), 'q0.90': float(np.quantile(d, 0.90))}
        cap = max(eps['knee'] * EPS_CAP_MULT, float(np.quantile(d, 0.95)))
        print(f"k-distance (ms={ms}): knee={eps['knee']:.3f}, "
              f"q0.95={np.quantile(d, 0.95):.3f}, колпак eps={cap:.3f}")
        gbest = None
        for q in GRID_Q:
            e = float(np.quantile(d, q))
            if e > cap:
                print(f"grid q={q:.3f} ms={ms}: eps={e:.3f} выше колпака "
                      f"{cap:.3f} — пропуск (риск OOM)")
                continue
            lab = DBSCAN(eps=e, min_samples=ms).fit_predict(X)
            row = evaluate(f'grid q={q:.3f} ms={ms}', lab, X, truths,
                           verbose=False)
            sil = row['Silhouette']
            if ms == 10:
                sweep10.append({'q': round(q, 3), 'eps': round(e, 4),
                                'clusters': row['Кластеров'],
                                'noise': row['Шум_%'],
                                'sil': sil})
            if sil == sil and (gbest is None or sil > gbest[1]):
                gbest = (e, sil)
            _gc_trim()
        eps['best-sil'] = gbest[0] if gbest else eps['q0.90']
        eps_by_ms[ms] = eps
        if ms == 10:
            eps10 = dict(eps)
        for sname, e in eps.items():
            lab = DBSCAN(eps=e, min_samples=ms).fit_predict(X)
            row = evaluate(f'DBSCAN ms={ms} {sname} (eps={e:.3f})', lab, X,
                           truths, verbose=False)
            rows.append(row)
            sil = row['Silhouette']
            if sil == sil and (best is None or sil > best['sil']):
                best = {'sil': sil, 'labels': lab, 'eps': e, 'ms': ms,
                        'strat': sname}
            _gc_trim()

    table = pd.DataFrame(rows)
    print("\nСравнение DBSCAN (min_samples × стратегия eps):")
    print(table.to_string(index=False))
    if best is None:
        e = eps10['q0.90']
        best = {'sil': np.nan, 'labels': DBSCAN(eps=e, min_samples=10)
                .fit_predict(X), 'eps': e, 'ms': 10, 'strat': 'fallback'}
        print("Ни одна комбинация не дала валидных кластеров, фолт: ms=10, q0.90")
    print(f"Лучший DBSCAN по силуэту: ms={best['ms']}, "
          f"eps={best['eps']:.3f} ({best['strat']}), силуэт={best['sil']:.3f}")
    return best, rows, kdist_by_ms, eps_by_ms, sweep10


# --- Графики кластерного анализа ---
def draw_pca_search(tag, results):
    plt.figure(figsize=(10, 6))
    xs = [f"{'нет' if r['PCA'] is None else r['PCA']}\n{r['PC']} комп., "
          f"k={r['k*']}" for r in results]
    plt.bar(xs, [r['силуэт'] for r in results], color='teal')
    for i, r in enumerate(results):
        plt.text(i, r['силуэт'], f"{r['силуэт']:.3f}", ha='center',
                 va='bottom')
    plt.ylabel('Силуэт (оценка на выборке)')
    plt.title(f'{tag}: подбор порога PCA по силуэту')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, f'cluster_{tag}_pca.png'))
    plt.close()


def plot_curves(tag, inertias, sils, k_elbow, k_sil):
    ks = sorted(inertias)
    deltas = [inertias[k - 1] - inertias[k] for k in ks if k > 1]
    fig, ax1 = plt.subplots(figsize=(10, 6))
    ax1.plot(ks, [inertias[k] for k in ks], marker='o', color='steelblue',
             label='Инерция')
    ax1.axvline(k_elbow, color='gray', ls='--', label=f'Колено k={k_elbow}')
    ax1.set_xlabel('k')
    ax1.set_ylabel('Инерция', color='steelblue')
    ax1.tick_params(axis='y', labelcolor='steelblue')
    ax2 = ax1.twinx()
    ax2.bar(ks[1:], deltas, alpha=0.3, color='salmon', label='Δ инерции')
    ax2.set_ylabel('Δ инерции', color='salmon')
    ax1.set_title(f'{tag}: метод локтя — инерция и дельты изменений')
    fig.legend(loc='upper right', bbox_to_anchor=(0.9, 0.9))
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, f'cluster_{tag}_elbow.png'))
    plt.close()

    plt.figure(figsize=(10, 6))
    plt.plot(sorted(sils), [sils[k] for k in sorted(sils)], marker='o',
             color='teal')
    plt.axvline(k_sil, color='gray', ls='--', label=f'argmax k={k_sil}')
    plt.xlabel('k')
    plt.ylabel('Силуэт (оценка на выборке)')
    plt.title(f'{tag}: силуэт по k')
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, f'cluster_{tag}_silhouette.png'))
    plt.close()


def draw_linkage_trees(tag, trees, k, n):
    fig, axes = plt.subplots(2, 2, figsize=(16, 10))
    for ax, m in zip(axes.flat, LINKAGES):
        dendrogram(trees[m], truncate_mode='lastp', p=30, ax=ax)
        ax.set_title(f'{m} (стратиф. сэмпл {n} строк)')
        ax.tick_params(labelsize=7)
    fig.suptitle(f'{tag}: дендрограммы по linkage (k={k})')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, f'cluster_{tag}_linkages.png'))
    plt.close()


def draw_dbscan_strategies(tag, kdist_by_ms, eps_by_ms):
    fig, axes = plt.subplots(1, 3, figsize=(18, 5))
    for ax, ms in zip(axes, DBSCAN_MS):
        ax.plot(kdist_by_ms[ms], lw=0.8)
        ax.set_title(f'Расстояние до k-го соседа (k = {ms})')
        ax.set_ylabel('расстояние до k-го соседа')
        ax.set_xlabel('точки (отсортированы)')
        for sname, e in eps_by_ms[ms].items():
            ax.axhline(e, color=STRAT_COLORS[sname], ls='--', lw=1,
                       label=f'{STRAT_RU[sname]}: {e:.3f}')
        ax.legend(fontsize=8, loc='upper left')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, f'cluster_{tag}_dbscan_strategies.png'))
    plt.close()


def draw_dbscan_sweep(tag, sweep10, eps10):
    sw = pd.DataFrame(sweep10)
    fig, axes = plt.subplots(1, 3, figsize=(18, 5))
    for ax, (col, title) in zip(axes, [('clusters', 'Кластеров'),
                                       ('noise', 'Шум, %'),
                                       ('sil', 'Силуэт')]):
        ax.plot(sw['eps'], sw[col], marker='o', ms=4, color='teal')
        for sname, e in eps10.items():
            ax.axvline(e, color=STRAT_COLORS[sname], ls='--', lw=1,
                       label=f'{STRAT_RU[sname]}: {e:.4g}')
        ax.set_xscale('log')
        ax.set_xlabel('Порог eps (лог. шкала)')
        ax.set_title(f'Перебор порога eps (ms=10): {title}')
        ax.legend(fontsize=7)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, f'cluster_{tag}_dbscan_sweep.png'))
    plt.close()


def draw_scatter(tag, X, kmeans_labels, dbscan_labels):
    x2 = X.iloc[:, :2].to_numpy()
    c1 = X.columns[0].replace('PC_', 'компонента ')
    c2 = X.columns[1].replace('PC_', 'компонента ')
    fig, axes = plt.subplots(1, 2, figsize=(16, 6))
    sns.scatterplot(x=x2[:, 0], y=x2[:, 1], hue=kmeans_labels,
                    palette='viridis', s=20, ax=axes[0], legend='brief')
    axes[0].set_title(f'{tag}: KMeans ({c1} vs {c2})')
    sns.scatterplot(x=x2[:, 0], y=x2[:, 1], hue=dbscan_labels,
                    palette='viridis', s=20, ax=axes[1], legend='brief')
    axes[1].set_title(f'{tag}: DBSCAN лучший ({c1} vs {c2}, -1 = шум)')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, f'cluster_{tag}_scatter.png'))
    plt.close()


def draw_sizes(tag, kmeans_labels, dbscan_labels):
    sizes = pd.DataFrame({'KMeans': pd.Series(kmeans_labels)
                          .value_counts().sort_index(),
                          'DBSCAN': pd.Series(dbscan_labels)
                          .value_counts().sort_index()})
    sizes.plot(kind='bar', figsize=(10, 6),
               color=['steelblue', 'darkorange'])
    plt.title(f'{tag}: размеры кластеров')
    plt.xlabel('алгоритм')
    plt.ylabel('строк')
    plt.xticks(rotation=0)
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, f'cluster_{tag}_sizes.png'))
    plt.close()


def draw_profile(tag, mean_raw):
    z = (mean_raw - mean_raw.mean()) / mean_raw.std(ddof=0)
    plt.figure(figsize=(10, 4 + 0.4 * mean_raw.shape[1]))
    sns.heatmap(z, annot=mean_raw.round(2).to_numpy(), fmt='',
                cmap='coolwarm', center=0)
    plt.title(f'{tag}: профили кластеров KMeans (цвет = z, в ячейке — среднее)')
    plt.tight_layout()
    plt.savefig(os.path.join(FIGS, f'cluster_{tag}_profile.png'))
    plt.close()


def run(tag, title, feats_df, truths):
    print("\n" + "=" * 60)
    print(f"ПРОГОН {tag}: {title} (строк: {len(feats_df)})")
    print("=" * 60)
    print("Фичи:", list(feats_df.columns))

    pca_best = pca_search(feats_df, tag)
    X = pca_best['X']
    k_final = pca_best['k']
    print_auto_k(pca_best['inertias'], pca_best['sils'],
                 pca_best['k_elbow'], k_final)
    draw_pca_search(tag, pca_best['results'])
    plot_curves(tag, pca_best['inertias'], pca_best['sils'],
                pca_best['k_elbow'], k_final)

    labels_kmeans = KMeans(n_clusters=k_final, random_state=RS,
                           n_init=10).fit_predict(X)
    full_agg, agg_idx, agg_lab, X_agg, agg_rows, agg_best, agg_trees, agg_n = \
        linkage_compare(X, k_final, tag, feats_df, truths)
    draw_linkage_trees(tag, agg_trees, k_final, agg_n)
    del agg_trees, X_agg, agg_lab, agg_idx, agg_best, agg_n
    _gc_trim()
    db_best, db_rows, kdist_by_ms, eps_by_ms, sweep10 = dbscan_compare(
        X, tag, truths)
    draw_dbscan_strategies(tag, kdist_by_ms, eps_by_ms)
    draw_dbscan_sweep(tag, sweep10, eps_by_ms[10])
    del kdist_by_ms, eps_by_ms, sweep10
    _gc_trim()

    kmeans_row = evaluate(f'KMeans (k={k_final})', labels_kmeans, X, truths)
    table = pd.DataFrame([kmeans_row] + agg_rows + db_rows)
    print("\nИтоговая таблица:")
    print(table.to_string(index=False))

    prof = feats_df.copy()
    prof['cluster'] = labels_kmeans
    mean_raw = prof.groupby('cluster').mean()
    draw_scatter(tag, X, labels_kmeans, db_best['labels'])
    draw_sizes(tag, labels_kmeans, db_best['labels'])
    draw_profile(tag, mean_raw)
    for tname, tv in truths.items():
        tv = np.asarray(tv)
        mean_raw[f'share_{tname}'] = pd.DataFrame(
            {'c': labels_kmeans, 'v': tv.astype(float)}
        ).groupby('c')['v'].mean()
    summary = mean_raw.reset_index()
    summary.insert(0, 'algorithm', f'{tag}_KMeans')
    labels_df = pd.DataFrame({'kmeans_label': labels_kmeans,
                              'agglom_label': full_agg,
                              'dbscan_label': db_best['labels']},
                             index=feats_df.index)
    return labels_df, table, summary


if __name__ == "__main__":
    df = pd.read_csv(os.path.join(BASE, 'dataset_enriched.csv'))

    feats_a = df[['price', 'count', 'profit_per_item', 'revenue', 'profit']]
    truths_a = {'status': (df['status'] == 'Returned').astype(int).to_numpy(),
                'is_rental': df['is_rental'].to_numpy()}
    res_a, table_a, sum_a = run('A', 'строки-позиции', feats_a, truths_a)
    out_a = pd.concat([df[['order_id', 'status', 'is_rental']], res_a], axis=1)
    out_a.to_csv(os.path.join(BASE, 'clusters.csv'), index=True,
                 index_label='row_id')
    del res_a, out_a, feats_a, truths_a
    _gc_trim()

    df['is_returned_row'] = df['status'] == 'Returned'
    orders = df.groupby('order_id').agg(
        n_lines=('price', 'size'),
        order_revenue=('revenue', 'sum'),
        order_profit=('profit', 'sum'),
        returned_share=('is_returned_row', 'mean'),
        rental_share=('is_rental', 'mean')).reset_index()
    feats_b = orders[['n_lines', 'order_revenue', 'order_profit',
                      'returned_share', 'rental_share']]
    truths_b = {'is_multi': (orders['n_lines'] > 1).astype(int).to_numpy(),
                'has_rental': (orders['rental_share'] > 0).astype(int).to_numpy()}
    res_b, table_b, sum_b = run('B', 'заказы', feats_b, truths_b)
    out_b = pd.concat([orders[['order_id']], res_b], axis=1)
    out_b.to_csv(os.path.join(BASE, 'orders_clusters.csv'), index=False)

    summary = pd.concat([sum_a, sum_b], ignore_index=True)
    summary.to_csv(os.path.join(BASE, 'cluster_summary.csv'), index=False)
    pd.concat([table_a.assign(run='A'), table_b.assign(run='B')],
              ignore_index=True).to_csv(os.path.join(BASE, 'cluster_results.csv'),
                                        index=False)
    print("\nСохранено: clusters.csv, orders_clusters.csv, cluster_summary.csv, "
          "cluster_results.csv")
