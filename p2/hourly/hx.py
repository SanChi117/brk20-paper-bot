import csv, io, os, re, sys, time, zipfile, json, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, datetime, timezone
import numpy as np, pandas as pd
B='https://data.binance.vision/data/futures/um'
def get(u):
    for k in range(4):
        try: return urllib.request.urlopen(u, timeout=60).read()
        except Exception as e:
            if '404' in str(e): return None
            time.sleep(1+k)
def listing(prefix):
    out, marker = [], ''
    while True:
        x=get(f'https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?delimiter=/&prefix={prefix}'+(f'&marker={marker}' if marker else '')).decode()
        out+=re.findall(r'<Prefix>([^<]+)</Prefix>',x)
        if '<IsTruncated>true</IsTruncated>' not in x: break
        marker=re.findall(r'<NextMarker>([^<]+)</NextMarker>',x)[0]
    return sorted({p.rstrip('/').split('/')[-1] for p in out if p.rstrip('/').split('/')[-1].endswith('USDT')})
def months(a,b):
    m=a
    while m<=b:
        yield m; m=date(m.year+(m.month==12),m.month%12+1,1)
def rows(u):
    b=get(u)
    if not b: return []
    z=zipfile.ZipFile(io.BytesIO(b))
    return list(csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))))
HR=3600000; END=date(2026,12,22)
DAYS=[date(2024,10,1)+timedelta(i) for i in range((END-date(2024,10,1)).days+1)]
M=json.load(open('fill_model.json'))
def one(sym):
    u=[f'{B}/monthly/klines/{sym}/1h/{sym}-1h-{m:%Y-%m}.zip' for m in months(date(2024,10,1),date(2026,11,1))]
    u+=[f'{B}/daily/klines/{sym}/1h/{sym}-1h-{d:%Y-%m-%d}.zip' for d in DAYS if d>=date(2026,12,1)]
    with ThreadPoolExecutor(16) as ex: K={int(r[0]):[float(r[1]),float(r[2]),float(r[3]),float(r[4]),float(r[7])] for L in ex.map(rows,u) for r in L if r and r[0].isdigit()}
    if len(K)<24*60: return None
    if sym=='BTCUSDT': print('HDR',rows(f'{B}/daily/metrics/{sym}/{sym}-metrics-2025-06-01.zip')[:2],flush=True)
    um=[f'{B}/daily/metrics/{sym}/{sym}-metrics-{d:%Y-%m-%d}.zip' for d in DAYS]
    with ThreadPoolExecutor(32) as ex: ML=[r for L in ex.map(rows,um) for r in L if r and r[0][:2]=='20']
    uf=[f'{B}/monthly/fundingRate/{sym}/{sym}-fundingRate-{m:%Y-%m}.zip' for m in months(date(2024,10,1),date(2026,11,1))]
    with ThreadPoolExecutor(16) as ex: FR=[r for L in ex.map(rows,uf) for r in L if r and r[0].isdigit()]
    t=np.array(sorted(K),dtype='int64'); A=np.array([K[x] for x in t])
    full=np.arange(t[0],t[-1]+1,HR)
    df=pd.DataFrame(A,index=t,columns=['o','h','l','c','qv']).reindex(full)
    c,h,l,qv=df.c,df.h,df.l,df.qv
    F=pd.DataFrame(index=full)
    F['p7']=c/c.shift(168)-1
    F['vol3']=qv.rolling(72).mean()/qv.shift(72).rolling(648).mean()
    F['rng3']=(h.rolling(72).max()-l.rolling(72).min())/(h.rolling(720).max()-l.rolling(720).min())
    if ML:
        mt=np.array([int(datetime.strptime(r[0][:19],'%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc).timestamp())*1000 for r in ML],dtype='int64')
        m=pd.DataFrame({'oi':[float(r[3] or 'nan') for r in ML],'toppos':[float(r[5] or 'nan') for r in ML],'taker':[float(r[7] or 'nan') for r in ML]},index=mt)
        m=m[~m.index.duplicated()].sort_index(); m=m[m.index%HR==0].reindex(full).ffill(limit=2)
    else:
        m=pd.DataFrame(np.nan,index=full,columns=['oi','toppos','taker'])
    F['oi3']=m.oi/m.oi.shift(72)-1; F['oi7']=m.oi/m.oi.shift(168)-1
    F['taker3']=m.taker.rolling(72,min_periods=60).mean()
    F['top3']=m.toppos.rolling(72,min_periods=60).mean()/m.toppos.rolling(720,min_periods=500).mean()-1
    if FR:
        fr=pd.Series([float(r[2]) for r in FR],index=[int(r[0])//HR*HR for r in FR]); fr=fr[~fr.index.duplicated()].sort_index()
        F['fund3']=fr.reindex(full,method='ffill').rolling(72,min_periods=1).mean()*1e4
    else: F['fund3']=np.nan
    F['oi_flat']=F.oi3-(c/c.shift(72)-1).abs()
    if os.environ.get('DBG'): print('DBG',sym,len(ML),ML[:1],{k:int(F[k].notna().sum()) for k in M['keys']},flush=True)
    X=F[M['keys']].values; mu=np.array(M['mu']); sd=np.array(M['sd'])
    sc=M['w'][0]+np.clip((X-mu)/sd,-5,5)@np.array(M['w'][1:])
    sc=np.where(np.isfinite(X).all(1),sc,np.nan)
    hits=[int(x) for x in full[np.nan_to_num(sc,nan=-99)>=M['thr']]]
    H=df[['o','h','l','c']].ffill().values
    dc=df.c.groupby(full//86400000).last()
    return {'t0':int(full[0]),'H':np.round(H,10).tolist() if hits else None,'hits':hits,'dc':{int(k):float(v) for k,v in dc.dropna().items()},
            'cover':float(np.isfinite(sc[full>=1733011200000]).mean()) if (full>=1733011200000).any() else 0}
k,n=int(sys.argv[1]),int(sys.argv[2]); os.makedirs('out',exist_ok=True)
syms=[s for s in listing('data/futures/um/monthly/klines/') if s not in ('BTCUSDT','ETHUSDT')][k::n]
res={}
for s in syms:
    try:
        r=one(s)
        if r: res[s]=r
    except Exception as e: print('ERR',s,e,flush=True)
if k==0:
    res['_BTC']=one('BTCUSDT') or {}
    st=json.loads(get('https://stablecoins.llama.fi/stablecoin/1'))
    print('USDTKEYS',list(st)[:20],str(st.get('tokens',[{}])[-1])[:300],flush=True)
    res['_USDT']=[(int(x['date']),(x.get('circulating') or x.get('totalCirculating') or {}).get('peggedUSD')) for x in st.get('tokens',[])]
import gzip; open(f'out/hx{k}.json.gz','wb').write(gzip.compress(json.dumps(res).encode()))
print('done',k,len(res),flush=True)
