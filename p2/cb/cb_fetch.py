import json, time, urllib.request, os, csv, io, zipfile
from datetime import datetime, timezone, timedelta, date
import numpy as np
def get(u):
    for k in range(5):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read()
        except Exception as e:
            if '404' in str(e): return None
            time.sleep(2 + 2 * k)
os.makedirs('out', exist_ok=True)
t = datetime(2024, 11, 1, tzinfo=timezone.utc); end = datetime(2026, 12, 22, tzinfo=timezone.utc); rows = {}
while t < end:
    t2 = min(t + timedelta(hours=300), end)
    b = get(f'https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600&start={t.isoformat()}&end={t2.isoformat()}')
    for x in json.loads(b or b'[]'):
        rows[int(x[0]) * 1000] = x[4]
    t = t2; time.sleep(0.4)
cb = np.array(sorted(rows.items()), dtype=np.float64)
def months(a, b):
    m = a
    while m <= b:
        yield m; m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
def kl(kind, sym):
    out = {}
    base = 'spot' if kind == 'spot' else 'futures/um'
    urls = [f'https://data.binance.vision/data/{base}/monthly/klines/{sym}/1h/{sym}-1h-{m:%Y-%m}.zip' for m in months(date(2024, 11, 1), date(2026, 11, 1))]
    urls += [f'https://data.binance.vision/data/{base}/daily/klines/{sym}/1h/{sym}-1h-2026-12-{d:02d}.zip' for d in range(1, 22)]
    for u in urls:
        b = get(u)
        if not b: continue
        z = zipfile.ZipFile(io.BytesIO(b))
        for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))):
            if r and r[0].isdigit():
                t0 = int(r[0]); t0 = t0 // 1000 if t0 > 1e14 else t0      # спот с 2025 в микросекундах
                out[t0] = [float(r[1]), float(r[2]), float(r[3]), float(r[4])]
    return np.array([[t] + v for t, v in sorted(out.items())])
np.savez_compressed('out/cb.npz', cb=cb, bspot=kl('spot', 'BTCUSDT'), btc=kl('fut', 'BTCUSDT'), eth=kl('fut', 'ETHUSDT'))
print('cb', len(cb), flush=True)
