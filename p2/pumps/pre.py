exec(open('analyze.py').read())
def crowdz(sym):
    p=f'{CD}/{sym}.npz'
    return np.load(p) if os.path.exists(p) else None
def feats(H,Z,i):
    """i — индекс часа замера; признаки только по данным до i включительно"""
    t=H[:,0]; c=H[:,4]; h=H[:,2]; l=H[:,3]; qv=H[:,5]
    if i<720 or t[i]-t[i-720]!=720*HR: return None
    f=dict(p7=c[i]/c[i-168]-1, vol3=qv[i-71:i+1].mean()/max(qv[i-719:i-71].mean(),1e-9),
           rng3=(h[i-71:i+1].max()-l[i-71:i+1].min())/max(h[i-719:i+1].max()-l[i-719:i+1].min(),1e-12))
    if Z is None: return f
    zt=Z['t']; m=Z['m']; j=np.searchsorted(zt,t[i],side='right')-1
    if j<720 or zt[j]<t[i]-2*HR: return f
    oi=m[:,0]
    def back(hh):
        k=np.searchsorted(zt,zt[j]-hh*HR); return oi[j]/oi[k]-1 if oi[k]>0 and zt[j]-zt[k]<=(hh+2)*HR else np.nan
    f.update(oi3=back(72), oi7=back(168), taker3=np.nanmean(m[j-71:j+1,4]),
             top3=np.nanmean(m[j-71:j+1,2])/np.nanmean(m[j-719:j+1,2]) - 1)
    fr=Z['f']; fi=np.searchsorted(fr[:,0],t[i],side='right')
    f['fund3']=fr[max(0,fi-9):fi,1].mean()*1e4 if fi>0 else np.nan
    f['oi_flat']=f['oi3']-abs(c[i]/c[i-72]-1) if f.get('oi3')==f.get('oi3') else np.nan
    return f
R=random.Random(4); pre=collections.defaultdict(list); rnd=collections.defaultdict(list)
for s in syms:
    if s in ('BTCUSDT','ETHUSDT'): continue
    z=L(s); H=z['h1']; Z=crowdz(s)
    for i in events(s,z,0.5):
        k=i-24
        if H[i,0]<TR0 or k<720: continue
        g='train' if H[i,0]<TE0 else 'test'
        f=feats(H,Z,k)
        if f: pre[g].append(f)
        j=R.randrange(720,len(H)-1); f2=feats(H,Z,j)
        if f2: rnd[g].append(f2)
keys=['p7','vol3','rng3','oi3','oi7','oi_flat','taker3','top3','fund3']
for g in ('train','test'):
    print(f'\n{g}: до пампа n={len(pre[g])}, случайные n={len(rnd[g])}')
    for k in keys:
        a=np.array([x.get(k,np.nan) for x in pre[g]],float); b=np.array([x.get(k,np.nan) for x in rnd[g]],float)
        print(f'  {k:8s} до пампа: медиана {np.nanmedian(a):+8.3f} [{np.nanquantile(a,.25):+.3f}..{np.nanquantile(a,.75):+.3f}]  '
              f'обычно: {np.nanmedian(b):+8.3f} [{np.nanquantile(b,.25):+.3f}..{np.nanquantile(b,.75):+.3f}]  (данных {np.isfinite(a).mean()*100:.0f}%)')
