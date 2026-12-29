#!/usr/bin/env python3
# ANALYTICS — раздел «Аналитика» веб-терминала: сбор торговых идей из открытых источников, их автоматическая оценка
# и статистика «что работает» (самообучение). Торговли нет, только наблюдение и рекомендации.
# Источники: (1) новые позиции сильных трейдеров Hyperliquid (открытый API), (2) посты крипто-сообществ Reddit (RSS)
# с одной монетой и явным направлением, (3) заголовки новостей (news.json) с явным «рост/падение», (4) входы наших слотов.
# Оценка: доходность в сторону идеи через 4 / 24 / 72 ч от открытия следующего часа после идеи (свечи Binance USDT-M),
# и «сверх рынка» — минус доходность BTC за то же время. Издержки не вычитаются (сравнение источников между собой).
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

try:
    import requests
except ImportError:
    requests = None

DIR = os.path.dirname(os.path.abspath(__file__))
IDEAS_F = os.path.join(DIR, 'ideas.json')
ANA_F = os.path.join(DIR, 'analytics.json')
NEWS_F = os.path.join(DIR, 'news.json')
LOG_F = os.path.join(DIR, 'journal_ana.log')
FAPI = 'https://fapi.binance.com'
HL = 'https://api.hyperliquid.xyz/info'
HL_BOARD = 'https://stats-data.hyperliquid.xyz/Mainnet/leaderboard'
H = 3600
HORIZONS = (4, 24, 72)
MAX_IDEAS = 6000
UA = {'User-Agent': 'Mozilla/5.0 (brk20 terminal analytics)'}
REDDIT = ['CryptoMarkets', 'altcoin', 'BitcoinMarkets', 'SatoshiStreetBets', 'CryptoCurrencyTrading']
STATE_FILES = {'brk20': 'state.json', 'slot2': 'state_slot2.json', 'slot3': 'state_slot3.json', 'slot9': 'state_slot9.json',
               'slot10': 'state_slot10.json', 'slot4': 'state_slot4.json', 'slot5': 'state_slot5.json', 'slot6': 'state_slot6.json',
               'slot7': 'state_slot7.json', 'slot11': 'state_slot11.json', 'slot12': 'state_slot12.json'}
BULL = r'\b(long|longs|longing|bull|bullish|breakout|breaking out|moon|mooning|pump|pumping|surge|surges|soar|soars|rally|rallies|jumps?|gains?|rebounds?|buy|buying|undervalued|ath|higher)\b'
BEAR = r'\b(short|shorts|shorting|bear|bearish|breakdown|dump|dumping|crash|crashes|plunge|plunges|drops?|falls?|slumps?|tumbles?|sinks?|sell|selling|hack|hacked|exploit|delist|delisting|lower|overvalued)\b'
NAMES = {'BITCOIN': 'BTC', 'ETHEREUM': 'ETH', 'ETHER': 'ETH', 'SOLANA': 'SOL', 'RIPPLE': 'XRP', 'DOGECOIN': 'DOGE', 'CARDANO': 'ADA',
         'AVALANCHE': 'AVAX', 'CHAINLINK': 'LINK', 'POLKADOT': 'DOT', 'LITECOIN': 'LTC', 'TRON': 'TRX', 'ARBITRUM': 'ARB',
         'OPTIMISM': 'OP', 'APTOS': 'APT', 'TONCOIN': 'TON', 'COSMOS': 'ATOM', 'UNISWAP': 'UNI', 'HYPERLIQUID': 'HYPE', 'PEPE': 'PEPE'}
AMBIG = {'ONE', 'GAS', 'MAX', 'ANY', 'ALL', 'NOW', 'BIG', 'NEW', 'TOP', 'KEY', 'SUN', 'ACE', 'AI', 'ME', 'IO', 'OP', 'UP', 'GO',
         'HOT', 'LOW', 'OM', 'CAT', 'DOG', 'MEME', 'PEOPLE', 'HIGH', 'REAL', 'TRUMP', 'CHEEMS', 'BANANA', 'MOVE', 'ZRO', 'GOAT'}


def log(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC | {msg}"
    print(line, flush=True)
    with open(LOG_F, 'a') as f:
        f.write(line + '\n')


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def save(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


# ---------------------------------------------------------------- чистая логика (тестируется)
def parse_idea(title, tickers):
    """Монета и направление из заголовка: (тикер, +1/-1) или None. Только если монета ровно одна и направление однозначно."""
    t = title or ''
    found = set()
    for m in re.findall(r'\$([A-Za-z][A-Za-z0-9]{1,9})\b', t):
        if m.upper() in tickers:
            found.add(m.upper())
    for w in re.findall(r'\b[A-Z][A-Z0-9]{1,9}\b', t):
        if w in tickers and w not in AMBIG:
            found.add(w)
    for w in re.findall(r'[A-Za-z]{4,12}', t):
        if w.upper() in NAMES and NAMES[w.upper()] in tickers:
            found.add(NAMES[w.upper()])
    if len(found) != 1:
        return None
    low = t.lower()
    up, dn = len(re.findall(BULL, low)), len(re.findall(BEAR, low))
    if up and not dn:
        return found.pop(), 1
    if dn and not up:
        return found.pop(), -1
    return None


def hl_sym(coin, perps):
    """Монета Hyperliquid -> символ Binance USDT-M (kPEPE -> 1000PEPEUSDT) или None."""
    c = coin[1:] if coin.startswith('k') and coin[1:].isupper() else coin
    for s in (f'{c}USDT', f'1000{c}USDT'):
        if s in perps:
            return s
    return None


def pick_traders(rows, n=40, min_av=100_000):
    """Сильные и ровные: счёт ≥ min_av, прибыль за месяц и за всё время > 0, неделя не в глубоком минусе; топ-n по ROI месяца."""
    out = []
    for r in rows or []:
        try:
            av = float(r.get('accountValue') or 0)
            wp = {k: v for k, v in r.get('windowPerformances', [])}
            m, a, w = wp.get('month', {}), wp.get('allTime', {}), wp.get('week', {})
            if av >= min_av and float(m.get('pnl', 0)) > 0 and float(a.get('pnl', 0)) > 0 and float(w.get('roi', 0)) > -0.05:
                out.append((float(m.get('roi', 0)), r['ethAddress']))
        except Exception:
            continue
    return [a for _, a in sorted(out, reverse=True)[:n]]


def evaluate(kl, btc, t0, side):
    """kl/btc: {час_начала(сек): (open, close)}. Вход — открытие первого часа после t0. -> {h: (ret, excess)} для готовых горизонтов."""
    h0 = (int(t0) // H + 1) * H
    if h0 not in kl or h0 not in btc:
        return {}
    e, b0 = kl[h0][0], btc[h0][0]
    out = {}
    for hz in HORIZONS:
        k = h0 + (hz - 1) * H
        if k in kl and k in btc and e > 0 and b0 > 0:
            r = side * (kl[k][1] / e - 1)
            out[hz] = (round(r, 5), round(r - side * (btc[k][1] / b0 - 1), 5))
    return out


def stats_of(vals):
    n = len(vals)
    if not n:
        return {'n': 0}
    m = sum(vals) / n
    sd = (sum((v - m) ** 2 for v in vals) / (n - 1)) ** .5 if n > 1 else 0
    w = sum(1 for v in vals if v > 0)
    return {'n': n, 'avg': round(m * 100, 2), 'wr': round(w / n * 100, 1), 't': round(m / (sd / n ** .5), 2) if sd > 0 else 0.0}


def verdict(st_all, st_a, st_b):
    """Рекомендация по источнику/условию: нужна статистика ≥ 30 и согласие двух половин истории."""
    if st_all.get('n', 0) < 30:
        return 'мало данных', 'wait'
    if st_all['avg'] > 0 and st_all['t'] >= 2 and st_a.get('avg', 0) > 0 and st_b.get('avg', 0) > 0:
        return 'работает — кандидат в бумажный слот', 'ok'
    if st_all['avg'] < 0 and st_all['t'] <= -2 and st_a.get('avg', 0) < 0 and st_b.get('avg', 0) < 0:
        return 'систематически против — кандидат на «наоборот»', 'bad'
    return 'похоже на шум', 'warn'


def analyse(ideas, hz=24):
    """Статистика по источникам и условиям рынка на горизонте hz (сверх BTC)."""
    done = [i for i in ideas if str(hz) in (i.get('res') or {})]
    done.sort(key=lambda i: i['t'])
    half = done[len(done) // 2]['t'] if done else 0

    def block(key_fn):
        groups = {}
        for i in done:
            k = key_fn(i)
            if k is not None:
                groups.setdefault(k, []).append(i)
        rows = []
        for k, g in groups.items():
            ex = [i['res'][str(hz)][1] for i in g]
            st = stats_of(ex)
            st_a = stats_of([i['res'][str(hz)][1] for i in g if i['t'] < half])
            st_b = stats_of([i['res'][str(hz)][1] for i in g if i['t'] >= half])
            raw = stats_of([i['res'][str(hz)][0] for i in g])
            v, lvl = verdict(st, st_a, st_b)
            rows.append({'key': k, 'n': st['n'], 'avg_ex': st.get('avg'), 't': st.get('t'), 'wr': raw.get('wr'),
                         'avg': raw.get('avg'), 'half_a': st_a.get('avg'), 'half_b': st_b.get('avg'), 'verdict': v, 'level': lvl})
        return sorted(rows, key=lambda r: -r['n'])
    return {
        'sources': block(lambda i: i['src']),
        'direction': block(lambda i: f"{i['src']} · {'лонг' if i['side'] > 0 else 'шорт'}"),
        'regime': block(lambda i: None if i.get('btc_trend') is None else
                        f"{'лонг' if i['side'] > 0 else 'шорт'} при BTC {'выше' if i['btc_trend'] > 0 else 'ниже'} EMA50"),
        'hour': block(lambda i: f"{(datetime.fromtimestamp(i['t'], timezone.utc).hour // 6) * 6:02d}–"
                                f"{(datetime.fromtimestamp(i['t'], timezone.utc).hour // 6) * 6 + 6:02d} UTC"),
    }


# ---------------------------------------------------------------- сеть
def _get(url, params=None, timeout=30, raw=False):
    try:
        r = requests.get(url, params=params or {}, timeout=timeout, headers=UA)
        if r.status_code == 200:
            return r.content if raw else r.json()
        log(f'WARN {url[:60]}: HTTP {r.status_code}')
    except Exception as e:
        log(f'WARN {url[:60]}: {e}')
    return None


def _post(body, timeout=20):
    try:
        r = requests.post(HL, json=body, timeout=timeout, headers=UA)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


def perps():
    js = _get(FAPI + '/fapi/v1/exchangeInfo') or {}
    return {s['symbol'] for s in js.get('symbols', []) if s.get('contractType') == 'PERPETUAL'
            and s.get('quoteAsset') == 'USDT' and s.get('status') == 'TRADING' and s.get('underlyingType', 'COIN') == 'COIN'}


_KL = {}


def klines(sym, start):
    """{час: (open, close)} с кэшем на 20 мин."""
    k = (sym, start // (24 * H))
    hit = _KL.get(k)
    if hit and time.time() - hit[0] < 1200:
        return hit[1]
    js = _get(FAPI + '/fapi/v1/klines', {'symbol': sym, 'interval': '1h', 'startTime': start * 1000, 'limit': 1000}) or []
    now = time.time()
    d = {int(x[0]) // 1000: (float(x[1]), float(x[4])) for x in js if int(x[0]) // 1000 + H <= now}
    _KL[k] = (time.time(), d)
    time.sleep(0.15)
    return d


def btc_trend():
    js = _get(FAPI + '/fapi/v1/klines', {'symbol': 'BTCUSDT', 'interval': '1d', 'limit': 80}) or []
    c = [float(x[4]) for x in js[:-1]]
    if len(c) < 55:
        return None
    a, e = 2 / 51, c[0]
    for v in c[1:]:
        e = a * v + (1 - a) * e
    return 1 if c[-1] > e else -1


# ---------------------------------------------------------------- сбор идей
def add(st, src, sym, side, t, ref, title=None, link=None, extra=None):
    key = f'{src}|{ref}'
    if key in st['seen']:
        return False
    st['seen'][key] = t
    it = {'id': key, 'src': src, 'sym': sym, 'side': side, 't': int(t), 'btc_trend': st.get('btc_trend'), 'res': {}}
    if title:
        it['title'] = title[:140]
    if link:
        it['link'] = link
    if extra:
        it.update(extra)
    st['ideas'].append(it)
    return True


def collect_hl(st, pp):
    if time.time() - st.get('board_t', 0) > 24 * H or not st.get('traders'):
        js = _get(HL_BOARD, timeout=90)
        if js:
            st['traders'] = pick_traders(js.get('leaderboardRows', []))
            st['board_t'] = time.time()
            log(f"Hyperliquid: выбрано трейдеров {len(st['traders'])}")
    n = 0; pos = st.setdefault('hl_pos', {})
    for addr in st.get('traders', []):
        js = _post({'type': 'clearinghouseState', 'user': addr})
        if not js:
            continue
        cur = {}
        for ap in js.get('assetPositions', []):
            p = ap.get('position', {})
            try:
                sz = float(p.get('szi') or 0)
            except Exception:
                continue
            if sz:
                cur[p.get('coin')] = 1 if sz > 0 else -1
        old = pos.get(addr)
        if old is not None:
            for coin, side in cur.items():
                if old.get(coin) != side:
                    sym = hl_sym(coin, pp)
                    if sym and add(st, 'Hyperliquid', sym, side, time.time(), f'{addr[:10]}:{coin}:{int(time.time())}',
                                   extra={'who': addr[:6] + '…' + addr[-4:]}):
                        n += 1
        pos[addr] = cur
        time.sleep(0.3)
    return n


def collect_rss(st, tickers):
    n = 0
    for sub in REDDIT:
        b = _get(f'https://www.reddit.com/r/{sub}/new/.rss', raw=True, timeout=20)
        if not b:
            continue
        try:
            root = ET.fromstring(b)
        except Exception:
            continue
        ns = {'a': 'http://www.w3.org/2005/Atom'}
        for e in root.findall('a:entry', ns):
            title = (e.findtext('a:title', '', ns) or '').strip()
            link_el = e.find('a:link', ns)
            link = link_el.get('href') if link_el is not None else ''
            upd = e.findtext('a:updated', '', ns) or e.findtext('a:published', '', ns)
            try:
                t = int(datetime.fromisoformat(upd.replace('Z', '+00:00')).timestamp())
            except Exception:
                t = int(time.time())
            if time.time() - t > 6 * H:
                continue
            p = parse_idea(title, tickers)
            if p and add(st, f'Reddit r/{sub}', tickers[p[0]], p[1], t, link or title, title, link):
                n += 1
        time.sleep(2)
    return n


def collect_news(st, tickers):
    n = 0
    for it in (load(NEWS_F, {}).get('items') or [])[:80]:
        if time.time() - it.get('t', 0) > 6 * H:
            continue
        p = parse_idea(it.get('title', ''), tickers)
        if p and add(st, 'Новости', tickers[p[0]], p[1], it['t'], it.get('link') or it['title'], it.get('title'), it.get('link')):
            n += 1
    return n


def collect_slots(st):
    n = 0
    for k, f in STATE_FILES.items():
        s = load(os.path.join(DIR, f), {})
        for p in (s.get('positions') or []) + (s.get('trades') or [])[-30:]:
            t = p.get('entry_t')
            if not t or not p.get('sym'):
                continue
            side = -1 if p.get('side') in ('short', 'sell') else 1
            if add(st, f'Слот {k}', p['sym'], side, t / 1000, f"{p['sym']}:{int(t)}"):
                n += 1
    return n


def evaluate_all(st):
    now = time.time(); n = 0
    for i in st['ideas']:
        if len(i['res']) == len(HORIZONS) or now - i['t'] < 5 * H or now - i['t'] > 10 * 24 * H:
            continue
        start = (int(i['t']) // H) * H
        kl, btc = klines(i['sym'], start), klines('BTCUSDT', start)
        r = evaluate(kl, btc, i['t'], i['side'])
        for hz, v in r.items():
            if str(hz) not in i['res']:
                i['res'][str(hz)] = v; n += 1
    return n


def main():
    log('=== ANALYTICS стартовал ===')
    st = load(IDEAS_F, {}) or {}
    st.setdefault('ideas', []); st.setdefault('seen', {})
    last_collect = last_eval = 0
    while True:
        now = time.time()
        try:
            if now - last_collect > 30 * 60:
                st['btc_trend'] = btc_trend()
                pp = perps()
                tickers = {(s[:-4][4:] if s.startswith('1000') else s[:-4]): s for s in pp}
                a = collect_hl(st, pp) if pp else 0
                b = collect_rss(st, tickers) if pp else 0
                c = collect_news(st, tickers) if pp else 0
                d = collect_slots(st)
                log(f'идеи: Hyperliquid +{a}, Reddit +{b}, новости +{c}, слоты +{d}, всего {len(st["ideas"])}')
                last_collect = now
            if now - last_eval > 60 * 60:
                e = evaluate_all(st)
                st['ideas'] = st['ideas'][-MAX_IDEAS:]
                keep = {i['id'] for i in st['ideas']}
                st['seen'] = {k: v for k, v in st['seen'].items() if k in keep or now - v < 3 * 24 * H}
                save(ANA_F, {'ts': int(now), 'h24': analyse(st['ideas'], 24), 'h4': analyse(st['ideas'], 4),
                             'h72': analyse(st['ideas'], 72), 'total': len(st['ideas']),
                             'done24': sum(1 for i in st['ideas'] if '24' in i['res']),
                             'recent': [{k: v for k, v in i.items() if k != 'id'} for i in st['ideas'][-60:]][::-1]})
                log(f'оценено новых результатов: {e}')
                last_eval = now
            save(IDEAS_F, st)
        except Exception as e:
            log(f'ERROR: {e}')
        time.sleep(60)


if __name__ == '__main__':
    main()
