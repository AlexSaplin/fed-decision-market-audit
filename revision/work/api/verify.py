"""Offline diagnostic using archived observations and the saved public volume response."""
from pathlib import Path
import csv, json, gzip, os, bisect, datetime as dt
from decimal import Decimal as D

os.chdir(Path(__file__).resolve().parent)
source=Path('../../../research')
pro=source/'analysis/fed-audit/build_prospective'
v=json.load(open('volume.json'),parse_float=D)['data']
vol={r['condition_id']:r['taker_volume'] for r in v['conditions']}
cut=int(dt.datetime(2026,4,28,12,tzinfo=dt.timezone.utc).timestamp())
with open('cutover.csv','w') as f:
 w=csv.writer(f)
 w.writerow(['bucket','Gamma','archived','post_12utc','v2_taker','Gamma_minus_archived_minus_post','Gamma_minus_v2_minus_post'])
 for m in csv.DictReader(open('../../supplement/april.csv')):
  id=m['id']
  rows=[json.loads(l,parse_float=D) for l in gzip.open('../april/'+id+'.jsonl.gz')]
  total=sum(r[1] for r in rows)
  assert total==D(m['v1_shares'])
  post=sum(r[1]for r in rows if r[0]>=cut)
  g=D(m['volume'])
  w.writerow([m['bucket'],g,total,post,vol[id],g-total-post,g-vol[id]-post])
  assert abs(g-total-post)<D('.020')
print(open('cutover.csv').read())
def read(name):
 return csv.DictReader(gzip.open(pro/(name+'.csv.gz'),'rt'))
F=1792656027 # Oct 22, 08:00:27 UTC
assert dt.datetime.fromtimestamp(F,dt.timezone.utc).isoformat()=='2026-10-22T08:00:27+00:00'
with open('prices.csv','w') as out:
 w=csv.writer(out)
 w.writerow(['bucket','history_second','price','cycle','response_ms','mid','last_second','last_fill'])
 for bucket,id in [('hold','0xdf9bf'),('hike25','0x12aa')]:
  mids={int(float(r['cyc'])):float(r['mid_p'])for r in read('obs_primary')if r['bucket']==bucket and float(r['cyc'])>=F}
  books=sorted((int(r['t_resp_p']),int(float(r['cyc'])))for r in read('pairs_env5_lag1')if r['bucket']==bucket and int(float(r['cyc'])) in mids)
  fills={}
  for r in read('p1_fills_flags'):
   if r['bucket']==bucket: fills.setdefault(int(r['ts']),set()).add(round(float(r['yes_price']),5))
  times=sorted(fills)
  for p in sorted((source/'data/fed-hist-oct/raw/polymarket/pricehist').glob(id+'*/*.gz')):
   for l in gzip.open(p):
    x=json.loads(l)
    t=x['t']
    if not F<=t<1793210400:continue
    i=bisect.bisect_left(books,(t*1000,))-1
    j=bisect.bisect_left(times,t)-1
    if i<0 or j<0:continue
    resp,c=books[i]
    if t*1000-resp>5000 or len(fills[times[j]])!=1:continue
    w.writerow([bucket,t,x['p'],c,resp,mids[c],times[j],next(iter(fills[times[j]]))])
rows=list(csv.DictReader(open('prices.csv')))
for group in [rows,[r for r in rows if abs(float(r['mid'])-float(r['last_fill']))>1e-5]]:
 print(len(group),[sum(abs(float(r['price'])-float(r[k]))<1e-5 for r in group) for k in ['mid','last_fill']])
from collections import defaultdict
from statistics import median
groups=defaultdict(set)
for r in csv.DictReader(gzip.open(source/'analysis/fed-audit/build/pm_pricehist.csv.gz','rt')):
 if r['meeting']<'2026-10-28':groups[r['meeting'],r['fidelity'],r['condition_id']].add(int(r['ts']))
with open('spacing.csv','w') as f:
 w=csv.writer(f)
 w.writerow(['meeting','fidelity','interval_count','median_spacing_seconds'])
 for meeting,grain in sorted({(m,g) for m,g,c in groups}):
  diffs=[]
  for (m,g,c),t in groups.items():
   if (meeting,grain)==(m,g):
    s=sorted(t)
    diffs.extend(b-a for a,b in zip(s,s[1:]))
  if diffs:w.writerow([meeting,grain,len(diffs),median(diffs)])
