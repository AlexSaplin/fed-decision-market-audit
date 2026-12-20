import tempfile,shutil,subprocess,os,hashlib,sys,csv
from pathlib import Path
root=Path(__file__).resolve().parent
def require(test,msg):
 if not test:raise RuntimeError(msg)
def main(log):
 paths=[]
 for s in (root/'SHA256SUMS').read_text().splitlines():
  h,f=s.split('  ',1);p=(root/f).resolve()
  require(p.is_relative_to(root) and p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==h,'hash mismatch or missing file '+f)
  paths.append(f)
 require(len(paths)>60,'incomplete manifest')
 print('Verified',len(paths),'files',file=log)
 with tempfile.TemporaryDirectory() as temp:
  t=Path(temp)
  for f in paths:
   (t/f).parent.mkdir(parents=True,exist_ok=True)
   shutil.copyfile(root/f,t/f)
  (t/'revision/article/figures').mkdir(parents=True,exist_ok=True)
  import json
  base=Path('research/analysis/fed-audit')
  frozen=json.loads((t/base/'PREREG.freeze_A2.json').read_text())['sha256']
  for f in ['prospective.py','test_prospective.py']:
   require(hashlib.sha256((t/'revision/supplement/frozen'/f).read_bytes()).hexdigest()==frozen[str(base/f)],'frozen file changed')
  for key in ['dependence','extension/compare','api/verify','api/grain','api/october','extension/clock','hours/audit','hours/plots','fills/audit','prospective/compare','prospective/stats','round2/statistics_check','round2/screens']:
   print(key,file=log,flush=True)
   result=subprocess.run(['uv','run','--no-project','--python','3.13.14','--with','numpy==2.5.5','--with','pandas==3.1.2','--with','matplotlib==3.11.2','--with','scipy==1.18.1','python','revision/work/'+key+'.py'],cwd=t,env=dict(os.environ,MPLBACKEND='Agg',MPLCONFIGDIR=str(t/'mpl')),stdout=subprocess.PIPE,stderr=log,text=True)
   print(result.stdout,file=log)
   require(result.returncode==0,'failed '+key)
   if key=='round2/statistics_check':
    for token in ['3.07611088','0.80094569','8.034858','0.142204','0.029934','3.881645']:
     require(token in result.stdout,'statistical result changed '+token)
   if key=='round2/screens':
    for token in ['boundary 420','4438, 4047','4438, 4018','rounded half up 420','net strict 847 492']:
     require(token in result.stdout,'screen changed '+token)
   if key=='extension/compare':require('joint 6646' in result.stdout,'joint tick count changed')
   if key=='hours/audit':require('reg y 2277 10 16 discord 6 0' in result.stdout,'paired counts changed')
   if key.startswith('prospective/'):require(result.stdout.strip()==(root/('revision/work/'+key+'.log')).read_text().strip(),'prospective summary changed '+key)
  for f in ['work/api/grain.csv','work/api/october.csv','work/api/prices.csv','work/api/spacing.csv','work/api/cutover.csv','supplement/HAC.csv','supplement/contracts.csv','supplement/april.csv','work/fills/counts.csv','work/fills/quantiles.csv','work/fills/weekly.csv','work/prospective/quantiles.csv']:
   f='revision/'+f
   require((root/f).read_bytes()==(t/f).read_bytes(),'reproduction mismatch '+f)
with (root/'verification.log').open('w') as log:
 try:main(log)
 except Exception as e:
  print('STOP:',e,file=log);sys.exit('STOP: '+str(e))
 print('PASS',file=log);print('PASS')
