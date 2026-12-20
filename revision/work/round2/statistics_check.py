"""Price-source, meeting and CR2 checks on saved extracts."""
from itertools import product
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import t

build = Path(__file__).resolve().parents[3]/'research/analysis/fed-audit/build'
key = ['meeting','bucket','hour_end']
may = '2025-05-07'
def load(name):
    return pd.read_csv(build / f'r1_hourly_{name}.csv.gz').set_index(key)
def hit(x):
    return x.abs().gt(.03+1e-12).astype(int)

o = load('original')
o = o[o.completed & o.eligible].copy()
o['reg'] = hit(o.gap)
m = load('membership')
a = m[m.convention=='any_60'].copy()
a['aligned'] = hit(a.gap)
c = load('components')
c = c[c.convention=='any'].kind.eq('fill').groupby(level=key).agg(['sum','size'])
a['source'] = np.select([c.loc[a.index,'sum']==0,c.loc[a.index,'sum']==c.loc[a.index,'size']],['history','fills'],'mixed')
assert a.groupby('window').size().tolist()==[2305,3435]
print(a.groupby(['window','source']).aligned.agg(['sum','size']))
for w,z in a.groupby('window'):
    print(w,len(z),z.source.value_counts(normalize=True).to_dict())
f = load('candidates')
f = f[(f.convention=='fills') & f.completed & f.eligible & (f.pm_age_s<=60)].copy()
f['fill'] = hit(f.gap)
print(f.groupby('window').fill.agg(['sum','size','mean']))
idx = f.index.get_level_values(0).unique()
W = np.random.default_rng(20261218).multinomial(len(idx),np.ones(len(idx))/len(idx),50000)
def boot(w):
    counts=f[f.window==w].groupby(level=0).fill.agg(['sum','size']).reindex(idx,fill_value=0).to_numpy()
    u,v=(W@counts).T
    return u/v,counts[:,0].sum()/counts[:,1].sum()
with np.errstate(divide='ignore',invalid='ignore'):
    E,e=boot('8-30')
    L,l=boot('0-7')
    for b,x in [(E/L,e/l),(100*(E-L),100*(e-l))]:
        print('meetings, point, percentile interval, %undefined, %inf',len(idx),x,np.nanquantile(b,[.025,.975],method='inverted_cdf'),100*np.isnan(b).mean(),100*np.isinf(b).mean())

h=o[(o.window=='8-30')&(o.k_trades>18)]
for label,z in [('pooled',h),('May',h.loc[[may]]),('rest',h.drop(may))]:
    print(label,z.groupby(np.digitize(z.pm_fills,[11,30],right=True)).reg.agg(['sum','size','mean']))

df=a.join(o[['reg','pm_age_s','pm_fallback','k_trades','pm_fills']].rename(columns={'pm_age_s':'pm_age_s_old'}),how='inner').join(f[['fill']])
df['early']=df.window.eq('8-30').astype(int)
def paired(g,target):
    d=(g[target]-g.reg).groupby(level=0).sum()
    d=d[d!=0]
    p=np.mean([abs(np.dot(s,d))>=abs(d.sum()) for s in product([-1,1],repeat=len(d))])
    print(target,d.to_dict(),p)
for w,z in df.groupby('window'):
    print(w,len(z))
    paired(z,'aligned')
    print('eligible both pure sources',len(z[~z.pm_fallback & (z.pm_age_s_old<=60) & z.fill.notna()]))
    paired(z[~z.pm_fallback & (z.pm_age_s_old<=60) & z.fill.notna()],'fill')

def lpm(g):
    g=g.reset_index()
    X=pd.get_dummies(g[['meeting','bucket']].assign(price=pd.cut(g.k_mid,[0,.2,.8,1],right=False)),drop_first=True,dtype=float)
    X=X.assign(one=1,k=np.log1p(g.k_trades),p=np.log1p(g.pm_fills),early=g.early).to_numpy(float)
    Y=100*g[['reg','aligned']].to_numpy(float)
    n,k=X.shape
    groups=list(g.groupby('meeting').indices.values())
    G=len(groups)
    print('N, clusters, both windows',n,G,(g.groupby('meeting').early.nunique()==2).sum())
    Q,R=np.linalg.qr(X)
    b=np.linalg.solve(R,Q.T@Y)
    resid=Y-X@b
    w=Q@np.linalg.inv(R)[-1]
    raw=np.array([w[i]@resid[i] for i in groups])
    se1=np.linalg.norm(raw,axis=0)*np.sqrt(G/(G-1)*(n-1)/(n-k))
    # CR2 under an identity working covariance. Apply the symmetric inverse
    # square root of I-Q_g Q_g' to w_g, zeroing singular FE directions.
    A=np.zeros((n,G))
    for j,i in enumerate(groups):
        U,s,_=np.linalg.svd(Q[i],full_matrices=False)
        lam=1-s*s
        inv=np.zeros_like(lam)
        ok=lam>1e-10
        inv[ok]=lam[ok]**(-.5)
        A[i,j]=w[i]+U@((inv-1)*(U.T@w[i]))
        assert np.allclose((U[:,~ok].T@w[i]),0)
        assert np.isclose(A[i,j]@A[i,j]-np.linalg.norm(Q[i].T@A[i,j])**2,w[i]@w[i])
    se2=np.linalg.norm(A.T@resid,axis=0)
    # Satterthwaite df from first two moments of the variance estimator.
    P=A-Q@(Q.T@A)
    C=P.T@P
    nu=np.trace(C)**2/(C*C).sum()
    for method,se,dof in [('CR1',se1,G-1),('CR2',se2,nu)]:
        print(method,'reg/aligned b se df p CI',b[-1],se,dof,2*t.sf(abs(b[-1]/se),dof),t.interval(.95,dof,loc=b[-1],scale=se))
for z in [df,df.drop(may)]:
    lpm(z)
n=np.array([pd.read_csv(build/'fills'/f'{meeting}.csv.gz',usecols=['eligible_5']).eligible_5.sum()
            for meeting in sorted(idx)])
n=n[n>0]
print('fill counts',n)
assert n.tolist()==[274,451,23145,12447,20007,23164]
print('fill concentration and Kish',n[2:].sum()/n.sum(),n.sum()**2/(n@n))
for win in ['8-30','0-7']:
 old=load('original')
 old=old[old.completed & old.eligible & (old.window==win)]
 new=load('candidates')
 new=new[(new.convention=='fills') & new.completed & new.eligible & (new.pm_age_s<=60) & (new.window==win)]
 print('fallback, lost, added',win,old.pm_fallback.sum(),len(old.index.difference(new.index)),len(new.index.difference(old.index)))

assert np.isclose(100*f[f.window=="0-7"].fill.mean(),100*4/978)
assert f.groupby("window").fill.agg(["sum","size"]).values.tolist()==[[4,978],[107,3256]]
assert a.groupby(["window","source"]).size().tolist()==[897,1287,121,3246,181,8]
