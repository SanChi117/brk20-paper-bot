exec(open('pre3.py').read().split("T=[];X=[];Y=[]")[0])
T=[];X=[];Y=[];S=[]
for s in syms:
    if s in ('BTCUSDT','ETHUSDT'): continue
    r=panel(s)
    if r is None: continue
    T.append(r[0]); X.append(r[1]); Y.append(r[2]); S+= [s]*len(r[0])
T=np.concatenate(T); X=np.vstack(X); Y=np.concatenate(Y); S=np.array(S); TE=T>=TE0
ok=np.isfinite(X).all(1); T,X,Y,TE,S=T[ok],X[ok],Y[ok],TE[ok],S[ok]
from numpy.linalg import solve
mu=X[~TE].mean(0); sd=X[~TE].std(0); A=np.c_[np.ones(len(X)),np.clip((X-mu)/sd,-5,5)]; w=np.zeros(A.shape[1])
for it in range(50):
    p=1/(1+np.exp(-A[~TE]@w)); g=A[~TE].T@(p-Y[~TE]); Hs=(A[~TE]*(p*(1-p))[:,None]).T@A[~TE]+1e-3*np.eye(len(w)); w-=solve(Hs,g)
sc=A@w; thr=np.quantile(sc[~TE],0.995)
sig=sorted(zip(S[sc>=thr],T[sc>=thr]))
def sim(H,i,st,tp,trail,hold):
    e=H[i+1,1]; best=e; stp=e*(1-st)
    for k in range(i+1,min(len(H),i+1+hold)):
        o,h,l,c=H[k,1:5]
        if l<=stp: return min(o,stp)/e-1-COST
        if tp and h>=e*(1+tp): return max(o,e*(1+tp))/e-1-COST
        best=max(best,h)
        if trail and c<best*(1-trail): return c/e-1-COST
    return H[min(len(H)-1,i+hold),4]/e-1-COST
res=collections.defaultdict(lambda: collections.defaultdict(list)); last={}; Hc={}
for s,t in sig:
    if s in last and t-last[s]<48*HR: continue
    last[s]=t
    if s not in Hc: Hc[s]=L(s)['h1']
    H=Hc[s]; i=int(np.searchsorted(H[:,0],t))
    if i+73>=len(H) or H[i,0]!=t: continue
    g='проверка' if t>=TE0 else 'обучение'
    for nm,(st,tp,tr,ho) in {'S1 стоп10 тейк30 48ч':(0.10,0.30,None,48),'S2 стоп10 тейк50 48ч':(0.10,0.50,None,48),'S3 стоп15 трейл20 72ч':(0.15,None,0.20,72)}.items():
        res[nm][g].append((t,sim(H,i,st,tp,tr,ho)))
for nm in res:
    print(nm, '| обучение:', stats([p for _,p in res[nm]['обучение']]), '| проверка:', stats([p for _,p in res[nm]['проверка']]))
json.dump({k:{g:v for g,v in d.items()} for k,d in res.items()},open('res4.json','w'))
