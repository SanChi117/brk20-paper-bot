exec(open('pre4.py').read().split("def sim(")[0])
import pandas as pd
def dtrend(H):
    s=pd.Series(H[:,4],index=pd.to_datetime(H[:,0],unit='ms')); dc=s.resample('1D').last().dropna()
    sg=np.sign(dc-dc.ewm(span=50,adjust=False).mean()).shift(1)
    return {int(pd.Timestamp(k).value//10**6): v for k,v in sg.items()}
TRADES=[]
def run_trade(H,k,side,stop,trail=None,tp=None,hold=72,rec=False):
    """вход на открытии бара k"""
    r=_run(H,k,side,stop,trail,tp,hold)
    if r is None: return None
    if rec: TRADES.append((H[k,0],H[min(len(H)-1,r[1]),0]+HR,r[0],abs(H[k,1]-stop)/H[k,1]))
    return r[0]
def _run(H,k,side,stop,trail,tp,hold):
    e=H[k,1]; best=e
    if side*(e-stop)<=0: return None
    for j in range(k,min(len(H),k+hold)):
        o,h,l,c=H[j,1:5]
        if (side==1 and l<=stop) or (side==-1 and h>=stop):
            px=min(o,stop) if side==1 else max(o,stop); return side*(px/e-1)-COST,j
        if tp is not None and ((side==1 and h>=tp) or (side==-1 and l<=tp)):
            px=max(o,tp) if side==1 else min(o,tp); return side*(px/e-1)-COST,j
        if trail:
            best=max(best,c) if side==1 else min(best,c)
            if (side==1 and c<best*(1-trail)) or (side==-1 and c>best*(1+trail)): return side*(c/e-1)-COST,j
    return side*(H[min(len(H)-1,k+hold-1),4]/e-1)-COST,min(len(H)-1,k+hold-1)
res=collections.defaultdict(lambda: collections.defaultdict(list)); last={}; Hc={}; DT={}
for s,t in sig:
    if s in last and t-last[s]<48*HR: continue
    last[s]=t
    if s not in Hc: Hc[s]=L(s)['h1']; DT[s]=dtrend(Hc[s])
    H=Hc[s]; i=int(np.searchsorted(H[:,0],t))
    if i+125>=len(H) or H[i,0]!=t or i<72: continue
    g='проверка' if t>=TE0 else 'обучение'
    hi=H[i-71:i+1,2].max(); lo=H[i-71:i+1,3].min(); mid=(hi+lo)/2
    for k in range(i+1,i+49):
        c=H[k,4]
        if c>hi or c<lo:
            side=1 if c>hi else -1
            r=run_trade(H,k+1,side,mid,trail=0.15,rec=(side==1))
            if r is not None: res['П1 по пробою'][g].append(r); res['П1 лонги' if side==1 else 'П1 шорты'][g].append(r)
            ext=H[k,2]*1.01 if side==1 else H[k,3]*0.99
            r=run_trade(H,k+1,-side,ext,tp=mid)
            if r is not None: res['П2 против пробоя'][g].append(r)
            break
    day=int(t//86400000*86400000); tr=DT[s].get(day,np.nan)
    if tr==tr and tr!=0:
        e=H[i+1,1]
        for nm,sd in (('Т1 по тренду дня',tr),('Т2 против тренда дня',-tr)):
            r=run_trade(H,i+1,int(sd),e*(1-0.10*sd),trail=0.20)
            if r is not None: res[nm][g].append(r)

T=sorted(TRADES); sd=np.array([x[3] for x in T])
print('П1 лонги: сделок',len(T),' стоп до середины диапазона: медиана %.1f%%, 90%%-й %.1f%%'%(np.median(sd)*100,np.quantile(sd,.9)*100))
ev=sorted([(a,1) for a,b,_,_ in T]+[(b,-1) for a,b,_,_ in T]); cur=mx=0
for _,d in ev: cur+=d; mx=max(mx,cur)
print('макс. одновременно открытых:',mx)
for risk in (0.02,0.05):
    for per,(a0,a1) in (('обучение',(TR0,TE0)),('проверка',(TE0,1e18)),('всё',(TR0,1e18))):
        eq=500.0; pk=eq; dd=0; openp=[]; months=collections.defaultdict(float)
        for (t0,t1,r,sdist) in [x for x in T if a0<=x[0]<a1]:
            # закрыть завершённые
            for p in [p for p in openp if p[0]<=t0]:
                eq+=p[1]; pk=max(pk,eq); dd=max(dd,1-eq/pk); openp.remove(p)
            if len(openp)>=5 or eq<=0: continue
            notional=min(eq*risk/max(sdist,1e-4), eq*20)
            pnl=notional*r; openp.append((t1,pnl))
            months[datetime.datetime.utcfromtimestamp(t1/1000).strftime('%Y-%m')]+=pnl
        for p in openp: eq+=p[1]; pk=max(pk,eq); dd=max(dd,1-eq/pk)
        mv=sorted(months.items(),key=lambda x:x[1])
        print(f'риск {risk*100:.0f}%, {per}: 500$ -> {eq:,.0f}$, макс. просадка {dd*100:.0f}%, худший месяц {mv[0][0]} {mv[0][1]:+,.0f}$, лучший {mv[-1][0]} {mv[-1][1]:+,.0f}$')
