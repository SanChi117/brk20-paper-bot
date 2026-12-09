exec(open('analyze.py').read())
import pandas as pd
keys=['p7','vol3','rng3','oi3','oi7','oi_flat','taker3','top3','fund3']
def panel(s):
    z=L(s); H=z['h1']; p=f'{CD}/{s}.npz'
    if not os.path.exists(p) or len(H)<800: return None
    Z=np.load(p)
    df=pd.DataFrame(H[:,1:6],index=H[:,0].astype('int64'),columns=['o','h','l','c','qv'])
    full=np.arange(df.index[0],df.index[-1]+1,int(HR)); df=df.reindex(full)
    c=df.c; h=df.h; l=df.l; qv=df.qv
    F=pd.DataFrame(index=full)
    F['p7']=c/c.shift(168)-1
    F['vol3']=qv.rolling(72).mean()/qv.shift(72).rolling(648).mean()
    F['rng3']=(h.rolling(72).max()-l.rolling(72).min())/(h.rolling(720).max()-l.rolling(720).min())
    m=pd.DataFrame(Z['m'].astype(float),index=Z['t'].astype('int64'),columns=['oi','topacc','toppos','all','taker']).reindex(full).ffill(limit=2)
    F['oi3']=m.oi/m.oi.shift(72)-1; F['oi7']=m.oi/m.oi.shift(168)-1
    F['taker3']=m.taker.rolling(72,min_periods=60).mean()
    F['top3']=m.toppos.rolling(72,min_periods=60).mean()/m.toppos.rolling(720,min_periods=500).mean()-1
    fr=pd.Series(Z['f'][:,1] if len(Z['f']) else [],index=Z['f'][:,0].astype('int64') if len(Z['f']) else [])
    F['fund3']=fr.reindex(full,method='ffill').rolling(72,min_periods=1).mean()*1e4 if len(fr) else np.nan
    F['oi_flat']=F.oi3-(c/c.shift(72)-1).abs()
    ev=np.array([H[i,0] for i in events(s,z,0.5)],dtype='int64')
    idx=full[(full>=TR0)][::6]
    y=np.array([bool(((ev>t+HR)&(ev<=t+48*HR)).any()) for t in idx]) if len(ev) else np.zeros(len(idx),bool)
    X=F.loc[idx,keys].values
    return idx,X,y
T=[];X=[];Y=[]
for s in syms:
    if s in ('BTCUSDT','ETHUSDT'): continue
    r=panel(s)
    if r is None: continue
    T.append(r[0]); X.append(r[1]); Y.append(r[2])
T=np.concatenate(T); X=np.vstack(X); Y=np.concatenate(Y); TE=T>=TE0
ok=np.isfinite(X).all(1); X,Y,TE=X[ok],Y[ok],TE[ok]
print('наблюдений',len(Y),'базовая частота: обучение %.3f%%, проверка %.3f%%'%(Y[~TE].mean()*100,Y[TE].mean()*100))
from numpy.linalg import solve
mu=X[~TE].mean(0); sd=X[~TE].std(0); Xs=np.clip((X-mu)/sd,-5,5); A=np.c_[np.ones(len(Xs)),Xs]; w=np.zeros(A.shape[1])
for it in range(50):
    p=1/(1+np.exp(-A[~TE]@w)); g=A[~TE].T@(p-Y[~TE]); Hs=(A[~TE]*(p*(1-p))[:,None]).T@A[~TE]+1e-3*np.eye(len(w)); w-=solve(Hs,g)
print('веса:',' '.join(f'{k}:{v:+.2f}' for k,v in zip(['const']+keys,w)))
sc=A@w
for q in (0.99,0.995,0.999):
    thr=np.quantile(sc[~TE],q)
    for nm,m in (('обучение',~TE),('проверка',TE)):
        sel=m&(sc>=thr); base=Y[m].mean()
        print(f'  верхние {100-q*100:.1f}% — {nm}: сигналов {sel.sum():5d}, памп после {Y[sel].mean()*100:5.2f}% (база {base*100:.2f}%, ×{Y[sel].mean()/base:4.1f}), поймано {Y[sel].sum()/Y[m].sum()*100:4.1f}% пампов')
