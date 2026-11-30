#!/usr/bin/env python3
"""«Кластеры-лайт»: что происходило ВНУТРИ часа пробоя v1.2 по минутным свечам Binance (объём и агрессор по минутам).
Предрегистрация 2026-11-30 в PREREG.md. Признаки на сигнальном часе (все — до входа, вход на открытии следующего часа):
  K1 принятие   — доля объёма часа, прошедшая в минутах с закрытием за уровнем пробоя (цену «приняли» за уровнем);
  K2 дельта     — чистая дельта агрессора после первого закрытия минуты за уровнем, / объём часа, в сторону пробоя;
  K3 поздняя    — доля дельты часа, пришедшаяся на последние 20 минут (догоняющие в конце);
  K4 поглощение — за 3 ч до пробоя, минуты у уровня (±0.3 ATR): встречная агрессия / объём (продают в уровень, а он держит);
  K5 рывок      — доля хода часа, сделанная за одну самую сильную минуту (рывок против ровного давления).
Проверка: направление и порог (худшая треть) выбираются ТОЛЬКО по выборке A; на B и C — проверка. Критерий v12_improve:
MAR ≥ +10% к базе на A и B при издержках ×1 и ×2, C не хуже базы. Плюс таблица ср. R по третям для всех выборок."""
import csv, io, os, sys, zipfile, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v12_improve as V  # noqa: E402
ls = V.ls; H = V.H; M = 60000
CACHE = os.environ.get('K1M_CACHE', '/tmp/k1m')


def day_file(sym, day):
    os.makedirs(CACHE, exist_ok=True)
    p = f'{CACHE}/{sym}-{day}.npy'
    if os.path.exists(p):
        return np.load(p)
    u = f'https://data.binance.vision/data/futures/um/daily/klines/{sym}/1m/{sym}-1m-{day}.zip'
    arr = np.zeros((0, 7))
    for _ in range(3):
        try:
            z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(u, timeout=60).read()))
            rows = [r for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r and r[0].isdigit()]
            # t, o, h, l, c, quote volume, taker buy quote volume
            arr = np.array([[float(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7]), float(r[10])] for r in rows])
            break
        except Exception as e:  # noqa: BLE001
            if '404' in str(e):
                break
    np.save(p, arr)
    return arr


def minutes(sym, t0, t1):
    days = sorted({datetime.fromtimestamp(x / 1000, timezone.utc).strftime('%Y-%m-%d') for x in (t0, t1 - 1)})
    a = np.concatenate([day_file(sym, d) for d in days]) if days else np.zeros((0, 7))
    return a[(a[:, 0] >= t0) & (a[:, 0] < t1)] if len(a) else a


def feats(x):
    s, lvl, atr, ti = x['s'], x['lvl'], x['atr'], x['ti']
    m = minutes(x['sym'], ti - 3 * H, ti + H)
    if len(m) < 200:
        return None
    hr = m[m[:, 0] >= ti]; pre = m[m[:, 0] < ti]
    if len(hr) < 50:
        return None
    qv, tb, c, o = hr[:, 5], hr[:, 6], hr[:, 4], hr[:, 1]
    dl = 2 * tb - qv; V_ = qv.sum()
    if V_ <= 0:
        return None
    beyond = s * (c - lvl) > 0
    K1 = qv[beyond].sum() / V_
    j = int(np.argmax(beyond)) if beyond.any() else len(c)
    K2 = s * dl[j:].sum() / V_
    tot = s * dl.sum()
    K3 = (s * dl[-20:].sum()) / abs(tot) if abs(tot) > 0 else np.nan
    near = np.abs(pre[:, 4] - lvl) <= 0.3 * atr
    K4 = (-s * (2 * pre[near, 6] - pre[near, 5]).sum()) / pre[near, 5].sum() if near.sum() >= 5 and pre[near, 5].sum() > 0 else 0.0
    mv = s * (c - o)
    hm = s * (c[-1] - o[0])
    K5 = mv.max() / hm if hm > 0 else np.nan
    return dict(K1=K1, K2=K2, K3=K3, K4=K4, K5=K5)


def main():
    dirs = sys.argv[1:3]; V.DIRS = dirs; ls.DATA = dirs[0]; V.REG = ls.btc_regime(ls.load('BTCUSDT'))
    tr1, rets = V.collect(dirs, 1, 1.0); tr2, rets2 = V.collect(dirs, 2, 1.0)
    with ThreadPoolExecutor(16) as ex:
        F = list(ex.map(feats, tr1))
    key = {(x['sym'], x['ti']): f for x, f in zip(tr1, F)}
    for tr in (tr1, tr2):
        for x in tr:
            x.update(key.get((x['sym'], x['ti'])) or {})
    ok = sum(f is not None for f in F)
    L = ['# Кластеры-лайт: внутри часа пробоя v1.2', '', f'Сделок с минутками: {ok} из {len(tr1)}.', '',
         '## Ср. R по третям признака (низ / середина / верх; пороги по A)', '']
    names = {'K1': 'Принятие за уровнем', 'K2': 'Дельта после пробоя', 'K3': 'Доля дельты в последние 20 мин',
             'K4': 'Поглощение у уровня за 3 ч до', 'K5': 'Рывок одной минутой'}
    plan = {}
    for k, nm in names.items():
        A = [x for x in tr1 if x['grp'] == 'A' and x['t'] < V.HOLD and np.isfinite(x.get(k, np.nan))]
        if len(A) < 100:
            continue
        q1, q2 = np.quantile([x[k] for x in A], [1 / 3, 2 / 3])
        cells = []
        for g, sel in (('A', lambda x: x['grp'] == 'A' and x['t'] < V.HOLD), ('B', lambda x: x['grp'] == 'B' and x['t'] < V.HOLD),
                       ('C', lambda x: x['t'] >= V.HOLD)):
            xs = [x for x in tr1 if sel(x) and np.isfinite(x.get(k, np.nan))]
            b = [np.mean([x['R'] for x in xs if lo < x[k] <= hi] or [np.nan]) for lo, hi in ((-1e9, q1), (q1, q2), (q2, 1e9))]
            cells.append(f'{g}: ' + ' / '.join(f'{v:+.2f}' for v in b))
        rA = [np.mean([x['R'] for x in A if lo < x[k] <= hi]) for lo, hi in ((-1e9, q1), (q2, 1e9))]
        plan[k] = ('low', q1) if rA[0] < rA[1] else ('high', q2)     # худшая треть по A
        L.append(f'- **{nm}** ({k}; пороги {q1:.3f} / {q2:.3f}): ' + '; '.join(cells) + f' → худшая по A: {plan[k][0]}')
    print('\n'.join(L), flush=True)
    L += ['', '## Пропуск худшей трети (выбрана по A), портфель риск 0.3%, до 8 позиций', '']
    res = {}
    for cm, tr, R in ((1, tr1, rets), (2, tr2, rets2)):
        L += [f'### Издержки ×{cm}', '', '| вариант | A | B | C |', '|---|---|---|---|']
        V_ = [('База v1.2', None)] + [(f'{k} пропуск {"низа" if w == "low" else "верха"}', (k, w, q)) for k, (w, q) in plan.items()]
        for nm, p in V_:
            if p is None:
                mult = lambda x, op, rs, R_: 1.0
            else:
                k, w, q = p
                mult = (lambda x, op, rs, R_, k=k, w=w, q=q: 0.0 if np.isfinite(x.get(k, np.nan)) and
                        ((w == 'low' and x[k] <= q) or (w == 'high' and x[k] > q)) else 1.0)
            cells = []
            for g, sel in (('A', lambda x: x['grp'] == 'A' and x['t'] < V.HOLD), ('B', lambda x: x['grp'] == 'B' and x['t'] < V.HOLD),
                           ('C', lambda x: x['t'] >= V.HOLD)):
                eq, dd, n, _, _ = V.equity([x for x in tr if sel(x)], mult, R)
                yrs = 4.33 if g != 'C' else 5 / 12
                mar = (eq ** (1 / yrs) - 1) / dd if dd > 0 else 0
                res[(cm, nm, g)] = mar
                cells.append(f'×{eq:.2f} / {dd*100:.0f}% / MAR {mar:.2f} ({n})')
            L.append(f'| {nm} | ' + ' | '.join(cells) + ' |'); print(L[-1], flush=True)
        L.append('')
    L += ['## Вердикт', '']
    for nm in [n for n in {k[1] for k in res} if n != 'База v1.2']:
        ok = all(res[(cm, nm, g)] >= 1.10 * res[(cm, 'База v1.2', g)] for cm in (1, 2) for g in 'AB')
        okc = all(res[(cm, nm, 'C')] >= res[(cm, 'База v1.2', 'C')] for cm in (1, 2))
        L.append(f'- {nm}: {"ПРИНЯТЬ" if ok and okc else ("A/B да, C хуже" if ok else "нет")}')
    print('\n=====\n' + '\n'.join(L))


if __name__ == '__main__':
    main()
