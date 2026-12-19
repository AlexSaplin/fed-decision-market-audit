"""Diagnose price-history conventions where a bid is missing."""
import gzip,bisect,json,glob,csv,os,collections
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
source=Path('../../../research')
pro=source/'analysis/fed-audit/build_prospective'
fills=collections.defaultdict(lambda:collections.defaultdict(set))
books=collections.defaultdict(list)
for r in csv.DictReader(gzip.open(pro/'p1_fills_flags.csv.gz','rt')):
 fills[r['bucket']][int(r['ts'])].add(round(float(r['yes_price']),5))
for r in csv.DictReader(gzip.open('../extension/tops.csv.gz','rt')):
 if r['venue']=='p':books[r['bucket']].append((int(r['resp']),r['bid'],float(r['ask'])))
out=collections.defaultdict(collections.Counter)
for b,prefix in [('hold','0xdf9bf'),('cut25','0x9cf56'),('cut50p','0xa69ef'),('hike25','0x12aa1'),('hike50p','0xde5d7')]:
 ts=sorted(fills[b]); a=sorted(books[b]); hh={}
 for f in (source/'data/fed-hist-oct/raw/polymarket/pricehist').glob(prefix+'*/*.gz'):
  for line in gzip.open(f):
   x=json.loads(line);hh[x['t']]=x['p']
 for t,p in sorted(hh.items()):
  if not 1792656027<=t<1793210400:continue
  i=bisect.bisect_left(a,(t*1000,))-1
  j=bisect.bisect_left(ts,t)-1
  if i<0 or j<0:continue
  resp,bid,ask=a[i]
  if t*1000-resp>5000 or len(fills[b][ts[j]])!=1:continue
  assert not bid or ask-float(bid)<=0.1000001
  last=next(iter(fills[b][ts[j]]))
  mid=(float(bid or 0)+ask)/2
  r=out[b,bool(bid)]
  r['n']+=1
  for k,v in [('mid',mid),('last',last),('ask',ask),('zero',0),('bid',float(bid or 0))]:
   r[k]+=int(abs(p-v)<1e-5)
  if abs(last-mid)>1e-5:
   r['distinct']+=1;r['mid_only']+=int(abs(p-mid)<1e-5);r['last_only']+=int(abs(p-last)<1e-5)
for k,v in out.items():print(k,v)
with open('october.csv','w') as f:
 w=csv.writer(f)
 fields=['n','mid','last','distinct','mid_only','last_only']
 w.writerow(['bucket','bid_present']+fields)
 for (b,bid),r in sorted(out.items()):w.writerow([b,bid]+[r[k] for k in fields])
for flag,expected in [(True,[507,497,7]),(False,[189,189,0])]:
 total=sum((r for (b,x),r in out.items() if x==flag),collections.Counter())
 assert [total[k] for k in fields[:3]]==expected
