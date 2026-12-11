"""Verify all selected source assets before tests. Usage: python verify_tree.py ZIP OVERLAY PATCH OUTPUT_DIR"""
from pathlib import Path,PurePosixPath
import zipfile,hashlib,subprocess,json,shutil,sys
archive,overlay,patch,out=map(lambda x:Path(x).resolve(),sys.argv[1:]);out.mkdir(parents=True,exist_ok=True)
target=out/'patched-tree';expected=out/'expected-tree';target.mkdir();expected.mkdir()
assert hashlib.sha256(archive.read_bytes()).hexdigest()=='cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca'
with zipfile.ZipFile(archive) as z:
 for it in z.infolist():
  p=PurePosixPath(it.filename);assert not p.is_absolute() and '..' not in p.parts
  if (len(p.parts)==2 and p.suffix in ('.py','.html','.js','.cjs')) or (len(p.parts)==3 and str(p).endswith('/research/p3-cases.json')):
   for root in (target,expected):
    f=root/Path(*p.parts[1:]);f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(z.read(it))
for f in overlay.iterdir():
 if f.is_file():shutil.copy2(f,expected/f.name)
p=subprocess.run(['patch','--batch','--fuzz=0','-p1','-i',str(patch)],cwd=target,capture_output=True,text=True)
(out/'patched-tree-apply.log').write_text(p.stdout+p.stderr)
h=lambda root:{str(f.relative_to(root)):hashlib.sha256(f.read_bytes()).hexdigest() for f in root.rglob('*') if f.is_file()}
a,b=h(target),h(expected)
(out/'tree-equality.json').write_text(json.dumps({'patch_exit_code':p.returncode,'file_count':len(a),'all_names_and_sha256_equal':a==b,'patched_sha256':a,'expected_sha256':b},indent=2)+'\n');assert p.returncode==0 and a==b
print('PASS',len(a),'source assets')
