exec(open('pre5.py').read().split("res=collections.defaultdict(lambda")[0])
def trade(H,k,stop,trail=0.15,hold=72,tp_part=None,tp_full=None,tight=None,be=None):
    e=H[k,1]; best=e; rem=1.0; got=0.0; st=stop
    for j in range(k,min(len(H),k+hold)):
        o,h,l,c=H[j,1:5]
        if l<=st: return got+rem*(min(o,st)/e-1)-COST
        if tp_full and h>=e*(1+tp_full): return got+rem*(max(o,e*(1+tp_full))/e-1)-COST
        if tp_part and rem==1.0 and h>=e*(1+tp_part[0]):
            px=max(o,e*(1+tp_part[0])); got+=tp_part[1]*(px/e-1); rem-=tp_part[1]
            if len(tp_part)>2 and tp_part[2]: st=max(st,e)
        if be and h>=e*(1+be): st=max(st,e)
        best=max(best,c)
        tr=tight[1] if tight and best>=e*(1+tight[0]) else trail
        if c<best*(1-tr): return got+rem*(c/e-1)-COST
    return got+rem*(H[min(len(H)-1,k+hold-1),4]/e-1)-COST
V={'База трейл 15%':{}, 'Ф1 50% на +30%':dict(tp_part=(0.30,0.5)), 'Ф2 тейк +50%':dict(tp_full=0.50),
   'Ф3 после +30% трейл 7%':dict(tight=(0.30,0.07)), 'Ф4 после +20% безубыток':dict(be=0.20),
   'Ф5 трейл 10%':dict(trail=0.10), 'Ф6 50% на +20% + безубыток':dict(tp_part=(0.20,0.5,True))}
res=collections.defaultdict(lambda: collections.defaultdict(list)); last={}; Hc={}; mfe=[]
for s,t in sig:
    if s in last and t-last[s]<48*HR: continue
    last[s]=t
    if s not in Hc: Hc[s]=L(s)['h1']
    H=Hc[s]; i=int(np.searchsorted(H[:,0],t))
    if i+125>=len(H) or H[i,0]!=t or i<72: continue
    g='проверка' if t>=TE0 else 'обучение'
    hi=H[i-71:i+1,2].max(); lo=H[i-71:i+1,3].min(); mid=(hi+lo)/2
    for k in range(i+1,i+49):
        c=H[k,4]
        if c<lo: break
        if c>hi:
            if H[k+1,1]<=mid: break
            for nm,kw in V.items(): res[nm][g].append(trade(H,k+1,mid,**kw))
            e=H[k+1,1]; mfe.append(H[k+1:k+73,2].max()/e-1)
            break
mfe=np.array(mfe); print('макс. рост после входа (72 ч): медиана %+.0f%%, доля сделок, где было ≥+20%%: %.0f%%, ≥+30%%: %.0f%%, ≥+50%%: %.0f%%'%(np.median(mfe)*100,(mfe>=.2).mean()*100,(mfe>=.3).mean()*100,(mfe>=.5).mean()*100))
for nm in V:
    print(f'{nm:28s} | обучение: {stats(res[nm]["обучение"])} | проверка: {stats(res[nm]["проверка"])}')
