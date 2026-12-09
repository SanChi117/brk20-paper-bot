exec(open('analyze.py').read())
R=random.Random(1)
for T in (0.3,0.5,1.0):
    ev=collections.defaultdict(list); ctl=collections.defaultdict(list)
    for s in syms:
        if s in ('BTCUSDT','ETHUSDT'): continue
        z=L(s); H=z['h1']
        for i in events(s,z,T):
            if H[i,0]<TR0: continue
            g='train' if H[i,0]<TE0 else 'test'; ev[g].append(fwd(H,i))
            j=R.randrange(24,len(H)-170); ctl[g].append(fwd(H,j))
    print(f'\n=== Памп ≥ +{T*100:.0f}% за 24 ч ===')
    for g in ('train','test'):
        E=ev[g]; C=ctl[g]
        if not E: continue
        line=' '.join(f"{k}:{np.nanmedian([e[k] for e in E])*100:+.1f}%" for k in ('1h','4h','12h','24h','3d','7d'))
        cl=' '.join(f"{k}:{np.nanmedian([e[k] for e in C])*100:+.1f}%" for k in ('24h','7d'))
        print(f'{g:5s} n={len(E):4d} медианы после события: {line} | MFE {np.nanmedian([e["mfe"] for e in E])*100:+.0f}% MAE {np.nanmedian([e["mae"] for e in E])*100:+.0f}% | доля упавших за 7д {np.nanmean([e["7d"]<0 for e in E])*100:.0f}% | случайные: {cl}')
        print(f'      средние: 24h {np.nanmean([e["24h"] for e in E])*100:+.1f}%  7d {np.nanmean([e["7d"] for e in E])*100:+.1f}%   (среднее тянут хвосты)')
