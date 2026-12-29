#!/usr/bin/env python3
# CALENDAR + NEWS — данные для разделов «Календарь» и «Новости» веб-терминала (торговли нет).
# Календарь (calendar.json, раз в 2 ч): разлоки токенов на 30 дней вперёд (DeFiLlama, доля ≥ 1% обращения),
# листинги и делистинги фьючерсов Binance (exchangeInfo: PENDING_TRADING / deliveryDate), объявления Binance,
# макро-события США средней и высокой важности (открытый календарь ForexFactory).
# Новости (news.json, раз в 15 мин): только заголовки и ссылки из RSS крупных крипто-СМИ.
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

from brk20unlock import circulating_before, cliff_days, INSIDERS  # noqa: F401  (та же логика, что у слота 12)

DIR = os.path.dirname(os.path.abspath(__file__))
CAL_F = os.path.join(DIR, 'calendar.json')
NEWS_F = os.path.join(DIR, 'news.json')
LOG_F = os.path.join(DIR, 'journal_cal.log')
FAPI = 'https://fapi.binance.com'
LLAMA = 'https://defillama-datasets.llama.fi'
DAY = 86400
UA = {'User-Agent': 'Mozilla/5.0 (brk20 terminal)'}
FEEDS = [('CoinDesk', 'https://www.coindesk.com/arc/outboundfeeds/rss/'),
         ('Cointelegraph', 'https://cointelegraph.com/rss'),
         ('Decrypt', 'https://decrypt.co/feed'),
         ('The Block', 'https://www.theblock.co/rss.xml'),
         ('Bitcoin Magazine', 'https://bitcoinmagazine.com/.rss/full/')]
UNLOCK_MIN, UNLOCK_DAYS = 0.01, 30
FAR_FUTURE_MS = 4000000000000          # deliveryDate бессрочных контрактов ~2100 год


def log(msg):
    line = f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC | {msg}"
    print(line, flush=True)
    with open(LOG_F, 'a') as f:
        f.write(line + '\n')


def _get(url, params=None, timeout=40, raw=False):
    for attempt in range(2):
        try:
            r = requests.get(url, params=params or {}, timeout=timeout, headers=UA)
            if r.status_code == 200:
                return r.content if raw else r.json()
            raise RuntimeError(f'HTTP {r.status_code}')
        except Exception as e:
            if attempt == 1:
                log(f'WARN {url[:70]}: {e}')
            time.sleep(2)
    return None


def save(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


# ---------------------------------------------------------------- чистая логика (тестируется)
def unlock_events(detail, today, days=UNLOCK_DAYS, share_min=UNLOCK_MIN):
    """Разлоки (cliff) в ближайшие `days` дней с долей ≥ share_min обращения: [(день, доля, токенов, инсайдеры)]."""
    out = []
    for d, (tok, ins) in sorted(cliff_days(detail).items()):
        if not today <= d <= today + days * DAY:
            continue
        circ = circulating_before(detail, d)
        if circ > 0 and tok / circ >= share_min:
            out.append((d, tok / circ, tok, ins))
    return out


def binance_futures_events(info, now_ms):
    """Листинги (PENDING_TRADING в будущем) и делистинги (бессрочный контракт с близкой deliveryDate) из exchangeInfo."""
    ev = []
    for s in (info or {}).get('symbols', []):
        if s.get('quoteAsset') not in ('USDT', 'USDC') or s.get('underlyingType', 'COIN') != 'COIN':
            continue
        if s.get('contractType') != 'PERPETUAL':
            continue
        ob, dd = int(s.get('onboardDate') or 0), int(s.get('deliveryDate') or 0)
        if s.get('status') == 'PENDING_TRADING' and ob > now_ms:
            ev.append({'t': ob // 1000, 'type': 'listing', 'sym': s['symbol'],
                       'title': f"Листинг фьючерса {s['symbol']} на Binance"})
        if s.get('status') == 'TRADING' and now_ms < dd < FAR_FUTURE_MS:
            ev.append({'t': dd // 1000, 'type': 'delisting', 'sym': s['symbol'],
                       'title': f"Делистинг фьючерса {s['symbol']} на Binance"})
    return ev


def macro_events(rows):
    """События ForexFactory: только USD, важность High/Medium."""
    out = []
    for r in rows or []:
        if r.get('country') != 'USD' or r.get('impact') not in ('High', 'Medium'):
            continue
        try:
            t = int(datetime.fromisoformat(r['date']).timestamp())
        except Exception:
            continue
        out.append({'t': t, 'type': 'macro', 'title': r.get('title', ''), 'impact': r['impact'].lower(),
                    'forecast': r.get('forecast') or '', 'previous': r.get('previous') or ''})
    return out


def parse_rss(src, xml_bytes):
    """[(ts, src, title, link)] — только заголовок и ссылка."""
    out = []
    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        return out
    for it in root.iter('item'):
        title = (it.findtext('title') or '').strip()
        link = (it.findtext('link') or '').strip()
        pd = it.findtext('pubDate') or it.findtext('{http://purl.org/dc/elements/1.1/}date') or ''
        try:
            ts = int(parsedate_to_datetime(pd).timestamp())
        except Exception:
            try:
                ts = int(datetime.fromisoformat(pd.replace('Z', '+00:00')).timestamp())
            except Exception:
                ts = int(time.time())
        if title and link.startswith('http'):
            out.append({'t': ts, 'src': src, 'title': re.sub(r'\s+', ' ', title)[:220], 'link': link})
    return out


# ---------------------------------------------------------------- сбор
def build_unlocks(today):
    names = _get(LLAMA + '/emissionsProtocolsList') or []
    cg = _get('https://api.coingecko.com/api/v3/coins/list') or []
    sym_of = {c['id']: c['symbol'].upper() for c in cg}
    info = _get(FAPI + '/fapi/v1/exchangeInfo') or {}
    perps = {s['symbol'] for s in info.get('symbols', []) if s.get('contractType') == 'PERPETUAL' and s.get('status') == 'TRADING'}
    ev = []
    for name in names:
        d = _get(f'{LLAMA}/emissions/{name}', timeout=90)
        if not d:
            continue
        s = sym_of.get(d.get('gecko_id') or '')
        sym = next((c for c in (f'{s}USDT', f'1000{s}USDT') if s and c in perps), None)
        for day, share, tok, ins in unlock_events(d, today):
            ev.append({'t': day, 'type': 'unlock', 'sym': sym, 'coin': s or '', 'project': d.get('name', name),
                       'share': round(share * 100, 2), 'insiders': ins,
                       'title': f"Разлок {d.get('name', name)}{' (' + s + ')' if s else ''}: {share * 100:.1f}% обращения"})
        time.sleep(0.15)
    log(f'разлоки: проектов {len(names)}, событий на {UNLOCK_DAYS} дн. ≥{UNLOCK_MIN * 100:.0f}%: {len(ev)}')
    return ev


def build_binance(now_ms):
    ev = binance_futures_events(_get(FAPI + '/fapi/v1/exchangeInfo'), now_ms)
    for cat, kind in ((48, 'listing_news'), (161, 'delisting_news')):
        js = _get('https://www.binance.com/bapi/composite/v1/public/cms/article/list/query',
                  {'type': 1, 'catalogId': cat, 'pageNo': 1, 'pageSize': 10})
        try:
            arts = js['data']['catalogs'][0]['articles']
        except Exception:
            arts = []
        for a in arts:
            ev.append({'t': int(a.get('releaseDate', 0)) // 1000, 'type': kind, 'title': a.get('title', '')[:200],
                       'link': f"https://www.binance.com/en/support/announcement/{a.get('code', '')}"})
    return ev


def build_macro():
    out = []
    for w in ('thisweek', 'nextweek'):
        out += macro_events(_get(f'https://nfs.faireconomy.media/ff_calendar_{w}.json'))
    return out


def build_news():
    items = []
    for src, url in FEEDS:
        b = _get(url, raw=True, timeout=25)
        if b:
            items += parse_rss(src, b)
    seen, out = set(), []
    for it in sorted(items, key=lambda x: -x['t']):
        k = it['title'].lower()
        if k not in seen:
            seen.add(k); out.append(it)
    return out[:200]


def main():
    log('=== CALENDAR/NEWS стартовал ===')
    last_unlock = last_cal = last_news = 0
    unlocks = []
    while True:
        now = time.time()
        try:
            if now - last_news > 15 * 60:
                news = build_news()
                if news:
                    save(NEWS_F, {'ts': int(now), 'items': news})
                last_news = now
            if now - last_unlock > 12 * 3600:
                unlocks = build_unlocks(int(now) // DAY * DAY)
                last_unlock = now
            if now - last_cal > 2 * 3600 or not os.path.exists(CAL_F):
                ev = unlocks + build_binance(int(now * 1000)) + build_macro()
                ev.sort(key=lambda e: e['t'])
                save(CAL_F, {'ts': int(now), 'events': ev})
                last_cal = now
        except Exception as e:
            log(f'ERROR: {e}')
        time.sleep(60)


if __name__ == '__main__':
    main()
