import json,gzip,glob,numpy as np,collections
from datetime import datetime,timezone
HR=3600000; COST=0.003
TR0=datetime(2024,12,1,tzinfo=timezone.utc).timestamp()*1000; TE0=datetime(2025,12,1,tzinfo=timezone.utc).timestamp()*1000
D={}
for p in glob.glob('d/hx*.json.gz'): D.update(json.loads(gzip.decompress(open(p,'rb').read())))
BTC=D.pop('_BTC'); USDT=D.pop('_USDT',[])
print('монет',len(D),'покрытие признаков (медиана) %.2f'%np.median([v['cover'] for v in D.values()]))
def trade(H,k,stop,trail=0.15,hold=72,tight=(0.30,0.07)):
    e=H[k,0]; best=e
    for j in range(k,min(len(H),k+hold)):
        o,h,l,c=H[j]
        if l<=stop: return min(o,stop)/e-1-COST
        best=max(best,c); tr=tight[1] if best>=e*(1+tight[0]) else trail
        if c<best*(1-tr): return c/e-1-COST
    return H[min(len(H)-1,k+hold-1),3]/e-1-COST
def stats(x):
    x=np.array(x)
    if len(x)<3: return f'n {len(x)}'
    pf=x[x>0].sum()/-x[x<0].sum() if (x<0).any() else np.inf
    return f'n {len(x):3d} ср {x.mean()*100:+5.2f}% PF {pf:4.2f} сумма {x.sum()*100:+6.0f}%'
def run(every):
    out=collections.defaultdict(list); tr=[]
    for s,v in D.items():
        if not v['hits']: continue
        H=np.array(v['H'],float); t0=v['t0']; last=-1e18
        for t in v['hits']:
            if t<TR0 or (t//HR)%every: continue
            if t-last<48*HR: continue
            last=t; i=(t-t0)//HR
            if i<72 or i+125>=len(H): continue
            hi=H[i-71:i+1,1].max(); lo=H[i-71:i+1,2].min(); mid=(hi+lo)/2
            for k in range(i+1,i+49):
                c=H[k,3]
                if c<lo: break
                if c>hi:
                    if H[k+1,0]<=mid: break
                    r=trade(H,k+1,mid); g='пров' if t>=TE0 else 'обуч'
                    out[g].append(r); tr.append((t0+(k+1)*HR,r,g)); break
    return out,tr
R={}
for nm,ev in (('База 6 ч',6),('Ч1 каждый час',1)):
    o,tr=run(ev); R[nm]=tr
    print(f'{nm:14s} | обучение: {stats(o["обуч"])} | проверка: {stats(o["пров"])}')
# B. USDT
u=sorted((d*1000,x) for d,x in USDT if x)
ud={int(d//86400000):x for d,x in u}
days=sorted(ud); dd={d:ud[d]-ud[d-1] for d in days if d-1 in ud}
bt=BTC['dc']; bt={int(k):v for k,v in bt.items()}
alt={s:{int(k):x for k,x in v['dc'].items()} for s,v in D.items()}
def fwd(dc,d,n):
    a=dc.get(d); b=dc.get(d+n)
    return b/a-1 if a and b else None
P1=(datetime(2024,12,1,tzinfo=timezone.utc).timestamp()//86400,datetime(2025,7,1,tzinfo=timezone.utc).timestamp()//86400,datetime(2026,12,20,tzinfo=timezone.utc).timestamp()//86400)
for thr in (1e9,5e8):
    for n in (1,3):
        line=[]
        for a,b in ((P1[0],P1[1]),(P1[1],P1[2])):
            ev=[];ot=[];bev=[];bot=[]
            for d in range(int(a),int(b)):
                if d not in dd: continue
                # событие видно по итогам дня d → вход на закрытии дня d (дневные закрытия = открытие d+1)
                xs=[r for r in (fwd(c,d,n) for c in alt.values()) if r is not None and abs(r)<1]
                if len(xs)<30: continue
                m=np.mean(xs); bb=fwd(bt,d,n)
                (ev if dd[d]>=thr else ot).append(m)
                if bb is not None: (bev if dd[d]>=thr else bot).append(bb)
            line.append(f'событий {len(ev):3d}: альты {np.mean(ev)*100:+.2f}% vs {np.mean(ot)*100:+.2f}%, BTC {np.mean(bev)*100:+.2f}% vs {np.mean(bot)*100:+.2f}%')
        print(f'USDT ≥{thr/1e9:.1f} млрд, {n} д |', ' || '.join(line))
evd={d for d in dd if dd[d]>=1e9}
for g in ('обуч','пров'):
    a=[r for t,r,gg in R['База 6 ч'] if gg==g and any((t//86400000-k-1) in evd for k in range(3))]
    b=[r for t,r,gg in R['База 6 ч'] if gg==g and not any((t//86400000-k-1) in evd for k in range(3))]
    print('слот 11',g,'после выпуска:',stats(a),'| остальные:',stats(b))
