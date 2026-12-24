#!/usr/bin/env python3
# UNLOCK PAPER BOT — слот 12 терминала «РАЗЛОКИ» (исследование p2/unlocks на ветке mme/label-study).
# Раз в сутки (00:10 UTC) читает открытые графики разблокировок DeFiLlama. Если у монеты с фьючерсом Binance USDT-M
# (торгуется ≥ 30 дней) через 7 дней «одномоментный» разлок (cliff) ≥ 5% уже обращающихся монет — бумажный ШОРТ сразу,
# выход на открытии дня после разлока (D+1). Стоп +25%. Риск 2% счёта (номинал = 8% счёта), до 10 позиций.
# История 06.2024–12.2026: 283 сделки, +3.8% / +3.7% на сделку (обучение / проверка), PF 1.70, случайный шорт PF ≈ 1.1.
# Издержки 0.1% на сторону. Режим БУМАЖНЫЙ: ордеров на бирже нет.
import json
import os
import time
from collections import defaultdict

try:
    import requests
except ImportError:
    requests = None

from slotlib import Slot

BASE = 'https://fapi.binance.com'
LLAMA = 'https://defillama-datasets.llama.fi'
DIR = os.path.dirname(os.path.abspath(__file__))
ENGINE = 'unlock-1'
EQ0, RISK, MAXPOS, STOP = 1000.0, 0.02, 10, 0.25
SHARE_MIN, LEAD_DAYS, COST = 0.05, 7, 0.001
DAY = 86400
H = 3600 * 1000
INSIDERS = ('insiders', 'privateSale')
SLOT = Slot('slot12', 'РАЗЛОКИ', DIR, eq0=EQ0, risk=RISK, engine=ENGINE)


# ---------------------------------------------------------------- чистая логика (тестируется)
def circulating_before(detail, day):
    """Сумма графика разблокировок (все категории) на день раньше `day` (секунды, начало суток UTC)."""
    tot = 0.0
    for sec in detail.get('documentedData', {}).get('data', []):
        best = None
        for p in sec.get('data', []):
            t = int(p['timestamp']) // DAY * DAY
            if t <= day - DAY and (best is None or t > best[0]):
                best = (t, float(p.get('unlocked') or 0))
        if best:
            tot += best[1]
    return tot


def cliff_days(detail):
    """{день разлока: (токенов, есть ли инсайдеры)} по событиям unlockType == cliff."""
    out = defaultdict(lambda: [0.0, False])
    for e in (detail.get('metadata') or {}).get('events') or []:
        if e.get('unlockType') != 'cliff':
            continue
        d = int(float(e['timestamp'])) // DAY * DAY
        out[d][0] += sum(float(x or 0) for x in e.get('noOfTokens') or [])
        out[d][1] |= e.get('category') in INSIDERS
    return dict(out)


def upcoming(detail, today, lead=LEAD_DAYS, share_min=SHARE_MIN):
    """Разлоки ровно через `lead` дней с долей ≥ share_min обращения: [(день, доля, токенов, инсайдеры)]."""
    res = []
    for d, (tok, ins) in sorted(cliff_days(detail).items()):
        if d != today + lead * DAY:
            continue
        circ = circulating_before(detail, d)
        if circ > 0 and tok / circ >= share_min:
            res.append((d, tok / circ, tok, ins))
    return res


def step_short(pos, bar):
    """Закрытый часовой бар (t, o, h, l, c) для шорта. -> (закрыть?, цена, причина)."""
    t, o, h, l, c = bar
    if h >= pos['stop']:
        return True, max(o, pos['stop']), 'stop'
    return False, None, None


def size(eq):
    return eq * RISK / STOP


def pnl_of(pos, px):
    return pos['notional'] * ((pos['entry'] - px) / pos['entry'] - 2 * COST)


# ---------------------------------------------------------------- сеть
def _get(url, params=None, timeout=60):
    for attempt in range(3):
        try:
            r = requests.get(url, params=params or {}, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            raise RuntimeError(f'HTTP {r.status_code}')
        except Exception as e:
            if attempt == 2:
                SLOT.log(f'WARN {url.split("/")[-1][:40]}: {e}')
            time.sleep(3)
    return None


def perps():
    js = _get(BASE + '/fapi/v1/exchangeInfo') or {}
    return {s['symbol']: int(s.get('onboardDate') or 0) for s in js.get('symbols', [])
            if s.get('contractType') == 'PERPETUAL' and s.get('quoteAsset') == 'USDT' and s.get('status') == 'TRADING'}


def price(sym):
    js = _get(BASE + '/fapi/v1/ticker/price', {'symbol': sym}, timeout=15)
    return float(js['price']) if js else None


def klines1h(sym, limit=48):
    js = _get(BASE + '/fapi/v1/klines', {'symbol': sym, 'interval': '1h', 'limit': limit}, timeout=20)
    now = int(time.time() * 1000)
    return [(int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4])) for x in js or [] if int(x[0]) + H <= now]


# ---------------------------------------------------------------- шаги
def scan(st, today):
    names = _get(LLAMA + '/emissionsProtocolsList') or []
    cg = _get('https://api.coingecko.com/api/v3/coins/list') or []
    sym_of = {c['id']: c['symbol'].upper() for c in cg}
    pp = perps(); now_ms = int(time.time() * 1000); found = 0
    for name in names:
        d = _get(f'{LLAMA}/emissions/{name}', timeout=120)
        if not d:
            continue
        s = sym_of.get(d.get('gecko_id') or '')
        sym = next((c for c in (f'{s}USDT', f'1000{s}USDT') if s and c in pp), None)
        if not sym or now_ms - pp[sym] < 30 * DAY * 1000:
            continue
        for day, share, tok, ins in upcoming(d, today):
            found += 1
            last = st.setdefault('last_event', {}).get(sym, 0)
            if day - last < 3 * DAY:
                continue
            st['last_event'][sym] = day
            if len(st['positions']) >= MAXPOS or any(p['sym'] == sym for p in st['positions']):
                SLOT.log(f'SKIP {sym}: разлок {share * 100:.1f}% через 7 дн., но {"уже в позиции" if len(st["positions"]) < MAXPOS else "занято 10 позиций"}'); continue
            px = price(sym)
            if not px:
                continue
            notional = size(st['eq'])
            pos = {'sym': sym, 'side': 'short', 's': -1, 'entry': px, 'entry_t': now_ms, 'stop': px * (1 + STOP),
                   'exit_day': day + DAY, 'notional': notional, 'r_usd': st['eq'] * RISK, 'rem': 1.0, 'tp': None,
                   'ctx': {'reason': f"разлок {share * 100:.1f}% обращения {time.strftime('%d.%m', time.gmtime(day))}"
                                     f"{' (инсайдеры)' if ins else ''}, проект {d.get('name', name)}"}}
            st['positions'].append(pos)
            SLOT.log(f"FILL {sym} шорт @ {px:.6g} | {notional:.2f}$ | разлок {share * 100:.1f}% обращения "
                     f"{time.strftime('%d.%m', time.gmtime(day))}{' (инсайдеры)' if ins else ''} | стоп {pos['stop']:.6g} | "
                     f"выход {time.strftime('%d.%m', time.gmtime(day + DAY))} 00:00 UTC")
        time.sleep(0.2)
    st['last_scan_day'] = today
    SLOT.log(f'СКАН: проектов {len(names)}, разлоков ≥5% через 7 дн. на монетах с фьючерсом: {found}')


def step_positions(st, now_s):
    for pos in list(st['positions']):
        if now_s >= pos['exit_day']:
            px = price(pos['sym'])
            if px:
                SLOT.book_trade(st, pos, px, int(now_s * 1000), 'time', pnl_of(pos, px))
            continue
        for bar in [k for k in klines1h(pos['sym']) if k[0] >= pos['entry_t'] - H + 1 and k[0] > pos.get('done_t', 0)]:
            pos['done_t'] = bar[0]
            done, px, why = step_short(pos, bar)
            if done:
                SLOT.book_trade(st, pos, px, bar[0] + H, why, pnl_of(pos, px)); break


def main():
    SLOT.log(f'=== UNLOCK PAPER BOT стартовал | шорт за 7 дн. до разлока ≥5% обращения (DeFiLlama) | счёт {EQ0:.0f}$, '
             f'риск {RISK * 100:.0f}% | бумажный режим ===')
    while True:
        try:
            st = SLOT.load_state()
            now = time.time(); today = int(now) // DAY * DAY
            SLOT.apply_controls(st, lambda st_, pos, note=None: SLOT.book_trade(
                st_, pos, price(pos['sym']) or pos['entry'], int(now * 1000), 'manual', pnl_of(pos, price(pos['sym']) or pos['entry'])))
            hour = int(now * 1000) // H * H
            if st.get('last_hour') != hour:
                st['last_hour'] = hour
                step_positions(st, now)
            if not st.get('paused') and st.get('last_scan_day') != today and now - today >= 600:
                SLOT.save_state(st); scan(st, today)
            SLOT.save_state(st)
            SLOT.write_status(st, f" | следующий скан {time.strftime('%d.%m', time.gmtime(today + DAY))} 00:10 UTC")
        except Exception as e:
            SLOT.log(f'ERROR: {e}')
        time.sleep(60)


if __name__ == '__main__':
    main()
