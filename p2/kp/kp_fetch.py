#!/usr/bin/env python3
"""Публичные данные: Upbit KRW 1h свечи + Binance USDT-M 1h (data.binance.vision), 2025-01..2026-12-21."""
import csv, io, json, os, re, sys, time, zipfile, urllib.request
from datetime import datetime, timezone, date
import numpy as np
def get(u, tries=5):
    for k in range(tries):
        try:
            req = urllib.request.Request(u, headers={'Accept': 'application/json', 'User-Agent': 'Mozilla/5.0'})
            return urllib.request.urlopen(req, timeout=60).read()
        except Exception as e:
            if '404' in str(e): return None
            time.sleep(1 + 2 * k)
    return None
mk = json.loads(get('https://api.upbit.com/v1/market/all'))
krw = sorted(m['market'][4:] for m in mk if m['market'].startswith('KRW-'))
print('upbit KRW markets', len(krw), flush=True)
os.makedirs('out', exist_ok=True)
T0 = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
def upbit(base):
    rows = {}; to = None
    while True:
        u = f'https://api.upbit.com/v1/candles/minutes/60?market=KRW-{base}&count=200' + (f'&to={to}' if to else '')
        b = get(u)
        if not b: break
        js = json.loads(b)
        if not js: break
        for x in js:
            t = int(datetime.strptime(x['candle_date_time_utc'], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc).timestamp() * 1000)
            rows[t] = (x['opening_price'], x['high_price'], x['low_price'], x['trade_price'], x['candle_acc_trade_price'])
        tmin = min(rows)
        if tmin <= T0 or len(js) < 200: break
        to = datetime.fromtimestamp(tmin / 1000, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
        time.sleep(0.13)
    T = sorted(t for t in rows if t >= T0)
    return np.array([[t] + list(rows[t]) for t in T], dtype=np.float64)
def months(a, b):
    m = a
    while m <= b:
        yield m; m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
def binance(sym):
    out = {}
    urls = [f'https://data.binance.vision/data/futures/um/monthly/klines/{sym}/1h/{sym}-1h-{m:%Y-%m}.zip' for m in months(date(2025, 1, 1), date(2026, 11, 1))]
    urls += [f'https://data.binance.vision/data/futures/um/daily/klines/{sym}/1h/{sym}-1h-2026-12-{d:02d}.zip' for d in range(1, 22)]
    for u in urls:
        b = get(u, 3)
        if not b: continue
        z = zipfile.ZipFile(io.BytesIO(b))
        for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))):
            if r and r[0].isdigit(): out[int(r[0])] = (float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7]))
    T = sorted(out)
    return np.array([[t] + list(out[t]) for t in T], dtype=np.float64)
k, n = int(sys.argv[1]), int(sys.argv[2])
bases = ['BTC'] + [b for b in krw if b != 'BTC'][k::n] if k == 0 else [b for b in krw if b != 'BTC'][k::n]
for i, b in enumerate(bases):
    t0 = time.time()
    for sym in (b + 'USDT', '1000' + b + 'USDT'):
        bn = binance(sym)
        if len(bn) > 500: break
    if len(bn) <= 500: print(i, b, 'no binance', flush=True); continue
    up = upbit(b)
    if len(up) < 500: print(i, b, 'no upbit', flush=True); continue
    np.savez_compressed(f'out/{b}.npz', up=up, bn=bn, sym=np.array(sym))
    print(i, b, sym, len(up), len(bn), f'{time.time()-t0:.0f}s', flush=True)
