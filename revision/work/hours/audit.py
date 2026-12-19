from pathlib import Path
import pandas as pd, numpy as np
from itertools import product
here=Path(__file__).resolve().parent
build=here.parents[2]/'research/analysis/fed-audit/build'
figs=here.parents[1]/'article/figures'
def read(file):return pd.read_csv(build/file)
may='2025-05-07'
key=['meeting','bucket','hour_end']
raw=read('r1_hourly_original.csv.gz')
o=raw[raw.completed&raw.eligible].set_index(key)
m=read('r1_hourly_membership.csv.gz').set_index(key)
def hit(gap):return gap.abs().gt(.03+1e-12).astype(int)
def get(c):
 g=m[m.convention.eq(c)].copy()
 g['y']=hit(g.gap)
 g['early']=g.window.eq('8-30').astype(int)
 return g
r=get('original');a=get('any_60')
cs=r.index.intersection(a.index)
df=a.loc[cs].join(o[['k_trades','pm_fills','pm_fallback']])
df['reg']=r.loc[cs].y
df['hist60']=~df.pm_fallback & r.loc[cs].pm_age_s.le(60)
f=read('r1_hourly_candidates.csv.gz').set_index(key)
f=f[f.convention.eq('fills')].loc[cs]
df['fill60']=f.eligible & f.pm_age_s.le(60)
df['fill']=hit(f.gap)
def paired(g,l,h):
 d=(g[h]-g[l]).groupby(level=0).sum()
 d=d[d!=0].to_numpy()
 print(l,h,len(g),g[l].sum(),g[h].sum(),'discord',sum(g[h]>g[l]),sum(g[h]<g[l]),'net',d,'p',np.mean([abs(np.dot(s,d))>=abs(d.sum()) for s in product([-1,1],repeat=len(d))]))
for w,g in df.groupby('window'):
 print(w,'hist',g.hist60.sum(),'fills',g.fill60.sum(),'fallback',g.pm_fallback.sum())
 paired(g,'reg','y')
 paired(g[g.hist60&g.fill60],'reg','fill')
 print(g[g.reg.ne(g.y)].groupby(['meeting','fill60','hist60'])[['reg','y','fill']].sum())
def boot(g,name):
 idx=g.index.get_level_values(0).unique()
 weights=np.random.default_rng(20261218).multinomial(len(idx),np.ones(len(idx))/len(idx),50000)
 def rate(z):
  t=z.groupby(level=0).y.agg(['sum','size']).reindex(idx,fill_value=0).to_numpy()
  u,v=(weights@t).T
  return u/v,t[:,0].sum()/t[:,1].sum()
 with np.errstate(invalid='ignore',divide='ignore'):
  e,x=rate(g[g.early==1]);l,y=rate(g[g.early==0])
  ratio=e/l
  print(name,len(idx),np.round([x/y,*np.nanquantile(ratio,[.025,.975],method='inverted_cdf'),100*(x-y),*np.nanquantile(100*(e-l),[.025,.975],method='inverted_cdf'),np.isnan(ratio).mean()*100,np.isinf(ratio).mean()*100],6))
for c in ['original','any_60','balanced_60','any_300','fills_300','low_60','middle_60','high_60','price_range_60','balanced_300','low_300','middle_300','high_300','price_range_300']:
 boot(get(c),c)
for g in [r,a]:
 boot(g.loc[cs],'cs')
 boot(g.drop(may),'omit')
 print(g.drop(may).groupby('early').y.agg(['sum','size']))
def lpm(g,dep,cols):
 g=g.reset_index()
 X=pd.get_dummies(g[['meeting','bucket']].assign(price=pd.cut(g.k_mid,[0,.2,.8,1],right=False)),drop_first=True,dtype=float)
 X['one']=1
 for c in cols:X[c]=g[c]
 X=X.to_numpy(dtype=float);Y=g[dep].to_numpy()*100
 assert np.linalg.matrix_rank(X)==X.shape[1]
 b=np.linalg.lstsq(X,Y,rcond=None)[0]
 scores=pd.DataFrame(X*(Y-X@b)[:,None]).groupby(g.meeting).sum().to_numpy()
 n=len(scores)
 se=np.linalg.norm(scores@np.linalg.pinv(X.T@X),axis=0)*np.sqrt(n/(n-1)*(len(X)-1)/(len(X)-X.shape[1]))
 print(dep,len(g),n,b[-len(cols):],se[-len(cols):])
for g in [df,df.drop(may)]:
 g=g.assign(k=np.log1p(g.k_trades),p=np.log1p(g.pm_fills))
 for dep in ['reg','y']:lpm(g,dep,['early','k','p'])
early=r[r.early==1].join(o[['k_trades','pm_fills','k_bid','k_ask']])
early['K']=np.digitize(early.k_trades,[6,18],right=True)
early['P']=np.digitize(early.pm_fills,[11,30],right=True)
for g in [early,early.drop(may)]:
 print(g.groupby(['K','P']).y.agg(['sum','size','mean']))
 g=g.assign(k=g.K.eq(2),p=g.P.eq(0),inter=g.K.eq(2)&g.P.eq(0))
 lpm(g,'y',['k','p','inter'])
z=early.loc[may].reset_index()
z['date']=pd.to_datetime(z.hour_end,unit='s').dt.date
z['spread']=z.k_ask-z.k_bid
print(z.groupby('bucket').agg({'y':['sum','size'],'gap':['mean','min','max'],'spread':'median','k_trades':'median','pm_fills':'median'}).to_string())
print(z.groupby('date').y.sum())
print(a.loc[may].groupby('window').y.agg(['sum','size']))
ff=read('fills/'+may+'.csv.gz');ff=ff[ff.eligible_5].copy();ff['pos']=ff.net_pm0_c100.gt(.01+1e-12)
print(ff.groupby(['bucket','yes_side']).pos.agg(['sum','size']),pd.to_datetime(ff.ts,unit='s').agg(['min','max']))
print(ff[ff.pos].groupby('k_ts').size().describe())
kh=read('k_candles_1h.csv.gz').set_index(['ticker','ts'])
km=read('k_markets.csv').set_index('ticker')
mt=read('matching.csv')
for (meeting,b),g in raw[raw.meeting.isin(['2025-01-29','2025-03-19','2026-10-28'])].groupby(['meeting','bucket']):
 tks=mt[(mt.meeting==meeting)&(mt.bucket==b)].kalshi_tickers.iloc[0].split(';')
 q=[kh.loc[t].reindex(g.hour_end) for t in tks]
 print(meeting,b,len(tks),sum(~g.has_k),sum(g.hour_end<=km.loc[tks].open_ts.max()),sum(np.logical_or.reduce([s.meeting.isna() for s in q])),sum(~g.has_k&g.k_trades.eq(0)),sum(~g.has_pm),sum(~g.has_pm&g.pm_fills.eq(0)))
c=read('r1_hourly_components.csv.gz').set_index(key)
print(c[c.convention=='any'].loc[df[(df.reg!=df.y)&(df.early==0)].index][['kind','age_s','price']])
print(f.loc[df[(df.reg!=df.y)&(df.early==0)].index][['pm_age_s','pm_price','pm_band']])
print(raw[~raw.has_pm].groupby(['meeting','bucket']).size())
print('log contribution',np.log(1.6)/(np.log(1.6)+np.log(127/120)))
print('rank diagnostic')
print(df.groupby(['meeting','early']).size().unstack())
print('may pct',z[z.y==1].groupby('bucket').gap.agg(['min','max',lambda s:(s>0).sum()]))
print('may action')
print(z.groupby('date').y.sum().nlargest(8))
print('missing late PM',raw[~raw.has_pm].groupby('meeting').pm_fills.describe())
kt=pd.read_csv(build/'k_trades.csv.gz',usecols=['ticker','ts'])
kt['end']=kt.ts//3600*3600+3600
traded=kt.groupby('ticker').end.unique()
for meeting,u in raw.groupby('meeting'):
 missing=no_trade=partial=0
 for b,g in u.groupby('bucket'):
  tks=mt[(mt.meeting==meeting)&(mt.bucket==b)].kalshi_tickers.iloc[0].split(';')
  q=[kh.loc[t].reindex(g.hour_end) for t in tks]
  absent=np.array([s.meeting.isna() for s in q])
  active=np.array([g.hour_end.isin(traded.get(t,[])) for t in tks])
  missing+=absent.any(axis=0).sum()
  no_trade+=(absent.any(axis=0)&~(absent&active).any(axis=0)).sum()
  partial+=sum(~g.has_k)-absent.any(axis=0).sum()
 print(meeting,missing,no_trade,partial)
