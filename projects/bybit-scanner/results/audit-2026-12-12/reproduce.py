"""Read-only audit reproduction; never starts scanner or accesses market services.

Usage: python reproduce.py ORIGINAL_ZIP PROJECT_DIR NEW_SCRATCH_DIR
PROJECT_DIR contains implementation/ and observation.patch from verified commit.
Requires Python with aiohttp, plus patch and Node. Scratch must not exist.
Runs only inspected offline tests; Python guard is not an OS network sandbox.
"""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

archive, project, scratch = [Path(x).resolve() for x in sys.argv[1:]]
assert hashlib.sha256(archive.read_bytes()).hexdigest() == 'cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca'
scratch.mkdir(exist_ok=False)
original = scratch / 'original'
original.mkdir()
with zipfile.ZipFile(archive) as z:
    for item in z.infolist():
        q = Path(item.filename)
        selected = (len(q.parts) == 2 and q.suffix in ('.py', '.html', '.js', '.cjs')) or (len(q.parts) == 3 and str(q).endswith('/research/p3-cases.json'))
        if selected:
            destination = original / Path(*q.parts[1:])
            assert destination.resolve().is_relative_to(original)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(z.read(item))
overlay = project / 'implementation'
for p in overlay.glob('*.py'):
    ast.parse(p.read_text())
patched = scratch / 'patched'
shutil.copytree(original, patched)
result = subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-i', str(project / 'observation.patch')], cwd=patched, capture_output=True, text=True)
(scratch / 'patch-apply.log').write_text(result.stdout + result.stderr)
assert result.returncode == 0

def hashes(directory):
    return {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.rglob('*') if p.is_file()}

expected = hashes(original)
expected.update(hashes(overlay))
actual = hashes(patched)
assert expected == actual, 'patched assets differ from original+overlay'
(scratch / 'patch-verification.json').write_text(json.dumps({'all_selected_assets_equal': True, 'selected_assets': len(actual), 'managed_sha256': hashes(overlay)}, indent=2) + '\n')
for pattern, filename in [('test_stale_delivery.py', 'focused.log'), ('test*.py', 'full-suite.log')]:
    run = subprocess.run([sys.executable, 'run_offline_tests.py', pattern], cwd=patched, capture_output=True, text=True)
    (scratch / filename).write_text(run.stdout + run.stderr)
    assert run.returncode == 0, filename
run = subprocess.run([sys.executable, 'verify_invariance.py', str(original / 'engine.py')], cwd=patched, capture_output=True, text=True)
(scratch / 'invariance.json').write_text(run.stdout)
assert run.returncode == 0, run.stderr
print('PASS: clean patch equality, focused/full offline tests and synthetic invariance')
