#!/usr/bin/env python3
# FILL PAPER BOT — слот 11 терминала «НАПОЛНЕНИЕ» (исследование p2/pumps на ветке mme/label-study, правило П1).
# Раз в 6 ч по всем USDT-M фьючерсам считается «наполнение»: открытый интерес за 3–7 дней растёт, а цена за ним не идёт,
# агрессор больше продаёт, топы меньше в лонгах — копится топливо для выноса шортов (модель fill_model.json, обучена на
# 12.2024–11.2025, на 12.2025–12.2026: памп ≥ +50% за 48 ч после 9.3% сигналов против 0.74% обычно).
# Монета в списке 48 ч. Если часовая свеча закрылась выше максимума 72 ч до сигнала — лонг на открытии следующего часа;
# если сначала закрылась ниже минимума — монета снимается (шорты на истории в минусе). Стоп — середина 72-ч диапазона,
# выход: закрытие часа ниже лучшего закрытия на 15% (после +30% — на 7%), или через 72 ч. Риск 2% счёта, номинал ≤ 20× счёта, до 5 позиций.
# Издержки 0.15% на сторону (мелкие монеты). Режим БУМАЖНЫЙ: ордеров на бирже нет.
import json
import math
import os
import time

try:
    import requests
except ImportError:
    requests = None

from slotlib import Slot

BASE = 'https://fapi.binance.com'
DIR = os.path.dirname(os.path.abspath(__file__))
ENGINE = 'fill-1'
EQ0, RISK, MAXPOS, MAXLEV = 500.0, 0.02, 5, 20.0
COST = 0.0015
H = 3600 * 1000
WATCH_H, HOLD_H, TRAIL = 48, 72, 0.15
TIGHT_AT, TIGHT_TRAIL = 0.30, 0.07     # после +30% лучшего закрытия трейлинг сужается до 7% (p2/pumps/fix.py, вариант Ф3)
SLOT = Slot('slot11', 'НАПОЛНЕНИЕ', DIR, eq0=EQ0, risk=RISK, engine=ENGINE)
MODEL = json.load(open(os.path.join(DIR, 'fill_model.json')))


# ---------------------------------------------------------------- чистая логика (тестируется)
def _mean(x):
    x = [v for v in x if v is not None and v == v]
    return sum(x) / len(x) if x else float('nan')


def features(c, h, l, qv, oi, taker, toppos, fund_h):
    """Признаки на последнем закрытом часе (индекс -1). Все ряды — почасовые, выровнены по времени открытия часа,
    последний элемент = последний закрытый час. oi/taker/toppos/fund_h могут содержать None (нет данных).
    Определения как в p2/pumps/pre3.py (panel)."""
    i = len(c) - 1
    if i < 720:
        return None
    f = {'p7': c[i] / c[i - 168] - 1,
         'vol3': _mean(qv[i - 71:i + 1]) / max(_mean(qv[i - 719:i - 71]), 1e-9),
         'rng3': (max(h[i - 71:i + 1]) - min(l[i - 71:i + 1])) / max(max(h[i - 719:i + 1]) - min(l[i - 719:i + 1]), 1e-12)}
    o0, o3, o7 = oi[i], oi[i - 72], oi[i - 168]
    f['oi3'] = o0 / o3 - 1 if o0 and o3 else float('nan')
    f['oi7'] = o0 / o7 - 1 if o0 and o7 else float('nan')
    tk = [v for v in taker[i - 71:i + 1] if v is not None]
    f['taker3'] = _mean(tk) if len(tk) >= 60 else float('nan')
    tp3 = [v for v in toppos[i - 71:i + 1] if v is not None]; tp30 = [v for v in toppos[i - 719:i + 1] if v is not None]
    f['top3'] = _mean(tp3) / _mean(tp30) - 1 if len(tp3) >= 60 and len(tp30) >= 450 else float('nan')
    fh = [v for v in fund_h[i - 71:i + 1] if v is not None]
    f['fund3'] = _mean(fh) * 1e4 if fh else float('nan')
    f['oi_flat'] = f['oi3'] - abs(c[i] / c[i - 72] - 1)
    return f


def score(f, model=MODEL):
    if f is None:
        return None
    s = model['w'][0]
    for k, mu, sd, w in zip(model['keys'], model['mu'], model['sd'], model['w'][1:]):
        x = f.get(k)
        if x is None or x != x:
            return None
        s += w * max(-5.0, min(5.0, (x - mu) / sd))
    return s


def step_position(pos, bar):
    """Один закрытый часовой бар (t, o, h, l, c) для открытой лонг-позиции. -> (закрыть?, цена, причина)."""
    t, o, h, l, c = bar
    if l <= pos['stop']:
        return True, min(o, pos['stop']), 'stop'
    pos['best'] = max(pos['best'], c)
    tr = TIGHT_TRAIL if pos['best'] >= pos['entry'] * (1 + TIGHT_AT) else TRAIL
    if c < pos['best'] * (1 - tr):
        return True, c, 'trail'
    if t + H >= pos['entry_t'] + HOLD_H * H:
        return True, c, 'time'
    return False, None, None


def size(eq, entry, stop):
    dist = (entry - stop) / entry
    if dist <= 0:
        return 0.0
    return min(eq * RISK / dist, eq * MAXLEV)


def pnl_of(pos, px):
    return pos['notional'] * ((px - pos['entry']) / pos['entry'] - 2 * COST)


# ---------------------------------------------------------------- биржа
def _get(path, params, timeout=20):
    for attempt in range(3):
        try:
            r = requests.get(BASE + path, params=params, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (418, 429):
                time.sleep(30)
            raise RuntimeError(f'HTTP {r.status_code}')
        except Exception as e:
            if attempt == 2:
                SLOT.log(f'WARN {path.split("/")[-1]} {params.get("symbol", "")}: {e}')
            time.sleep(2)
    return None


def universe():
    js = _get('/fapi/v1/exchangeInfo', {})
    return sorted(s['symbol'] for s in (js or {}).get('symbols', []) if s.get('contractType') == 'PERPETUAL'
                  and s.get('quoteAsset') == 'USDT' and s.get('status') == 'TRADING' and s['symbol'] not in ('BTCUSDT', 'ETHUSDT'))


def klines1h(sym, limit):
    js = _get('/fapi/v1/klines', {'symbol': sym, 'interval': '1h', 'limit': limit})
    now = int(time.time() * 1000)
    return [(int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[7])) for x in js or [] if int(x[0]) + H <= now]


def hourly(rows, key, ts, val):
    m = {}
    for r in rows or []:
        try:
            m[int(r[ts]) // H * H] = float(r[val])
        except Exception:
            pass
    return [m.get(t) for t in key]


def coin_score(sym):
    K = klines1h(sym, 800)
    if len(K) < 721:
        return None, None
    t = [k[0] for k in K]
    oi = hourly(_get('/futures/data/openInterestHist', {'symbol': sym, 'period': '1h', 'limit': 500}), t, 'timestamp', 'sumOpenInterestValue')
    time.sleep(0.25)
    tk = hourly(_get('/futures/data/takerlongshortRatio', {'symbol': sym, 'period': '1h', 'limit': 100}), t, 'timestamp', 'buySellRatio')
    time.sleep(0.25)
    tp = hourly(_get('/futures/data/topLongShortPositionRatio', {'symbol': sym, 'period': '1h', 'limit': 500}), t, 'timestamp', 'longShortRatio')
    time.sleep(0.25)
    fr = _get('/fapi/v1/fundingRate', {'symbol': sym, 'limit': 30}) or []
    fr = sorted((int(x['fundingTime']), float(x['fundingRate'])) for x in fr)
    fund_h = []; j = -1
    for tt in t:                                         # фандинг, протянутый вперёд по часам (как ffill в исследовании)
        while j + 1 < len(fr) and fr[j + 1][0] <= tt:
            j += 1
        fund_h.append(fr[j][1] if j >= 0 else None)
    f = features([k[4] for k in K], [k[2] for k in K], [k[3] for k in K], [k[5] for k in K], oi, tk, tp, fund_h)
    return score(f), (K, f)


def price(sym):
    js = _get('/fapi/v1/ticker/price', {'symbol': sym})
    return float(js['price']) if js else None


# ---------------------------------------------------------------- шаги
def scan(st, now):
    syms = universe(); n = hits = 0
    last = st.setdefault('last_signal', {})
    for sym in syms:
        try:
            sc, data = coin_score(sym)
        except Exception as e:
            SLOT.log(f'WARN {sym}: {e}'); continue
        if sc is None:
            continue
        n += 1
        if sc < MODEL['thr'] or now - last.get(sym, 0) < 48 * H:
            continue
        K, f = data
        hi = max(k[2] for k in K[-72:]); lo = min(k[3] for k in K[-72:])
        last[sym] = now; hits += 1
        st['watch'].append({'sym': sym, 't': K[-1][0], 'until': K[-1][0] + (WATCH_H + 1) * H, 'hi': hi, 'lo': lo,
                            'score': round(sc, 2), 'f': {k: round(v, 4) for k, v in f.items()}})
        SLOT.log(f"НАПОЛНЕНИЕ {sym}: счёт {sc:.2f} (порог {MODEL['thr']:.2f}) | OI 3д {f['oi3'] * 100:+.0f}%, цена 7д "
                 f"{f['p7'] * 100:+.0f}%, тейкер {f['taker3']:.2f} | жду закрытия часа выше {hi:.6g} (48 ч)")
    st['last_scan'] = now
    SLOT.log(f'СКАН: оценено {n} монет из {len(syms)}, новых сигналов {hits}, в списке {len(st["watch"])}')


def step_watch(st, now):
    keep = []
    for w in st['watch']:
        if now >= w['until']:
            SLOT.log(f"СНЯТ {w['sym']}: за 48 ч пробоя вверх не было"); continue
        K = [k for k in klines1h(w['sym'], 60) if k[0] > w['t']]
        up = next((k for k in K if k[4] > w['hi']), None); dn = next((k for k in K if k[4] < w['lo']), None)
        if dn and (not up or dn[0] < up[0]):
            SLOT.log(f"СНЯТ {w['sym']}: первым пробит минимум — шорты не берём"); continue
        if not up:
            keep.append(w); continue
        if len(st['positions']) >= MAXPOS or any(p['sym'] == w['sym'] for p in st['positions']):
            SLOT.log(f"SKIP {w['sym']}: пробой вверх, но {'уже в позиции' if len(st['positions']) < MAXPOS else 'занято 5 позиций'}"); continue
        if now - (up[0] + H) > 90 * 60 * 1000:
            SLOT.log(f"SKIP {w['sym']}: пробой увидели поздно"); continue
        px = price(w['sym'])
        if not px:
            keep.append(w); continue
        stop = (w['hi'] + w['lo']) / 2
        notional = size(st['eq'], px, stop)
        if notional <= 0:
            SLOT.log(f"SKIP {w['sym']}: цена ниже стопа"); continue
        pos = {'sym': w['sym'], 'side': 'long', 's': 1, 'entry': px, 'entry_t': up[0] + H, 'stop': stop, 'best': px,
               'notional': notional, 'r_usd': st['eq'] * RISK, 'rem': 1.0, 'tp': None,
               'ctx': {'reason': f"наполнение (счёт {w['score']}), пробой максимума 72 ч {w['hi']:.6g}", 'f': w['f']}}
        st['positions'].append(pos)
        SLOT.log(f"FILL {w['sym']} лонг @ {px:.6g} | {notional:.2f}$ | стоп {stop:.6g} ({(px - stop) / px * 100:.1f}%) | "
                 f"трейл 15% (после +30% — 7%), выход через 72 ч")
    st['watch'] = keep


def step_positions(st):
    for pos in list(st['positions']):
        for bar in [k[:5] for k in klines1h(pos['sym'], 80) if k[0] >= pos['entry_t'] and k[0] > pos.get('done_t', 0)]:
            pos['done_t'] = bar[0]
            done, px, why = step_position(pos, bar)
            if done:
                SLOT.book_trade(st, pos, px, bar[0] + H, why, pnl_of(pos, px)); break


def main():
    SLOT.log(f'=== FILL PAPER BOT стартовал | «наполнение» по всем USDT-M раз в 6 ч, лонг на пробое 72-ч максимума | '
             f'счёт {EQ0:.0f}$, риск {RISK * 100:.0f}% | бумажный режим ===')
    while True:
        try:
            st = SLOT.load_state(); st.setdefault('watch', [])
            now = int(time.time() * 1000); hour = now // H * H
            SLOT.apply_controls(st, lambda st_, pos, note=None: SLOT.book_trade(
                st_, pos, price(pos['sym']) or pos['entry'], now, 'manual', pnl_of(pos, price(pos['sym']) or pos['entry'])))
            if st.get('last_hour') != hour and now - hour > 60 * 1000:
                st['last_hour'] = hour
                step_positions(st)
                if not st.get('paused'):
                    step_watch(st, now)
                    if (hour // H) % 6 == 0 or now - st.get('last_scan', 0) > 7 * H:
                        SLOT.save_state(st); scan(st, now)
            SLOT.save_state(st)
            SLOT.write_status(st, f" | в списке {len(st['watch'])}")
        except Exception as e:
            SLOT.log(f'ERROR: {e}')
        time.sleep(30)


if __name__ == '__main__':
    main()
