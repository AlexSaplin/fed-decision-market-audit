from pathlib import Path
import pandas as pd, numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
here=Path(__file__).resolve().parent
build=here.parents[2]/'research/analysis/fed-audit/build'
figs=here.parents[1]/'article/figures'
def read(file):return pd.read_csv(build/file)
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
mt=read('matching.csv')
T=mt.groupby('meeting').decision_ts.first()
m=read('r1_hourly_membership.csv.gz')
m['days']=np.maximum(0,np.ceil((m.meeting.map(T)-m.hour_end)/86400)-1)+.5
m['y']=m.gap.abs().gt(.03+1e-12)*100
fig,axs=plt.subplots(2,2,figsize=(8.2,4.4),sharex=True,sharey='row',height_ratios=[2,1])
for i,title in enumerate(['All completed meetings','Excluding May 2025']):
 axs[0,i].set_title(title,fontsize=11)
 for c,color,marker,label in [('original','#1d5680','o','Registered'),('any_60','#bf4815','s','Aligned (60 s)')]:
  g=m[(m.convention==c)&((m.meeting!='2025-05-07')|(i==0))].groupby('days').y.agg(['mean','size'])
  for ax,col in zip(axs[:,i],['mean','size']):
   ax.plot(g.index,g[col],color=color,marker=marker,ms=3,lw=1.2,label=label)
 for ax in axs[:,i]:
  ax.axvline(7,color='0.35',ls='--',lw=.9)
  ax.grid(axis='y',alpha=.22)
  ax.set_xlim(30,0)
  ax.set_ylim(bottom=-.3 if ax==axs[0,i] else 0)
 axs[1,i].set_xlabel('Days before decision')
axs[0,0].set_ylabel('Above 3 cents (%)')
axs[1,0].set_ylabel('Eligible hours')
axs[0,1].legend(frameon=False)
fig.tight_layout()
fig.savefig(figs/'fedaudit_horizon.pdf')
plt.close(fig)
SELECTED=['2025-05-07','2025-09-17','2026-07-29']

def quote_grid(k,start,end):
    # Empty intervals become NaN; step lines cannot bridge missing minutes.
    return k.set_index('ts')[['bid','ask']].reindex(np.arange(start,end+1,60)).rename_axis('ts').reset_index()

def main():
    meta=read('matching.csv');km=read('k_candles_1m.csv.gz');records=[]
    fig,axs=plt.subplots(len(SELECTED),3,figsize=(12,9),gridspec_kw={'width_ratios':[1.6,1.3,1]})
    colors={'hold':'#007c91','cut25':'#c05621','cut50p':'#783f9b'}
    for i,d in enumerate(SELECTED):
        f=read(f'fills/{d}.csv.gz');T=int(meta[meta.meeting==d].decision_ts.iloc[0])
        ax,margin,age=axs[i]
        for b,color in colors.items():
            p=meta[(meta.meeting==d)&(meta.bucket==b)].iloc[0]
            z=f[f.bucket.eq(b)];eligible=z[z.eligible_5.astype(bool)]
            k=km[(km.ticker==p.kalshi_tickers)&km.ts.between(T-7*86400,T)].sort_values('ts')
            q=quote_grid(k,T-7*86400,T)
            for side,marker in [('BUY','^'),('SELL','v')]:
                zz=z[z.yes_side.eq(side)];ee=eligible[eligible.yes_side.eq(side)]
                ax.scatter((T-zz.ts)/86400,zz.yes_price,s=2,c='#aaaaaa',marker=marker,alpha=.15,linewidths=0,rasterized=True)
                ax.scatter((T-ee.ts)/86400,ee.yes_price,s=6,c=color,marker=marker,alpha=.65,linewidths=0,rasterized=True)
                margin.scatter((T-ee.ts)/86400,100*ee.net_pm0_c100,s=5,c=color,marker=marker,alpha=.45,linewidths=0,rasterized=True)
            ax.plot((T-q.ts)/86400,q.bid,color=color,lw=.65,drawstyle='steps-post')
            ax.plot((T-q.ts)/86400,q.ask,color=color,lw=.65,ls='--',drawstyle='steps-post')
            age.scatter((T-z.ts)/86400,z.k_age_min,s=2,color=color,alpha=.2,linewidths=0,rasterized=True)
            records.append(dict(meeting=d,bucket=b,plotted_fills=len(z),eligible_5=len(eligible),margin_points=len(eligible),plotted_candles=len(k),missing_minutes=int(q.bid.isna().sum()),quote_breaks=int(k.ts.diff().gt(60).sum())))
        ax.set_title(f'{d} · eligible n={int(f.eligible_5.sum()):,}',fontsize=10)
        ax.set_ylim(-.02,1.02);ax.set_ylabel('YES-equivalent price ($)',fontsize=9)
        margin.set_title('Net margin (cents)',fontsize=10);margin.set_ylabel('Cents per $1 payoff',fontsize=9)
        margin.axhline(0,color='black',lw=.8);margin.axhline(1,color='#666666',lw=.6,ls=':')
        age.set_title('Prior candle age',fontsize=10);age.set_yscale('symlog',linthresh=1);age.set_ylabel('Minutes',fontsize=9)
        for threshold in [1,5,15]:age.axhline(threshold,color='#666666',lw=.5,ls='--')
        for a in [ax,margin,age]:a.set_xlim(7,0);a.grid(alpha=.15);a.tick_params(labelsize=8);a.set_xlabel('Days before decision',fontsize=9)
    handles=[Line2D([0],[0],color=colors[b],label=b) for b in colors]
    handles += [Line2D([0],[0],color='black',lw=.7,label='Kalshi bid'),Line2D([0],[0],color='black',ls='--',lw=.7,label='Kalshi ask'),Line2D([0],[0],color='black',marker='^',ls='',label='Eligible BUY'),Line2D([0],[0],color='black',marker='v',ls='',label='Eligible SELL'),Line2D([0],[0],color='#aaaaaa',marker='.',ls='',label='Other archived fills')]
    fig.legend(handles=handles,loc='lower center',ncol=4,fontsize=8,frameon=False)
    fig.tight_layout(rect=[0,.065,1,1])
    axs[0,1].set_xlim(7,5)
    axs[0,1].set_xticks([7,6.5,6,5.5,5])
    axs[0,1].set_title('Net margin (cents), days 5–7',fontsize=10)
    fig.savefig(figs/'fedaudit_timelines.pdf',dpi=250)
    print(pd.DataFrame(records).to_string(index=False))
main()
