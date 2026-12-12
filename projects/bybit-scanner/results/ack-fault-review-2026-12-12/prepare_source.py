"""Data-only source assembly; never extracts settings/data/private presets."""
import hashlib
from pathlib import Path, PurePosixPath
import shutil
import sys
import zipfile

archive, overlay, target = map(Path, sys.argv[1:])
expected = 'cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca'
assert hashlib.sha256(archive.read_bytes()).hexdigest() == expected, 'unexpected archive'
assert not target.exists(), 'scratch must not exist'
target.mkdir(parents=True)
with zipfile.ZipFile(archive) as z:
    for item in z.infolist():
        p = PurePosixPath(item.filename)
        if len(p.parts) == 2 and p.suffix == '.py':
            assert p.parts[0] == 'Bybit-Scanner-MANUAL-MTF'
            (target / p.name).write_bytes(z.read(item))
for p in overlay.glob('*.py'):
    shutil.copy2(p, target / p.name)
print('Prepared Python-only tree; application NOT started')
