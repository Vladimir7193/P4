"""Reproduce full overlay patch from original ZIP and explicit overlay directory. No app startup."""
from pathlib import Path
import zipfile,hashlib,difflib,json,tempfile,subprocess,sys
archive,overlay,output=map(Path,sys.argv[1:]);output.mkdir(parents=True,exist_ok=True)
hashfile=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix='bybit-clean-patch-') as tmp:
 base=Path(tmp)/'base';applied=Path(tmp)/'applied';base.mkdir();applied.mkdir()
 # Only top-level source assets: never extract installed settings/data/presets or execute archive.
 with zipfile.ZipFile(archive) as z:
  for item in z.infolist():
   name=Path(item.filename)
   if len(name.parts)==2 and name.suffix in ('.py','.html','.js','.cjs'):
    data=z.read(item)
    (base/name.name).write_bytes(data);(applied/name.name).write_bytes(data)
 parts=[];files={}
 for target in sorted(overlay.iterdir()):
  if not target.is_file() or target.suffix not in ('.py','.html','.js','.cjs'):continue
  old=base/target.name
  oldtext=old.read_text() if old.exists() else ''
  newtext=target.read_text()
  if oldtext!=newtext:
   parts.append(''.join(difflib.unified_diff(oldtext.splitlines(keepends=True),newtext.splitlines(keepends=True),fromfile='a/'+target.name if old.exists() else '/dev/null',tofile='b/'+target.name)))
  files[target.name]={'overlay_sha256':hashfile(target),'base_exists':old.exists()}
 patch=output/'observation.patch';patch.write_text(''.join(parts))
 proc=subprocess.run(['patch','--batch','--fuzz=0','-p1','-i',str(patch.resolve())],cwd=applied,text=True,capture_output=True)
 (output/'patch-apply.log').write_text(proc.stdout+proc.stderr)
 for name,record in files.items():
  path=applied/name;record['applied_sha256']=hashfile(path) if path.exists() else None;record['match']=record['overlay_sha256']==record['applied_sha256']
 # Also reject unexpected alterations to original files outside overlay.
 untouched=all((applied/p.name).read_bytes()==p.read_bytes() for p in base.iterdir() if p.name not in files)
 result={'source_zip_sha256':hashfile(archive),'patch_sha256':hashfile(patch),'runner_sha256':hashfile(Path(__file__)),'patch_exit_code':proc.returncode,'overlay_files':files,'untouched_non_overlay_source':untouched,'all_match':all(x['match'] for x in files.values()),'scope':'All explicit overlay source files versus selected top-level original ZIP source assets. No settings/data copied; no app started.'}
 (output/'patch-verification.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));assert proc.returncode==0 and result['all_match'] and untouched
