import json, gzip, urllib.request, time, os, re, csv, io, zipfile
from datetime import date
def get(u):
    for k in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=120).read()
        except Exception as e:
            if '404' in str(e): return None
            time.sleep(3 + 3 * k)
D = json.loads(gzip.decompress(open('in/detail.json.gz', 'rb').read()))
cg = json.loads(get('https://api.coingecko.com/api/v3/coins/list'))
sym_of = {c['id']: c['symbol'].upper() for c in cg}
def listing(prefix):
    out, marker = [], ''
    while True:
        x = get(f'https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?delimiter=/&prefix={prefix}' + (f'&marker={marker}' if marker else '')).decode()
        out += re.findall(r'<Prefix>([^<]+)</Prefix>', x)
        if '<IsTruncated>true</IsTruncated>' not in x: break
        marker = re.findall(r'<NextMarker>([^<]+)</NextMarker>', x)[0]
    return {p.rstrip('/').split('/')[-1] for p in out}
bn = listing('data/futures/um/monthly/klines/')
def months(a, b):
    m = a
    while m <= b:
        yield m; m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
os.makedirs('out', exist_ok=True); mp = {}
for k, d in D.items():
    s = sym_of.get(d.get('gecko_id') or '')
    if not s: continue
    for cand in (s + 'USDT', '1000' + s + 'USDT'):
        if cand in bn: mp[k] = cand; break
print('matched', len(mp), 'of', len(D), flush=True)
px = {}
for k, sym in mp.items():
    rows = {}
    urls = [f'https://data.binance.vision/data/futures/um/monthly/klines/{sym}/1d/{sym}-1d-{m:%Y-%m}.zip' for m in months(date(2024, 1, 1), date(2026, 11, 1))]
    urls += [f'https://data.binance.vision/data/futures/um/daily/klines/{sym}/1d/{sym}-1d-2026-12-{d:02d}.zip' for d in range(1, 23)]
    for u in urls:
        b = get(u)
        if not b: continue
        z = zipfile.ZipFile(io.BytesIO(b))
        for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))):
            if r and r[0].isdigit(): rows[int(r[0])] = [float(r[1]), float(r[2]), float(r[3]), float(r[4])]
    px[k] = {'sym': sym, 'rows': sorted([t] + v for t, v in rows.items())}
    print(k, sym, len(rows), flush=True)
open('out/px.json.gz', 'wb').write(gzip.compress(json.dumps(px).encode()))
