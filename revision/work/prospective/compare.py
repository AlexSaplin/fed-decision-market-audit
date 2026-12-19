from pathlib import Path
import pandas as pd, numpy as np
d=Path(__file__).resolve().parent
a=pd.read_csv(d/'books.csv.gz')
print(a.groupby(['venue','bucket']).size())
assert not a.duplicated(['venue','bucket','t']).any()
for b,legs in [('hold',['hold']),('any_cut',['cut25','cut50p']),('any_hike',['hike25','hike50p'])]:
    frames=[]
    for v in (['kalshi','polymarket','hyperliquid'] if b=='hold' else ['polymarket','hyperliquid']):
        names=[b] if v=='hyperliquid' else legs
        x=a[(a.venue==v)&a.bucket.isin(names)].groupby('t')
        m=x.agg({'bid':'sum','ask':'sum','req':'min','resp':'max'})
        frames.append(m[x.size()==len(names)].add_suffix('_'+v[0]))
    w=pd.concat(frames,axis=1).dropna()
    w=w[w.filter(like='resp').max(axis=1)-w.filter(like='req').min(axis=1)<=5]
    print(b,len(w))
    for v in ('kp' if b=='hold' else 'p'):
        def mid(k):return (w['bid_'+k]+w['ask_'+k])/2
        gap=100*(mid(v)-mid('h')).abs()
        gross=100*np.maximum(w.bid_h-w['ask_'+v],w['bid_'+v]-w.ask_h)
        print(v,gap.quantile([.5,.95]).values,(gross>1+1e-10).sum(),gross.max())
    if b=='hold':
        gap=100*(mid('k')-mid('p')).abs()
        gross=100*np.maximum(w.bid_k-w.ask_p,w.bid_p-w.ask_k)
        print('kp',gap.quantile([.5,.95]).values,(gross>1+1e-10).sum())
