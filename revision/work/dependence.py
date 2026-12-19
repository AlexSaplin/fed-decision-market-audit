"""Newey-West standard errors for ratios of pooled counts on the scheduled grid."""
from pathlib import Path
import pandas as pd,numpy as np
B=Path('research/analysis/fed-audit/build_prospective')
grid=np.unique(pd.read_csv(B/'pairs_env5_lag1.csv.gz').cyc)
start=pd.Timestamp('2026-10-22T08:00:27Z').timestamp()
end=pd.Timestamp('2026-10-28T18:00Z').timestamp()
grid=grid[(grid>=start)&(grid<end)]
assert len(grid)==9359 and grid[0]==start+33 and grid[-1]+30==end
f=pd.read_csv(B/'p1_fills_flags.csv.gz')
f=f[f.window_primary&f.eligible_5&(f.p1_set=='core')]
o=pd.read_csv(B/'obs_primary.csv.gz')
g=o[o.cyc.isin(grid)].groupby(['cyc','bucket','alpha'])[['net_c100','net_c1','gross']].max()
rows=[]
def nw(test,y,n):
 r=y.sum()/n.sum()
 u=y-r*n
 for L in (29,59,119):
  var=u@u+2*sum((1-h/(L+1))*(np.sum(u[h:]*u[:-h])) for h in range(1,L+1))
  assert np.isclose(var,(np.convolve(u,np.ones(L+1))**2).sum()/(L+1))
  rows.append([test,len(n),int(y.sum()),int(n.sum()),L,100*r,100*np.sqrt(var)/n.sum() if y.sum() else None])
for c in ['gross','net_pm0_c100','net_pm005_c100','net_pm0_c1','net_pm005_c1']:
 hist=lambda x:np.histogram(x,np.r_[start,grid,end])[0]
 nw('P1 '+c,hist(f.ts[f[c]>.010000000001]),hist(f.ts))
for a in [0,.05]:
 for c in ['gross','net_c100','net_c1']:
  if a and c=='gross':continue
  z=g.xs(a,level='alpha')[c].unstack('bucket').reindex(grid)
  nw('P2 '+c+' alpha='+str(a),(z>.010000000001).sum(axis=1).to_numpy(),z.count(axis=1).to_numpy())
out=pd.DataFrame(rows,columns=['test','intervals','hits','n','lags','rate_percent','HAC_SE_pp'])
out.to_csv('revision/supplement/HAC.csv',index=False,float_format='%.8f',na_rep='NA')
print(out[out.lags==59].to_string(index=False))
