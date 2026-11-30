#!/usr/bin/env python3
"""«Датчик настроения» рынка — идея пользователя 2026-11-30 (рынок = неуверенное существо: страх, жадность, усталость).
Предрегистрация в PREREG.md. Пять состояний по каждой монете каждый час (только прошлые данные):
  G1 усталость   — ход последних 3 ч / ход предыдущих 3 ч в ту же сторону (<1 — замедление);
  G2 лёгкость    — насколько цена ушла больше/меньше, чем «оплачено» чистым потоком агрессора (остаток регрессии за 30 дней):
                   >0 — легко, продавцов нет; <0 — усилие без результата (поглощение);
  G3 жадность    — изменение открытого интереса за 6 ч в сторону хода (z к 30 дням): >0 — доборы, <0 — бегство;
  G4 терпение    — сколько из 48 последних часов цена стояла у края диапазона в сторону хода (в пределах 0.5 ATR);
  G5 испуг       — всплеск: |ход часа| ≥ 2.5 ATR и объём ≥ 3× медианы недели; что дальше.
Проверка 1: для G1–G4 — бары, где за 6 ч ушли ≥ 1 ATR (раз в 4 ч), квинтили (пороги по выборке A), будущий ход в сторону
движения через 4 и 24 ч (вход на следующем открытии), в б.п. Выборки A (24 монеты до 06.2026), B (30 новых), C (все, 06–10.2026).
Проверка 2: сделки v1.2 по терцилям каждого состояния (ср. R). Проверка 3: G5 — продолжение/откат после испуга."""
import glob, os, sys
import numpy as np
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v12_improve as V  # noqa: E402
ls = V.ls; H = V.H; HOLD = V.HOLD
from numpy.lib.stride_tricks import sliding_window_view as swv  # noqa: E402


def past_z(x, win=720, minn=300):
    s = pd.Series(x)
    m = s.rolling(win, min_periods=minn).mean().shift(1); sd = s.rolling(win, min_periods=minn).std().shift(1)
    return ((s - m) / sd).values


def gauges(d, atr):
    c, h, l, qv, tb, oi = d['c'], d['h'], d['l'], d['qv'], d['tb'], d['oi']
    n = len(c); out = {}
    R6 = np.full(n, np.nan); R6[6:] = c[6:] / c[:-6] - 1
    nf = 2 * tb - qv                                   # чистый поток агрессора (купили − продали), в $
    qm = pd.Series(qv).rolling(168, min_periods=100).mean().shift(1).values
    F6 = pd.Series(nf).rolling(6).sum().values / (qm * 6)
    # остаток регрессии R6 на F6 по прошлым 720 ч
    a, b = pd.Series(F6), pd.Series(R6)
    cov = (a * b).rolling(720, min_periods=300).mean().shift(1) - a.rolling(720, min_periods=300).mean().shift(1) * b.rolling(720, min_periods=300).mean().shift(1)
    var = a.rolling(720, min_periods=300).var(ddof=0).shift(1)
    beta = (cov / var).values; alpha = (b.rolling(720, min_periods=300).mean().shift(1) - beta * a.rolling(720, min_periods=300).mean().shift(1)).values
    res = R6 - (alpha + beta * F6)
    res_sd = pd.Series(res).rolling(720, min_periods=300).std().shift(1).values
    oi = np.where(oi > 0, oi, np.nan)
    doi6 = np.full(n, np.nan); doi6[6:] = oi[6:] / oi[:-6] - 1
    doi6[np.abs(doi6) > 0.5] = np.nan
    zoi = past_z(doi6)
    hw = np.full(n, np.nan); lw = np.full(n, np.nan); pu = np.full(n, np.nan); pd_ = np.full(n, np.nan)
    if n > 60:
        H48 = swv(h, 48); L48 = swv(l, 48)           # окно, оканчивающееся на баре i (индекс i-47)
        mx = H48.max(1); mn = L48.min(1); at = atr[47:]
        pu[47:] = (H48 >= (mx - 0.5 * at)[:, None]).sum(1)
        pd_[47:] = (L48 <= (mn + 0.5 * at)[:, None]).sum(1)
    for o in (1, -1):
        m3 = np.full(n, np.nan); p3 = np.full(n, np.nan)
        m3[6:] = o * (c[6:] - c[3:-3]); p3[6:] = o * (c[3:-3] - c[:-6])
        fat = np.where(p3 > 0.2 * atr, np.clip(m3 / p3, -3, 3), np.nan)
        out[o] = dict(G1=fat, G2=o * res / res_sd, G3=o * zoi, G4=pu if o == 1 else pd_)
    out['R6'] = R6
    return out


def fwd(d, i, o, k):
    o_, c = d['o'], d['c']
    return o * (c[i + k] / o_[i + 1] - 1) * 1e4


def main():
    dirs = sys.argv[1:3]
    V.DIRS = dirs; ls.DATA = dirs[0]; V.REG = ls.btc_regime(ls.load('BTCUSDT'))
    rows = []; shocks = []; G = {}
    for k, dd in enumerate(dirs):
        ls.DATA = dd
        for p in sorted(glob.glob(f'{dd}/*_1h.csv')):
            sym = os.path.basename(p)[:-7]; d = ls.load(sym)
            if d is None or len(d['c']) < 3000:
                continue
            f = ls.features(d); atr = f['atr']; g = gauges(d, atr); G[sym] = (d['t'].astype(np.int64), g)
            t = d['t'].astype(np.int64); c = d['c']; n = len(c)
            for i in range(800, n - 25, 4):
                if not atr[i] > 0 or not np.isfinite(g['R6'][i]):
                    continue
                mv = c[i] - c[i - 6]
                if abs(mv) < atr[i]:
                    continue
                o = 1 if mv > 0 else -1
                grp = 'C' if t[i] >= HOLD else 'AB'[k]
                rows.append([grp] + [g[o][x][i] for x in ('G1', 'G2', 'G3', 'G4')] + [fwd(d, i, o, 4), fwd(d, i, o, 24)])
            # испуг
            med = pd.Series(d['qv']).rolling(168, min_periods=100).median().shift(1).values
            for i in range(800, n - 26):
                r1 = c[i] - d['o'][i]
                if atr[i] > 0 and abs(r1) >= 2.5 * atr[i] and med[i] > 0 and d['qv'][i] >= 3 * med[i]:
                    o = 1 if r1 > 0 else -1
                    nxt = o * (c[i + 1] - d['o'][i + 1])
                    shocks.append(['C' if t[i] >= HOLD else 'AB'[k], o, fwd(d, i, o, 4), fwd(d, i, o, 24),
                                   'follow' if nxt > 0 else 'calm', o * (c[i + 25] / d['o'][i + 2] - 1) * 1e4])
    df = pd.DataFrame(rows, columns=['g', 'G1', 'G2', 'G3', 'G4', 'f4', 'f24'])
    L = ['# Датчик настроения рынка', '', 'Будущий ход в сторону движения последних 6 ч, б.п. (без издержек; круг сделки ≈ 16 б.п.).',
         f'Наблюдений: A {sum(df.g == "A")}, B {sum(df.g == "B")}, C {sum(df.g == "C")}.', '']
    names = {'G1': 'Усталость (ход 3ч / пред. 3ч; низ = замедление)', 'G2': 'Лёгкость (низ = усилие без результата)',
             'G3': 'Жадность (OI в сторону хода; низ = бегство)', 'G4': 'Терпение у края (часов из 48)'}
    for gname, title in names.items():
        sub = df[['g', gname, 'f4', 'f24']].dropna()
        cuts = np.unique(np.nanquantile(sub[sub.g == 'A'][gname], [0.2, 0.4, 0.6, 0.8]))
        sub = sub.assign(q=np.searchsorted(cuts, sub[gname].values, side='right') + 1)
        L += [f'## {title}', '', '| квинтиль | A: 4ч / 24ч | B: 4ч / 24ч | C: 4ч / 24ч |', '|---|---|---|---|']
        for q in sorted(sub.q.unique()):
            cells = []
            for g in 'ABC':
                x = sub[(sub.g == g) & (sub.q == q)]
                cells.append(f'{x.f4.mean():+.1f} / {x.f24.mean():+.1f} ({len(x)})' if len(x) else '—')
            L.append(f'| Q{q} | ' + ' | '.join(cells) + ' |')
        sp = []
        for g in 'ABC':
            x = sub[sub.g == g]
            sp.append(f'{g}: {x[x.q == x.q.max()].f24.mean() - x[x.q == x.q.min()].f24.mean():+.1f}')
        L += ['', 'Разница верх − низ через 24 ч: ' + ', '.join(sp), '']
        print('\n'.join(L[-12:]), flush=True)
    # испуг
    sh = pd.DataFrame(shocks, columns=['g', 'o', 'f4', 'f24', 'nxt', 'f24b'])
    L += ['## Испуг (всплеск ≥ 2.5 ATR и объём ≥ 3× недели)', '',
          '| выборка | n | сразу: 4ч / 24ч | следующий час продолжил → далее 24ч | следующий час откатил → далее 24ч |', '|---|---|---|---|---|']
    for g in 'ABC':
        x = sh[sh.g == g]
        if len(x):
            fo, ca = x[x.nxt == 'follow'], x[x.nxt == 'calm']
            L.append(f'| {g} | {len(x)} | {x.f4.mean():+.1f} / {x.f24.mean():+.1f} | {fo.f24b.mean():+.1f} ({len(fo)}) | {ca.f24b.mean():+.1f} ({len(ca)}) |')
    for oo, nm in ((1, 'вверх'), (-1, 'вниз')):
        x = sh[(sh.o == oo) & (sh.g != 'C')]
        L.append(f'\nИспуг {nm} (A+B): {len(x)} случаев, 24ч {x.f24.mean():+.1f} б.п.')
    # v1.2 по терцилям
    L += ['', '## Сделки v1.2 по состоянию на сигнальном баре (ср. R, издержки ×1)', '']
    tr, _ = V.collect(dirs, 1, 1.0)
    for x in tr:
        t, g = G[x['sym']]; i = int(np.searchsorted(t, x['ti']))
        for gname in ('G1', 'G2', 'G3', 'G4'):
            x[gname] = g[x['s']][gname][i] if i < len(t) and t[i] == x['ti'] else np.nan
    td = pd.DataFrame(tr)
    td['g'] = np.where(td.t >= HOLD, 'C', td.grp)
    for gname, title in names.items():
        sub = td[['g', gname, 'R']].dropna()
        cuts = np.unique(np.nanquantile(sub[sub.g == 'A'][gname], [1 / 3, 2 / 3]))
        sub = sub.assign(q=np.searchsorted(cuts, sub[gname].values, side='right') + 1)
        L.append(f'**{title}** — ' + '; '.join(
            f'{g}: ' + ' / '.join(f'{sub[(sub.g == g) & (sub.q == q)].R.mean():+.2f}' for q in sorted(sub.q.unique()))
            for g in 'ABC') + '  (низ / середина / верх)')
    print('\n'.join(L[-20:]))
    os.makedirs('p2_out', exist_ok=True); open('p2_out/MOOD.md', 'w').write('\n'.join(L))
    print('\n=====\n' + '\n'.join(L))


if __name__ == '__main__':
    main()
