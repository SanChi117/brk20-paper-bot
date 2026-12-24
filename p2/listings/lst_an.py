import json,gzip,random,numpy as np
from datetime import datetime,timezone
D=json.loads(gzip.decompress(open('d/lst.json.gz','rb').read()))
DAY=86400000; COST=0.002
CUT=datetime(2025,7,1,tzinfo=timezone.utc).timestamp()*1000
START={'coinbase':datetime(2024,6,1,tzinfo=timezone.utc).timestamp()*1000,'bithumb':datetime(2026,7,1,tzinfo=timezone.utc).timestamp()*1000}
PX={s:np.array(r,float) for s,r in D['px'].items()}
def sym(c):
    for s in (c+'USDT','1000'+c+'USDT'):
        if s in PX: return s
def short(r,a,b):
    t=r[:,0]; i=np.searchsorted(t,a); j=np.searchsorted(t,b)
    if i>=len(t) or j>=len(t) or t[i]!=a or j<=i: return None
    e=r[i,1]; st=e*1.15
    for k in range(i,j):
        if r[k,2]>=st: return -(st/e-1)-COST
    return -(r[j,1]/e-1)-COST
def stats(x):
    x=np.array([v for v in x if v is not None])
    if len(x)<3: return f'n {len(x)}'
    pf=x[x>0].sum()/-x[x<0].sum() if (x<0).any() else np.inf
    return f'n {len(x):3d} ср {x.mean()*100:+6.2f}% мед {np.median(x)*100:+6.2f}% PF {pf:5.2f} WR {(x>0).mean()*100:3.0f}%'
R=random.Random(3)
for ex in ('coinbase','bithumb'):
    for nm,h in (('L1 D+1…D+4',3),('L2 D+1…D+8',7)):
        res={}
        for c,t0 in D['first'][ex].items():
            if t0<START[ex]: continue
            s=sym(c)
            if not s: continue
            r=PX[s]; d=(t0//DAY)*DAY
            if r[0,0]>d-30*DAY: continue       # перп ≥30 дней до листинга
            g='обуч' if d<CUT else 'пров'
            res.setdefault(g,[]).append(short(r,d+DAY,d+(1+h)*DAY))
            ok=r[:,0][(r[:,0]>START['coinbase'])&(r[:,0]<r[-1,0]-(h+2)*DAY)]
            rd=float(R.choice(ok)); res.setdefault(g+'_к',[]).append(short(r,rd,rd+h*DAY))
        print(ex,nm,'| обуч:',stats(res.get('обуч',[])),'| пров:',stats(res.get('пров',[])),'| контроль о/п:',stats(res.get('обуч_к',[])),'/',stats(res.get('пров_к',[])))
