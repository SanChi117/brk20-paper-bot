import glob, os, json, numpy as np, datetime, collections, random
D='/home/claude/pumps/data'; CD='/home/claude/crowddata'
HR=3600e3; M15=900e3
TR0=datetime.datetime(2024,12,1).timestamp()*1e3; TE0=datetime.datetime(2025,12,1).timestamp()*1e3
COST=0.003
def L(sym): return np.load(f'{D}/{sym}.npz')
syms=sorted(os.path.basename(p)[:-4] for p in glob.glob(f'{D}/*.npz'))
BTC=L('BTCUSDT')['h1']
def btc7(t):
    i=np.searchsorted(BTC[:,0],t,side='right')-1; j=np.searchsorted(BTC[:,0],t-7*24*HR)
    return BTC[i,4]/BTC[j,4]-1 if i>0 and j<i else np.nan
def crowd(sym,t):
    p=f'{CD}/{sym}.npz'
    if not os.path.exists(p): return np.nan,np.nan
    z=np.load(p); tt=z['t']; j=np.searchsorted(tt,t,side='right')-1; k=np.searchsorted(tt,t-24*HR)
    oi=z['m'][:,0]; f=z['f']
    oich=oi[j]/oi[k]-1 if j>0 and k<j and tt[j]>=t-2*HR and oi[k]>0 else np.nan
    fi=np.searchsorted(f[:,0],t,side='right')-1 if len(f) else -1
    return oich,(f[fi,1]*1e4 if fi>=0 else np.nan)
def path15(m15,t0,hours):
    i=np.searchsorted(m15[:,0],t0); j=np.searchsorted(m15[:,0],t0+hours*HR)
    return m15[i:j]
def events(sym,z,T):
    H=z['h1']; t,c=H[:,0],H[:,4]; out=[]; last=-1e18
    for i in range(24,len(c)-1):
        if t[i]-t[i-24]!=24*HR: continue
        if c[i]/c[i-24]-1>=T and t[i]-last>=72*HR:
            out.append(i); last=t[i]
    return out
def fwd(H,i):
    t,o,h,l,c=H[:,0],H[:,1],H[:,2],H[:,3],H[:,4]; e=o[i+1]; r={}
    for k,nm in ((1,'1h'),(4,'4h'),(12,'12h'),(24,'24h'),(72,'3d'),(168,'7d')):
        j=i+k
        r[nm]=c[j]/e-1 if j<len(c) and t[j]-t[i]==k*HR else np.nan
    seg=slice(i+1,min(len(c),i+169))
    r['mfe']=h[seg].max()/e-1; r['mae']=l[seg].min()/e-1
    return r
def fade(z,i,tp):
    H=z['h1']; m=z['m15']; t0=H[i,0]+HR; base=H[i-24,4]
    seg=path15(m,t0,48+72)
    if len(seg)<50: return None
    peak=max(H[i,2],seg[0,2]); ent=None
    for k in range(1,len(seg)):
        if seg[k,0]>t0+48*HR: return None
        peak=max(peak,seg[k-1,2])
        if seg[k,2]<peak and seg[k,4]<seg[k-1,3] and k+1<len(seg):
            ent=k+1; break
    if ent is None: return None
    e=seg[ent,1]; st=peak*1.01
    if st<=e: return None
    target=None if tp is None else e-(peak-base)*tp
    if target is not None and target>=e: target=None
    tend=seg[ent,0]+72*HR
    for k in range(ent,len(seg)):
        o,h,l,c=seg[k,1:5]
        if seg[k,0]>=tend: return (e-o)/e-COST,(st-e)/e,seg[ent,0]
        if h>=st: return (e-max(o,st))/e-COST,(st-e)/e,seg[ent,0]
        if target is not None and l<=target: return (e-min(o,target))/e-COST,(st-e)/e,seg[ent,0]
    return (e-seg[-1,4])/e-COST,(st-e)/e,seg[ent,0]
def mom_events(z,X):
    H=z['h1']; t,c,qv=H[:,0],H[:,4],H[:,5]; out=[]; last=-1e18
    for i in range(720,len(c)-1):
        if t[i]-t[i-4]!=4*HR: continue
        if c[i]/c[i-4]-1>=X and qv[i]>=5*qv[i-720:i].mean() and t[i]-last>=72*HR: out.append(i); last=t[i]
    return out
def mom(z,i,trail,use15=True):
    H=z['h1']; m=z['m15']; t0=H[i,0]+HR
    seg=path15(m,t0,72) if use15 else None
    if seg is None or len(seg)<20: return None
    e=seg[0,1]; st=e*0.9; best=e
    for k in range(len(seg)):
        o,h,l,c=seg[k,1:5]
        if l<=st: return (min(o,st)/e-1)-COST,0.10,t0
        best=max(best,c)
        if c<best*(1-trail): return (c/e-1)-COST,0.10,t0
    return seg[-1,4]/e-1-COST,0.10,t0
def stats(x):
    x=np.array([v for v in x if v==v])
    if not len(x): return 'n 0'
    pf=x[x>0].sum()/-x[x<0].sum() if (x<0).any() else np.inf
    return f'n {len(x):4d} ср {x.mean()*100:+6.2f}% медиана {np.median(x)*100:+6.2f}% PF {pf:4.2f} WR {(x>0).mean()*100:3.0f}%'
