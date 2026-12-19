from pathlib import Path
import numpy as np,pandas as pd
import matplotlib.pyplot as plt, matplotlib.dates as md
D=Path(__file__).resolve().parent
B=D.parents[2]/'research/analysis/fed-audit/build_prospective'
f=pd.read_csv(B/'p1_fills_flags.csv.gz')
f=f[f.eligible_5 & f.window_primary & f.p1_set.eq('core')]
o=pd.read_csv(B/'obs_primary.csv.gz')
o=o[o.cyc>=pd.Timestamp('2026-10-22T08:00:27Z').timestamp()]
g=o.groupby(['bucket','cyc','alpha'])[['gross','net_c1','net_c100']].max()
z=g.xs(0,level='alpha').rename(columns={'net_c1':'net_pm0_c1','net_c100':'net_pm0_c100'})
for c in (1,100):z[f'net_pm005_c{c}']=g.xs(.05,level='alpha')[f'net_c{c}']
assert len(f)==5249 and len(z)==18714
assert ((z.net_pm0_c100>.010000000001)==(z.net_pm005_c100>.010000000001)).all()
q=pd.concat({k:(100*m[z.columns]).quantile([.25,.5,.75,.90,.95,.99]).T for k,m in [('P1',f),('P2',z)]})
print(q.round(3));q.to_csv(D/'quantiles.csv')
grid=np.unique(pd.read_csv(B/'pairs_env5_lag1.csv.gz').cyc)
grid=grid[grid>=z.index.get_level_values('cyc').min()]
assert len(grid)==9359
def block(y,n,L):
    rng=np.random.default_rng(20261028)
    i=rng.integers(0,len(n),size=(10000,(len(n)+L-1)//L))
    j=i+L
    j[:,-1]-=i.shape[1]*L-len(n)
    def total(x):
        s=np.r_[0,np.cumsum(np.tile(x,2))]
        return (s[j]-s[i]).sum(axis=1)
    return np.quantile(100*total(y)/total(n),[.025,.975])
p=z.net_pm0_c100.unstack('bucket').reindex(grid)
print('episode rate',2*86400/(grid[-1]+30-grid[0]))
for l in (30,60,120):
    print(l,block((p>.010000000001).sum(axis=1),p.count(axis=1),l))
print('p1 gross',block(np.histogram(f.ts[f.gross>.010000000001],np.r_[grid[0]-33,grid,grid[-1]+30])[0],np.histogram(f.ts,np.r_[grid[0]-33,grid,grid[-1]+30])[0],60))
print(pd.read_csv(B/'p2_hit_list.csv').iloc[:26][['top_qty_k','top_qty_p']].min())
fig,axes=plt.subplots(3,1,figsize=(7,5.45),layout='constrained',height_ratios=(1,.85,1))
for ax,b,title in zip(axes,['hold','hold','hike25'],['Hold','Hold  /  25 October, UTC','Hike 25 bp']):
    d=z.loc[b].reindex(grid)*100
    zoom=ax==axes[1]
    if zoom:d=d.loc[1792900680-300:1792900680+1020]
    t=pd.to_datetime(d.index,unit='s',utc=True)
    ax.axhline(1,color='#b13320',ls='--',lw=.7)
    for k,col in [('gross','#777777'),('net_pm0_c100','#1f5fa8')]:
        ax.plot(t,d[k],color=col,lw=1 if zoom else .6,label='Gross' if k=='gross' else 'Net')
    hit=d.net_pm0_c100>1+1e-10
    ax.scatter(t[hit],d.net_pm0_c100[hit],color='#b13320',s=11,label='Net above 1 cent',zorder=4)
    ax.set_title(title,loc='left',fontsize=10)
    ax.set_ylabel('Cents',fontsize=9)
    ax.set_ylim((-2.5,2.5) if zoom else (-6,3))
    ax.xaxis.set_major_formatter(md.DateFormatter('%H:%M' if zoom else '%d %b'))
    ax.xaxis.set_major_locator(md.MinuteLocator(interval=4) if zoom else md.DayLocator())
    ax.tick_params(labelsize=8)
    ax.margins(x=.01)
    ax.spines[['top','right']].set_visible(False)
axes[0].legend(loc='lower left',fontsize=8,ncol=3,frameon=False)
fig.savefig(D.parents[1]/'article/figures/fedaudit_prospective_timeline.pdf')
