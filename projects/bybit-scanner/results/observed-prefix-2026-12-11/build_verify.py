from pathlib import Path
import zipfile,hashlib,difflib,subprocess,shutil,json,concurrent.futures
import sys
# python build_verify.py ORIGINAL_ZIP PROJECT_DIR NEW_SCRATCH_DIR
archive,p,scratch=map(lambda x:Path(x).resolve(),sys.argv[1:]);scratch.mkdir(exist_ok=False);out=scratch/'results';out.mkdir();src=p/'implementation';overlay=src
changed=['server.py','stale_delivery.py','test_stale_delivery.py','event_contract.py','test_reliability_delivery.py']
for n in changed:
 if (src/n).resolve() != (overlay/n).resolve():shutil.copy2(src/n,overlay/n)
base=scratch/'original';base.mkdir(exist_ok=True)
assert hashlib.sha256(archive.read_bytes()).hexdigest()=='cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca'
with zipfile.ZipFile(archive) as z:
 for it in z.infolist():
  q=Path(it.filename)
  if len(q.parts)==2 and q.suffix in ('.py','.html','.js','.cjs') or len(q.parts)==3 and str(q).endswith('/research/p3-cases.json'):
   f=base/Path(*q.parts[1:]);f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(z.read(it))
files=list(overlay.iterdir());patch=''
for f in sorted(files):
 if not f.is_file():continue
 old=(base/f.name).read_text() if (base/f.name).exists() else ''
 patch+=''.join(difflib.unified_diff(old.splitlines(True),f.read_text().splitlines(True),fromfile='a/'+f.name if (base/f.name).exists() else '/dev/null',tofile='b/'+f.name))
(p/'observation.patch').write_text(patch)
target=scratch/'patched';shutil.copytree(base,target,dirs_exist_ok=True)
r=subprocess.run(['patch','--batch','--fuzz=0','-p1','-i',str(p/'observation.patch')],cwd=target,capture_output=True,text=True);(out/'patch-apply.log').write_text(r.stdout+r.stderr);assert r.returncode==0
expected={str(f.relative_to(base)):hashlib.sha256(f.read_bytes()).hexdigest() for f in base.rglob('*') if f.is_file()}
for f in files:
 if f.is_file():expected[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
actual={str(f.relative_to(target)):hashlib.sha256(f.read_bytes()).hexdigest() for f in target.rglob('*') if f.is_file()};assert expected==actual
report=dict(input_commit='f47f2e520d4a6d6164977fee647891dac9d8c940',checkpoint_commit='1ed3257596e81c3a09589c18f34bee0b7aaeb5e6',zip_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),patch_sha256=hashlib.sha256(patch.encode()).hexdigest(),patch_exit_code=r.returncode,fuzz=0,all_selected_assets_equal=True,selected_assets=len(actual),managed_sha256={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in files if f.is_file()},strategy_engine_note='engine unchanged vs input commit; see report')
(out/'manifest.json').write_text(json.dumps(report,indent=2)+'\n');print({k:v for k,v in report.items() if k!='managed_sha256'})
