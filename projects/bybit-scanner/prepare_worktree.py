"""Rebuild an isolated working copy; never starts scanner or accesses network."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path, PurePosixPath
import shutil
import zipfile
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--source', required=True, type=Path)
p.add_argument('--destination', required=True, type=Path)
a=p.parse_args()
expected='cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca'
if hashlib.sha256(a.source.read_bytes()).hexdigest()!=expected: raise SystemExit('Source ZIP SHA256 mismatch')
if a.destination.exists(): raise SystemExit('Destination must not exist (protect installed data)')
with zipfile.ZipFile(a.source) as z:
    for name in z.namelist():
        path=PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts: raise SystemExit('Unsafe ZIP path')
    z.extractall(a.destination)
target=a.destination/'Bybit-Scanner-MANUAL-MTF'
files=list((Path(__file__).parent/'implementation').iterdir())
with ThreadPoolExecutor(max_workers=32) as pool:
    list(pool.map(lambda f: shutil.copy2(f,target/f.name), [f for f in files if f.is_file()]))
print('Prepared isolated copy:',target)
print('Not started. Review CHECKPOINT-RU.md and run offline tests only.')
