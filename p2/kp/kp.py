import glob, os, numpy as np, random, collections, datetime
D='/home/claude/kp/data'; HR=3600e3; COST=0.003
TE0=datetime.datetime(2026,1,1).timestamp()*1e3
def load(b):
    z=np.load(f'{D}/{b}.npz'); return z['up'],z['bn']
upB,bnB=load('BTC')
def align(up,bn):
    t=np.intersect1d(up[:,0],bn[:,0])
    iu=np.searchsorted(up[:,0],t); ib=np.searchsorted(bn[:,0],t)
    return t,up[iu],bn[ib]
tB,uB,bB=align(upB,bnB); btc_ratio=dict(zip(tB,uB[:,4]/bB[:,4]))
def stats(x):
    x=np.array(x)
    if not len(x): return 'n 0'
    pf=x[x>0].sum()/-x[x<0].sum() if (x<0).any() else np.inf
    return f'n {len(x):4d} ср {x.mean()*100:+6.2f}% медиана {np.median(x)*100:+6.2f}% PF {pf:5.2f} WR {(x>0).mean()*100:3.0f}%'
def trade(bn,j,side,hold,prem=None,exit_lvl=None):
    """вход на открытии бара j Binance; стоп 15%"""
    e=bn[j,1]; st=e*(1+0.15*side*-1) if side==1 else e*1.15
    st=e*0.85 if side==1 else e*1.15
    for k in range(j,min(len(bn),j+hold)):
        o,h,l,c=bn[k,1:5]
        if side==-1 and h>=st: return -(max(o,st)/e-1)-COST
        if side==1 and l<=st: return min(o,st)/e-1-COST
        if exit_lvl is not None and prem is not None:
            p=prem.get(bn[k,0])
            if p is not None and ((side==-1 and p<exit_lvl) or (side==1 and p>-exit_lvl)):
                return side*(c/e-1)-COST
    k=min(len(bn)-1,j+hold-1); return side*(bn[k,4]/e-1)-COST
res=collections.defaultdict(lambda: collections.defaultdict(list)); R=random.Random(3); nev=collections.Counter()
for f in sorted(glob.glob(f'{D}/*.npz')):
    b=os.path.basename(f)[:-4]
    if b in ('BTC','USDT','USDC'): continue
    up,bn=load(b); t,u,bb=align(up,bn)
    if len(t)<500: continue
    ratio=u[:,4]/bb[:,4]; br=np.array([btc_ratio.get(x,np.nan) for x in t]); prem=ratio/br-1
    if not np.isfinite(np.nanmedian(prem)) or abs(np.nanmedian(prem))>0.03: nev['пара отсеяна']+=1; continue
    pm=dict(zip(t,prem))
    bidx={x:i for i,x in enumerate(bn[:,0])}
    for X in (0.03,0.05,0.10):
        for side,sgn in ((-1,1),(1,-1)):
            last=-1e18
            for i in range(len(t)):
                p=prem[i]
                if not np.isfinite(p) or sgn*p<X or t[i]-last<72*HR: continue
                last=t[i]; j=bidx.get(t[i])
                if j is None or j+73>=len(bn) or j<24 or (bn[j-23:j+1,5]<=0).any(): continue
                g='проверка' if t[i]>=TE0 else 'обучение'; nm=('ШОРТ' if side==-1 else 'ЛОНГ')+f' премия {"≥" if side==-1 else "≤ −"}{X*100:.0f}%'
                nev[nm]+=1
                res[nm+' K1 24ч'][g].append(trade(bn,j+1,side,24))
                res[nm+' K2 72ч'][g].append(trade(bn,j+1,side,72))
                res[nm+' K3 до премии<1%'][g].append(trade(bn,j+1,side,72,pm,0.01))
                if side==-1:
                    jr=R.randrange(0,len(bn)-80); gr='проверка' if bn[jr,0]>=TE0 else 'обучение'
                    res[nm+' КОНТРОЛЬ 72ч'][gr].append(trade(bn,jr+1,-1,72))
print('отсеяно пар:', nev['пара отсеяна'])
for nm in sorted(res):
    print(f'{nm:38s} | 2025: {stats(res[nm]["обучение"])} | 2026: {stats(res[nm]["проверка"])}')
