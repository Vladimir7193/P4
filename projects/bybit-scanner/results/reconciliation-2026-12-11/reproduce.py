"""Offline verification only. Review supplied source/diagnostics before execution.
Usage: python reproduce.py SOURCE_ZIP PROJECT_DIR NEW_EMPTY_DEST
PROJECT_DIR is projects/bybit-scanner from the audited GitHub commit.
Requires Python + aiohttp and node for optional JS unit test. No app startup.
"""
from pathlib import Path,PurePosixPath
import concurrent.futures,hashlib,json,shutil,subprocess,sys,zipfile
archive,project,dest=map(lambda x:Path(x).resolve(),sys.argv[1:])
expected='cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca'
assert hashlib.sha256(archive.read_bytes()).hexdigest()==expected,'wrong ZIP'
assert not dest.exists(),'destination must not exist'
dest.mkdir();out=dest/'results';out.mkdir()
with zipfile.ZipFile(archive) as z:
 for label in ('baseline','current','patch-applied'):
  root=dest/label;root.mkdir()
  for item in z.infolist():
   p=PurePosixPath(item.filename)
   assert not p.is_absolute() and '..' not in p.parts
   if (len(p.parts)==2 and p.suffix in ('.py','.html','.js','.cjs')) or (len(p.parts)==3 and str(p).endswith('/research/p3-cases.json')):
    target=root/Path(*p.parts[1:]);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(z.read(item))
files=[p for p in (project/'implementation').iterdir() if p.is_file()]
with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
 list(pool.map(lambda p:shutil.copy2(p,dest/'current'/p.name),files))
def run(name,args,cwd):
 p=subprocess.run(args,cwd=cwd,capture_output=True,text=True)
 (out/(name+'.stdout')).write_text(p.stdout);(out/(name+'.stderr')).write_text(p.stderr)
 return p.returncode
status={}
for name,extra in [('focused',['test_mtf_snapshot.py']),('full',[])]:
 status[name]=run(name,[sys.executable,'run_offline_tests.py',*extra],dest/'current')
status['invariance']=run('invariance',[sys.executable,'verify_invariance.py',str(dest/'baseline/engine.py')],dest/'current')
status['scheduler']=run('scheduler',[sys.executable,str(project/'results/accounting-2026-12-11/accounting_scheduler_tests.py'),str(dest/'current'),str(out/'scheduler.json')],dest/'current')
status['patch']=run('patch',['patch','--batch','--fuzz=0','-p1','-i',str(project/'observation.patch')],dest/'patch-applied')
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
comparison={p.name:{'overlay':h(p),'applied':h(dest/'patch-applied'/p.name),'match':h(p)==h(dest/'patch-applied'/p.name)} for p in files}
(out/'verification.json').write_text(json.dumps({'exit_codes':status,'overlay_comparison':comparison},indent=2)+'\n')
print(json.dumps({'exit_codes':status,'patch_mismatches':[k for k,v in comparison.items() if not v['match']]},indent=2))
