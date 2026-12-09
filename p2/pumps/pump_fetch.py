#!/usr/bin/env python3
"""Пампы Binance USDT-M: свечи всех символов (включая делистнутые) из data.binance.vision.
1h: 2024-11 … 2026-12-08; 1d: вся история (для ATH); 15m: дни вокруг кандидатов (−1 … +8 дней)."""
import csv, io, os, re, sys, time, zipfile, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, datetime, timezone
import numpy as np
B = 'https://data.binance.vision/data/futures/um'
def get(u):
    for k in range(4):
        try: return urllib.request.urlopen(u, timeout=60).read()
        except Exception as e:
            if '404' in str(e): return None
            time.sleep(1 + k)
def listing(prefix):
    out, marker = [], ''
    while True:
        x = get(f'https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?delimiter=/&prefix={prefix}' + (f'&marker={marker}' if marker else '')).decode()
        out += re.findall(r'<Prefix>([^<]+)</Prefix>', x)
        if '<IsTruncated>true</IsTruncated>' not in x: break
        marker = re.findall(r'<NextMarker>([^<]+)</NextMarker>', x)[0]
    return sorted({p.rstrip('/').split('/')[-1] for p in out if p.rstrip('/').split('/')[-1].endswith('USDT')})
def kl(url):
    b = get(url)
    if not b: return []
    z = zipfile.ZipFile(io.BytesIO(b))
    return [(int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7]))
            for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r and r[0].isdigit()]
def months(a, b):
    m = a
    while m <= b:
        yield m; m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
def ms(d): return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)
def one(sym):
    urls = [f'{B}/monthly/klines/{sym}/1h/{sym}-1h-{m:%Y-%m}.zip' for m in months(date(2024, 11, 1), date(2026, 11, 1))]
    urls += [f'{B}/daily/klines/{sym}/1h/{sym}-1h-{d:%Y-%m-%d}.zip' for d in (date(2026, 12, 1) + timedelta(i) for i in range(8))]
    with ThreadPoolExecutor(8) as ex: h1 = sorted({r[0]: r for L in ex.map(kl, urls) for r in L}.values())
    if len(h1) < 24 * 40: return
    d1u = [f'{B}/monthly/klines/{sym}/1d/{sym}-1d-{m:%Y-%m}.zip' for m in months(date(2019, 9, 1), date(2026, 11, 1))]
    with ThreadPoolExecutor(8) as ex: d1 = sorted({r[0]: r for L in ex.map(kl, d1u) for r in L}.values())
    H = np.array(h1, dtype=np.float64); D = np.array(d1, dtype=np.float64).reshape(-1, 6)
    c, qv, t = H[:, 4], H[:, 5], H[:, 0]
    cand = []; last = -1e18
    for i in range(24, len(c)):
        if t[i] - t[i - 24] != 24 * 3600e3: continue
        r24 = c[i] / c[i - 24] - 1
        r4 = c[i] / c[i - 4] - 1 if t[i] - t[i - 4] == 4 * 3600e3 else 0
        vm = qv[max(0, i - 720):i].mean() if i > 100 else np.inf
        if (r24 >= 0.3 or (r4 >= 0.08 and qv[i] >= 5 * vm)) and t[i] - last >= 72 * 3600e3:
            cand.append(t[i]); last = t[i]
    days = set()
    for tt in cand:
        d0 = datetime.fromtimestamp(tt / 1000, timezone.utc).date()
        days |= {d0 + timedelta(k) for k in range(-1, 9)}
    u15 = [f'{B}/daily/klines/{sym}/15m/{sym}-15m-{d:%Y-%m-%d}.zip' for d in sorted(days) if d <= date(2026, 12, 8)]
    with ThreadPoolExecutor(8) as ex: m15 = sorted({r[0]: r for L in ex.map(kl, u15) for r in L}.values())
    M = np.array(m15, dtype=np.float64).reshape(-1, 6)
    np.savez_compressed(f'out/{sym}.npz', h1=H.astype(np.float64), d1=D[:, [0, 2]], m15=M, cand=np.array(cand))
def main():
    k, n = int(sys.argv[1]), int(sys.argv[2]); os.makedirs('out', exist_ok=True)
    syms = listing('data/futures/um/monthly/klines/'); mine = syms[k::n]
    print(len(syms), 'symbols, mine', len(mine), flush=True)
    for i, s in enumerate(mine):
        t0 = time.time()
        try: one(s)
        except Exception as e: print('ERR', s, e, flush=True)
        print(i, s, f'{time.time() - t0:.0f}s', flush=True)
main()
