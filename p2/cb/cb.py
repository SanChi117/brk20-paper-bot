import numpy as np, random, datetime, pandas as pd
z=np.load('/home/claude/cb/data/cb.npz'); H=3600e3
TE0=datetime.datetime(2026,1,1).timestamp()*1e3; TR0=datetime.datetime(2025,1,1).timestamp()*1e3
cb=pd.Series(z['cb'][:,1],index=z['cb'][:,0].astype('int64')); bs=pd.Series(z['bspot'][:,4],index=z['bspot'][:,0].astype('int64'))
p=(cb/bs-1).dropna(); idx=np.arange(p.index.min(),p.index.max()+1,int(H)); p=p.reindex(idx)
m24=p.rolling(24,min_periods=20).mean(); zz=(m24-m24.rolling(720,min_periods=500).mean().shift(24))/m24.rolling(720,min_periods=500).std().shift(24)
def run(arr,t0,side,hold):
    i=int(np.searchsorted(arr[:,0],t0))
    if i+hold>=len(arr): return None
    e=arr[i,1]; st=e*(1-0.05*side)
    for k in range(i,i+hold):
        o,h,l,c=arr[k,1:5]
        if (side==1 and l<=st) or (side==-1 and h>=st): return side*(st/e-1)-0.001
    return side*(arr[i+hold-1,4]/e-1)-0.001
def stats(x):
    x=np.array([v for v in x if v is not None])
    if not len(x): return 'n 0'
    pf=x[x>0].sum()/-x[x<0].sum() if (x<0).any() else np.inf
    return f'n {len(x):3d} ср {x.mean()*100:+5.2f}% PF {pf:4.2f} WR {(x>0).mean()*100:3.0f}%'
R=random.Random(1)
print('премия: медиана %.3f%%, 5–95%%: %.3f..%.3f%%'%(np.nanmedian(p)*100,np.nanquantile(p,.05)*100,np.nanquantile(p,.95)*100))
for thr in (1.0,1.5,2.0):
    for coin in ('btc','eth'):
        A=z[coin]
        for hold in (24,72):
            res={('L','2025'):[],('L','2026'):[],('S','2025'):[],('S','2026'):[],('C','2025'):[],('C','2026'):[]}
            last=-1e18
            for t,v in zz.items():
                if t<TR0 or not np.isfinite(v) or abs(v)<thr or t-last<24*H: continue
                last=t; g='2026' if t>=TE0 else '2025'; side=1 if v>0 else -1
                res[('L' if side==1 else 'S',g)].append(run(A,t+H,side,hold))
                tr=float(R.choice(zz.index[(zz.index>=TR0)])); res[('C','2026' if tr>=TE0 else '2025')].append(run(A,tr+H,side,hold))
            print(f'z≥{thr} {coin.upper()} {hold}ч | лонг 2025: {stats(res["L","2025"])} | 2026: {stats(res["L","2026"])} | шорт 2025: {stats(res["S","2025"])} | 2026: {stats(res["S","2026"])} | случайно 25/26: {stats(res["C","2025"])} / {stats(res["C","2026"])}')
