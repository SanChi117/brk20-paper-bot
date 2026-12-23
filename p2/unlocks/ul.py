import json, gzip, numpy as np, random, datetime, collections
D=json.loads(gzip.decompress(open('/home/claude/ul/d2/detail.json.gz','rb').read()))
PX=json.loads(gzip.decompress(open('/home/claude/ul/d2/px.json.gz','rb').read()))
DAY=86400
CUT=datetime.datetime(2025,7,1,tzinfo=datetime.timezone.utc).timestamp(); START=datetime.datetime(2024,6,1,tzinfo=datetime.timezone.utc).timestamp()
COST=0.002
def circ_series(d):
    tot=collections.defaultdict(float)
    for sec in d['documentedData']['data']:
        for p in sec['data']: tot[int(p['timestamp'])//DAY*DAY]+=float(p.get('unlocked') or 0)
    T=np.array(sorted(tot)); V=np.array([tot[t] for t in T]); return T,V
INS=('insiders','privateSale')
events=[]
for k,pxd in PX.items():
    d=D.get(k); rows=np.array(pxd['rows'],float)
    if d is None or len(rows)<60: continue
    T,V=circ_series(d)
    if not len(T): continue
    ev=[e for e in (d['metadata'].get('events') or []) if e.get('unlockType')=='cliff' and START<=float(e['timestamp'])<=datetime.datetime(2026,12,20).timestamp()]
    byday=collections.defaultdict(lambda:[0.0,False])
    for e in ev:
        day=int(float(e['timestamp']))//DAY*DAY; byday[day][0]+=sum(float(x or 0) for x in e['noOfTokens']); byday[day][1]|=e.get('category') in INS
    last=-1e18
    for day in sorted(byday):
        if day-last<3*DAY: continue
        i=np.searchsorted(T,day-DAY,side='right')-1
        if i<0 or V[i]<=0: continue
        share=byday[day][0]/V[i]
        first_px=rows[0,0]/1000
        if day-first_px<30*DAY: continue
        events.append((k,pxd['sym'],day,share,byday[day][1])); last=day
print('событий (cliff, с фьючерсом):',len(events),' из них ≥1%:',sum(e[3]>=0.01 for e in events))
def trade(rows,d_in,d_out):
    t=rows[:,0]/1000
    i=np.searchsorted(t,d_in); j=np.searchsorted(t,d_out)
    if i>=len(t) or j>=len(t) or t[i]!=d_in or j<=i: return None
    e=rows[i,0+1-1+0] if False else rows[i,1]
    st=e*1.25
    for k in range(i,j):
        if rows[k,2]>=st: return -(st/e-1)-COST
    return -(rows[j,1]/e-1)-COST
def stats(x):
    x=np.array([v for v in x if v is not None])
    if not len(x): return 'n 0'
    pf=x[x>0].sum()/-x[x<0].sum() if (x<0).any() else np.inf
    return f'n {len(x):3d} ср {x.mean()*100:+6.2f}% медиана {np.median(x)*100:+6.2f}% PF {pf:5.2f} WR {(x>0).mean()*100:3.0f}%'
R=random.Random(5)
W={'U1 D−7…D+1':(-7,1),'U2 D−2…D+2':(-2,2),'U3 D…D+3':(0,3)}
for thr in (0.005,0.01,0.02,0.05):
    for nm,(a,b) in W.items():
        res=collections.defaultdict(list)
        for k,sym,day,share,ins in events:
            if share<thr: continue
            rows=np.array(PX[k]['rows'],float); g='обучение' if day<CUT else 'проверка'
            r=trade(rows,day+a*DAY,day+b*DAY); res[g].append(r)
            if ins: res[g+'_ins'].append(r)
            t=rows[:,0]/1000; rd=float(R.choice(t[(t>START)&(t<t[-1]-(b-a+2)*DAY)])) if ((t>START)&(t<t[-1]-(b-a+2)*DAY)).any() else None
            if rd: res[g+'_ctl'].append(trade(rows,rd,rd+(b-a)*DAY))
        print(f'разлок ≥{thr*100:.1f}% {nm:12s} | обуч.: {stats(res["обучение"])} | пров.: {stats(res["проверка"])} | контроль о/п: {stats(res["обучение_ctl"])} / {stats(res["проверка_ctl"])} | инсайдеры о/п: {stats(res["обучение_ins"])} / {stats(res["проверка_ins"])}')
print('\n--- устойчивость: U1 ≥5% ---')
res=[]; bycoin=collections.Counter(); byq=collections.defaultdict(list)
for k,sym,day,share,ins in events:
    if share<0.05: continue
    rows=np.array(PX[k]['rows'],float); r=trade(rows,day-7*DAY,day+DAY)
    if r is None: continue
    res.append((sym,day,r)); bycoin[sym]+=1
    d=datetime.datetime.utcfromtimestamp(day); byq[f'{d.year}Q{(d.month-1)//3+1}'].append(r)
print('монет:',len(bycoin),' топ по числу событий:',bycoin.most_common(8))
print('по кварталам:',' '.join(f'{q}:{np.mean(v)*100:+.1f}%({len(v)})' for q,v in sorted(byq.items())))
x=np.array([r for *_,r in res]); top=set(s for s,_ in bycoin.most_common(5))
xx=np.array([r for s,_,r in res if s not in top])
print(f'без 5 самых частых монет: n {len(xx)} ср {xx.mean()*100:+.2f}% PF {xx[xx>0].sum()/-xx[xx<0].sum():.2f}')
srt=np.sort(x)[::-1]; print(f'без 10 лучших сделок: ср {srt[10:].mean()*100:+.2f}%')
