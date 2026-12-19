from pathlib import Path
import pandas as pd
import numpy as np
D=Path(__file__).resolve().parent
a=pd.read_csv(D/'tops.csv.gz')
print(a.groupby(['venue','bucket'])[['bid','ask']].count())
a['lag']=a.resp-a.stamp
print(a.groupby('venue').lag.quantile([0,.01,.5,.95,1]))
print('negative lag',a[a.lag<0].groupby('venue').size())
a=a[(a.req>=a.t*1000)&(a.req<=a.resp)&(a.resp<1000*(a.t+np.where(a.t>=pd.Timestamp('2026-10-28T16:00Z').timestamp(),30,60)))&((a.venue=='k')|a.lag.between(-1000,60000))]
frames=[]
for b,legs in [('hold',['hold']),('any_cut',['cut25','cut50p']),('any_hike',['hike25','hike50p'])]:
    group=[]
    for v in 'kph':
        names=[b] if v=='h' else legs
        g=a[(a.venue==v)&a.bucket.isin(names)].groupby('t')
        f=g[['bid','ask']].sum(min_count=len(names))
        f['req']=g.req.min()
        f['resp']=g.resp.max()
        group.append(f.add_suffix('_'+v))
    w=pd.concat(group,axis=1,join='inner')
    w['env']=w.filter(like='resp').max(axis=1)-w.filter(like='req').min(axis=1)
    w=w[w.env<=5000].copy()
    print(b,len(w))
    for side in ['bid','ask']:
        sub=100*w.filter(like=side).dropna()
        print(side,len(sub))
        if sub.empty:continue
        print('medians',sub.median().values)
        print('absolute median gaps',[np.median(abs(sub[side+'_'+u]-sub[side+'_'+v])) for u,v in ['kp','kh','ph']])
        print('dispersion',(sub.max(axis=1)-sub.min(axis=1)).quantile([.50,.95]).values)
    frames.append(w.filter(regex='ask|bid|env').assign(bucket=b))
x=pd.concat(frames).reset_index().set_index(['t','bucket']).sort_index()
x.to_csv(D/'paired.csv.gz',float_format='%.7f')
wide=x.unstack('bucket')
print('same ticks with nine asks',wide[['ask_k','ask_p','ask_h']].dropna().shape)
# All 13 requests/records for the nine asks must fit one common 5 s window.
g=a.groupby('t')
keep=(g.size()==13)&(g.ask.count()==13)&(g.resp.max()-g.req.min()<=5000)
ticks=keep[keep].index
assert ticks.isin(wide.index).all()
asks=wide.loc[ticks,['ask_k','ask_p','ask_h']]*100
assert asks.notna().all().all()
print('joint',len(asks))
for b in ['hold','any_cut','any_hike']:
    s=asks.xs(b,axis=1,level=1)
    print(b,s.median().values,(s.max(axis=1)-s.min(axis=1)).quantile([.50,.95]).values)
h=a[a.bucket=='hold'].pivot(index='t',columns='venue',values='req')
print('PM/K request-start separation at joint ticks (ms)',(h.loc[ticks,'k']-h.loc[ticks,'p']).abs().quantile([.50,.95,1]).values)
asks.to_csv(D/'joint_cents.csv.gz',float_format='%.7f')
