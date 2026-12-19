"""Conditional clock-offset diagnostic, lag-screen sensitivity and P1 rounding check."""
import csv,gzip,collections,os
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
def read(p):return csv.DictReader(gzip.open(p+'.csv.gz','rt'))
base='../../../research/analysis/fed-audit/build_prospective/'
obs=collections.defaultdict(list)
lags={}
for x in read('tops'):
 if x['venue']!='p':continue
 b=x['bucket']
 q,r,t=map(int,[x[k] for k in ('req','resp','stamp')])
 obs[b].append((q,r,t))
 if b in ('hold','hike25'):lags[b,int(x['t'])]=r-t
low=[];high=[]
for b,a in sorted(obs.items()):
 a.sort()
 assert all(i[2]<=j[2] for i,j in zip(a,a[1:]))
 low.extend(i[0]-j[2] for i,j in zip(a,a[1:]) if i[2]<j[2])
 high.extend(r-t for q,r,t in a)
print('records, increases, relative bounds before quantisation',len(high),len(low),max(low),min(high))
S=set(); H=set()
for x in read(base+'obs_primary'):
 k=x['bucket'],int(float(x['cyc']))
 if k[1]<1792656027:continue
 S.add(k)
 if float(x['alpha'])==0 and float(x['net_c100'])>.010000000001:H.add(k)
assert len(S)==18714 and len(H)==14 and S<=lags.keys()
print('lag ranges',[(len(g),min(lags[k] for k in g),max(lags[k] for k in g))for g in (S,H,lags.keys()-S)])
for offset in [-1000,-500,-194,0,44,500,1000]:
 ok={k for k,d in lags.items() if -1000<=d-offset<=60000}
 print('offset, retained pairs, retained hits, outside original sample passing lag',offset,len(ok&S),len(ok&H),len(ok-S))
f=[100*float(r['gross']) for r in read(base+'p1_fills_flags') if r['eligible_5']=='True' and r['window_primary']=='True' and r['p1_set']=='core']
assert len(f)==5249
print('fills, raw hits, rounded hits',len(f),sum(x>1+1e-10 for x in f),sum(round(x,3)>1 for x in f))
assert len(high)==46795 and len(low)==46748 and (max(low),min(high))==(-193,43)
assert len(lags)==18718 and (min(lags.values()),max(lags.values()))==(43,55642)
assert (sum(x>1+1e-10 for x in f),sum(round(x,3)>1 for x in f))==(54,45)
