exec(open('pre4.py').read().split("def sim(")[0])
import pandas as pd
def dtrend(H):
    s=pd.Series(H[:,4],index=pd.to_datetime(H[:,0],unit='ms')); dc=s.resample('1D').last().dropna()
    sg=np.sign(dc-dc.ewm(span=50,adjust=False).mean()).shift(1)
    return {int(pd.Timestamp(k).value//10**6): v for k,v in sg.items()}
def run_trade(H,k,side,stop,trail=None,tp=None,hold=72):
    """вход на открытии бара k"""
    e=H[k,1]; best=e
    if side*(e-stop)<=0: return None
    for j in range(k,min(len(H),k+hold)):
        o,h,l,c=H[j,1:5]
        if (side==1 and l<=stop) or (side==-1 and h>=stop):
            px=min(o,stop) if side==1 else max(o,stop); return side*(px/e-1)-COST
        if tp is not None and ((side==1 and h>=tp) or (side==-1 and l<=tp)):
            px=max(o,tp) if side==1 else min(o,tp); return side*(px/e-1)-COST
        if trail:
            best=max(best,c) if side==1 else min(best,c)
            if (side==1 and c<best*(1-trail)) or (side==-1 and c>best*(1+trail)): return side*(c/e-1)-COST
    return side*(H[min(len(H)-1,k+hold-1),4]/e-1)-COST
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
            r=run_trade(H,k+1,side,mid,trail=0.15)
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
# контроль: тот же П1 в случайные моменты тех же монет (без сигнала)
R=random.Random(9)
for s,t in sig:
    H=Hc.get(s)
    if H is None or len(H)<300: continue
    i=R.randrange(800,len(H)-130); g='проверка' if H[i,0]>=TE0 else 'обучение'
    if H[i,0]<TR0: continue
    hi=H[i-71:i+1,2].max(); lo=H[i-71:i+1,3].min(); mid=(hi+lo)/2
    for k in range(i+1,i+49):
        c=H[k,4]
        if c>hi or c<lo:
            r=run_trade(H,k+1,1 if c>hi else -1,mid,trail=0.15)
            if r is not None: res['П1 СЛУЧАЙНО'][g].append(r)
            break
for nm in sorted(res):
    print(f'{nm:22s} | обучение: {stats(res[nm]["обучение"])} | проверка: {stats(res[nm]["проверка"])}')
