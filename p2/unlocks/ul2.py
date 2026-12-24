exec(open('/home/claude/ul/ul.py').read().split("def trade(")[0])
def long_trade(rows,d_in,d_out):
    t=rows[:,0]/1000; i=np.searchsorted(t,d_in); j=np.searchsorted(t,d_out)
    if i>=len(t) or j>=len(t) or t[i]!=d_in or j<=i: return None
    e=rows[i,1]; st=e*0.75
    for k in range(i,j):
        if rows[k,3]<=st: return st/e-1-COST
    return rows[j,1]/e-1-COST
def openpx(rows,d):
    t=rows[:,0]/1000; i=np.searchsorted(t,d)
    return rows[i,1] if i<len(t) and t[i]==d else None
def stats(x):
    x=np.array([v for v in x if v is not None])
    if not len(x): return 'n 0'
    pf=x[x>0].sum()/-x[x<0].sum() if (x<0).any() else np.inf
    return f'n {len(x):3d} ср {x.mean()*100:+6.2f}% медиана {np.median(x)*100:+6.2f}% PF {pf:5.2f} WR {(x>0).mean()*100:3.0f}%'
R=random.Random(7)
for thr in (0.05,0.02):
    for drop in (None,0.10,0.20):
        for nm,hold in (('R1 D+1…D+4',3),('R2 D+1…D+8',7)):
            if drop is None and hold==3: continue
            res=collections.defaultdict(list)
            for k,sym,day,share,ins in events:
                if share<thr: continue
                rows=np.array(PX[k]['rows'],float); a=openpx(rows,day-7*DAY); b=openpx(rows,day+DAY)
                if a is None or b is None: continue
                if drop is not None and b/a-1>-drop: continue
                g='обучение' if day<CUT else 'проверка'
                res[g].append(long_trade(rows,day+DAY,day+(1+hold)*DAY))
                t=rows[:,0]/1000; ok=(t>START)&(t<t[-1]-(hold+2)*DAY)
                if ok.any():
                    rd=float(R.choice(t[ok])); res[g+'_ctl'].append(long_trade(rows,rd,rd+hold*DAY))
            lab='без условия' if drop is None else f'упала ≥{drop*100:.0f}%'
            print(f'разлок ≥{thr*100:.0f}% {lab:12s} {nm} | обуч.: {stats(res["обучение"])} | пров.: {stats(res["проверка"])} | контроль о/п: {stats(res["обучение_ctl"])} / {stats(res["проверка_ctl"])}')
