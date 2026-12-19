"""Test whether hourly observations coincide with minute snapshots or trailing averages."""
from pathlib import Path
from collections import defaultdict,Counter
import bisect,csv,gzip,os
os.chdir(Path(__file__).resolve().parent)
data=defaultdict(dict)
for m,c,g,s,p in list(csv.reader(gzip.open('overlap.csv.gz','rt')))[1:]:
 data[m,c,g][int(s)]=float(p)
counts=defaultdict(Counter)
for m,c,g in sorted(list(data)):
 if g!='60m':continue
 mins=data[m,c,'1m']; ts=sorted(mins)
 for s,p in data[m,c,g].items():
  a=counts[m]
  a['hourly']+=1
  if s not in mins:continue
  a['same_second']+=1
  a['same_price']+=int(mins[s]==p)
  window=ts[bisect.bisect_right(ts,s-3600):bisect.bisect_right(ts,s)]
  if len(window)!=60:continue
  mean=sum(mins[k] for k in window)/60
  if abs(mean-mins[s])<=1e-5:continue
  a['distinct']+=1
  a['snapshot']+=int(abs(p-mins[s])<=1e-5)
  a['mean']+=int(abs(p-mean)<=1e-5)
total=sum(counts.values(),Counter())
print(len(counts),total)
with open('grain.csv','w') as f:
 w=csv.writer(f)
 fields=['hourly','same_second','same_price','distinct','snapshot','mean']
 w.writerow(['meeting']+fields)
 for m,r in sorted(counts.items()):w.writerow([m]+[r[k] for k in fields])
assert len(counts)==14 and [total[k] for k in fields]==[10009,10009,10009,2482,2482,0]
assert all(s%3600<60 for (m,c,g),pts in data.items() if g=='60m' for s in pts)
