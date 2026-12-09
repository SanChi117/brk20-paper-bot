exec(open('analyze.py').read())
def fade1h(H,i,tp,peak_from=24):
    """то же правило на часовых свечах (для честного сравнения со случайными входами)"""
    base=H[i-24,4]; peak=H[i-peak_from+1:i+1,2].max(); ent=None
    for k in range(i+1,min(len(H)-1,i+49)):
        if H[k,2]<peak and H[k,4]<H[k-1,3]: ent=k+1; break
        peak=max(peak,H[k,2])
    if ent is None or ent>=len(H): return None
    e=H[ent,1]; st=peak*1.01
    if st<=e: return None
    target=None if tp is None else e-(peak-base)*tp
    if target is not None and target>=e: target=None
    for k in range(ent,min(len(H),ent+72)):
        o,h,l,c=H[k,1:5]
        if h>=st: return (e-max(o,st))/e-COST
        if target is not None and l<=target: return (e-min(o,target))/e-COST
    k=min(len(H)-1,ent+71); return (e-H[k,4])/e-COST
def mom1h(H,i,trail):
    if i+2>=len(H): return None
    e=H[i+1,1]; st=e*0.9; best=e
    for k in range(i+1,min(len(H),i+73)):
        o,h,l,c=H[k,1:5]
        if l<=st: return min(o,st)/e-1-COST
        best=max(best,c)
        if c<best*(1-trail): return c/e-1-COST
    return H[min(len(H)-1,i+72),4]/e-1-COST
R=random.Random(2)
res=collections.defaultdict(lambda: collections.defaultdict(list))
for s in syms:
    if s in ('BTCUSDT','ETHUSDT'): continue
    z=L(s); H=z['h1']
    if len(H)<800: continue
    for i in events(s,z,0.5):
        if H[i,0]<TR0 or i+80>=len(H): continue
        g='train' if H[i,0]<TE0 else 'test'
        for nm,tp in (('B1 тейк 38%',0.382),('B2 тейк 62%',0.618),('B3 без тейка',None)):
            r=fade(z,i,tp); 
            if r: res[nm+' 15m'][g].append(r[0])
            r1=fade1h(H,i,tp)
            if r1 is not None: res[nm+' 1h'][g].append(r1)
            j=R.randrange(48,len(H)-80); rc=fade1h(H,j,tp)
            if rc is not None: res[nm+' 1h СЛУЧАЙНО'][g].append(rc)
    for X in (0.08,0.15):
        for i in mom_events(z,X):
            if H[i,0]<TR0 or i+80>=len(H): continue
            g='train' if H[i,0]<TE0 else 'test'
            for tr in (0.10,0.20):
                nm=f'A рост4ч≥{X*100:.0f}% трейл {tr*100:.0f}%'
                r=mom(z,i,tr)
                if r: res[nm+' 15m'][g].append(r[0])
                r1=mom1h(H,i,tr)
                if r1 is not None: res[nm+' 1h'][g].append(r1)
                j=R.randrange(720,len(H)-80); rc=mom1h(H,j,tr)
                if rc is not None: res[nm+' 1h СЛУЧАЙНО'][g].append(rc)
for nm in sorted(res):
    print(f'{nm:38s} обучение: {stats(res[nm]["train"])}  | проверка: {stats(res[nm]["test"])}')
json.dump({k:{g:v for g,v in d.items()} for k,d in res.items()},open('res2.json','w'))
