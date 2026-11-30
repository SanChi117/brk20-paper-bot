#!/usr/bin/env python3
"""v1.2 + «лёгкость» пробоя (G2 из mood.py): пробой, который прошёл больше, чем оплачено реальным потоком покупок/продаж
(тонкий стакан), — слабее. Предрегистрация 2026-11-30 в PREREG.md. Порог — верхняя треть G2 по сделкам выборки A."""
import sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v12_improve as V  # noqa: E402
import mood as M  # noqa: E402
ls = V.ls


def main():
    dirs = sys.argv[1:3]; V.DIRS = dirs; ls.DATA = dirs[0]; V.REG = ls.btc_regime(ls.load('BTCUSDT'))
    G = {}
    for dd in dirs:
        ls.DATA = dd
        import glob
        for p in glob.glob(f'{dd}/*_1h.csv'):
            s = os.path.basename(p)[:-7]; d = ls.load(s)
            if d is None or len(d['c']) < 2000:
                continue
            f = ls.features(d); G[s] = (d['t'].astype(np.int64), M.gauges(d, f['atr']))
    out = ['# v1.2 + лёгкость пробоя', '']
    for cm in (1, 2):
        tr, rets = V.collect(dirs, cm, 1.0)
        for x in tr:
            t, g = G[x['sym']]; i = int(np.searchsorted(t, x['ti']))
            x['ease'] = g[x['s']]['G2'][i] if i < len(t) and t[i] == x['ti'] else np.nan
        cut = np.nanquantile([x['ease'] for x in tr if x['grp'] == 'A' and x['t'] < V.HOLD], 2 / 3)
        if cm == 1:
            out.append(f'Порог верхней трети по A: {cut:.2f} (в единицах std остатка).\n')
        VAR = [('База v1.2', lambda x, op, rs, R: 1.0),
               ('E1 лёгкий пробой (верх. треть) → пропуск', lambda x, op, rs, R: 0.0 if x['ease'] > cut else 1.0),
               ('E2 лёгкий пробой → ×0.5', lambda x, op, rs, R: 0.5 if x['ease'] > cut else 1.0)]
        out += [f'## Издержки ×{cm}', '', '| вариант | A | B | C |', '|---|---|---|---|']
        for name, mult in VAR:
            cells = []
            for g, sel in (('A', lambda x: x['grp'] == 'A' and x['t'] < V.HOLD), ('B', lambda x: x['grp'] == 'B' and x['t'] < V.HOLD),
                           ('C', lambda x: x['t'] >= V.HOLD)):
                eq, dd_, n, _, _ = V.equity([x for x in tr if sel(x)], mult, rets)
                yrs = 4.33 if g != 'C' else 5 / 12
                cells.append(f'×{eq:.2f} / {dd_*100:.0f}% / MAR {(eq ** (1 / yrs) - 1) / dd_:.2f} ({n})')
            out.append(f'| {name} | ' + ' | '.join(cells) + ' |'); print(out[-1], flush=True)
        out.append('')
        if cm == 1:
            out.append('Ср. R по годам (A+B): лёгкие / остальные — ' + ', '.join(
                f"{y}: {np.mean([x['R'] for x in tr if x['ease'] > cut and np.datetime64(x['t'], 'ms').astype(object).year == y]):+.2f} / "
                f"{np.mean([x['R'] for x in tr if x['ease'] <= cut and np.datetime64(x['t'], 'ms').astype(object).year == y]):+.2f}"
                for y in range(2022, 2027)) + '\n')
    print('\n=====\n' + '\n'.join(out))


if __name__ == '__main__':
    main()
