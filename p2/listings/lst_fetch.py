import json, time, urllib.request, os, re, csv, io, zipfile, gzip
from datetime import datetime, timezone, timedelta, date
def get(u, hdr=None):
    for k in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=hdr or {'User-Agent': 'Mozilla/5.0'}), timeout=60).read()
        except Exception as e:
            if '404' in str(e) or '400' in str(e): return None
            time.sleep(2 + 2 * k)
out = {'bithumb': {}, 'coinbase': {}}
# Bithumb: все KRW-рынки, дневные свечи с самого начала
tk = json.loads(get('https://api.bithumb.com/public/ticker/ALL_KRW'))['data']
for c in [x for x in tk if x != 'date']:
    b = get(f'https://api.bithumb.com/public/candlestick/{c}_KRW/24h')
    try:
        d = json.loads(b)['data']; out['bithumb'][c] = int(d[0][0])
    except Exception:
        pass
    time.sleep(0.12)
print('bithumb', len(out['bithumb']), flush=True)
# Coinbase: USD-продукты, первая свеча — поиск назад по 300 дней
pr = json.loads(get('https://api.exchange.coinbase.com/products'))
usd = sorted({p['base_currency'] for p in pr if p['quote_currency'] == 'USD'})
for c in usd:
    first = None; end = datetime(2026, 12, 24, tzinfo=timezone.utc)
    for _ in range(12):
        st = end - timedelta(days=300)
        b = get(f'https://api.exchange.coinbase.com/products/{c}-USD/candles?granularity=86400&start={st.isoformat()}&end={end.isoformat()}')
        js = json.loads(b or b'[]')
        if not js: break
        first = min(x[0] for x in js) * 1000
        if len(js) < 290: break
        end = st
        time.sleep(0.35)
    if first: out['coinbase'][c] = int(first)
    time.sleep(0.35)
print('coinbase', len(out['coinbase']), flush=True)
def listing(prefix):
    o, marker = [], ''
    while True:
        x = get(f'https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?delimiter=/&prefix={prefix}' + (f'&marker={marker}' if marker else '')).decode()
        o += re.findall(r'<Prefix>([^<]+)</Prefix>', x)
        if '<IsTruncated>true</IsTruncated>' not in x: break
        marker = re.findall(r'<NextMarker>([^<]+)</NextMarker>', x)[0]
    return {p.rstrip('/').split('/')[-1] for p in o}
bn = listing('data/futures/um/monthly/klines/')
T0 = datetime(2024, 6, 1, tzinfo=timezone.utc).timestamp() * 1000
need = set()
for ex in out:
    for c, t in out[ex].items():
        if t >= T0:
            for s in (c + 'USDT', '1000' + c + 'USDT'):
                if s in bn: need.add(s); break
def months(a, b):
    m = a
    while m <= b:
        yield m; m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
px = {}
for s in sorted(need):
    rows = {}
    urls = [f'https://data.binance.vision/data/futures/um/monthly/klines/{s}/1d/{s}-1d-{m:%Y-%m}.zip' for m in months(date(2024, 1, 1), date(2026, 11, 1))]
    urls += [f'https://data.binance.vision/data/futures/um/daily/klines/{s}/1d/{s}-1d-2026-12-{d:02d}.zip' for d in range(1, 24)]
    for u in urls:
        b = get(u)
        if not b: continue
        z = zipfile.ZipFile(io.BytesIO(b))
        for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))):
            if r and r[0].isdigit(): rows[int(r[0])] = [float(r[1]), float(r[2]), float(r[3]), float(r[4])]
    px[s] = sorted([t] + v for t, v in rows.items())
os.makedirs('out', exist_ok=True)
open('out/lst.json.gz', 'wb').write(gzip.compress(json.dumps({'first': out, 'px': px}).encode()))
print('px', len(px), flush=True)
