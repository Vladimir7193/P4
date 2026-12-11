"""python prepare_source.py ORIGINAL_ZIP CANONICAL_IMPLEMENTATION_DIR NEW_SOURCE_DIR
Extracts only reviewed dependency files, never settings/data. Requires manifest.json
beside this script. Read-only inputs, destination must not already exist.
"""
import hashlib, json, pathlib, shutil, sys, zipfile
archive, overlay, dest = map(pathlib.Path, sys.argv[1:])
manifest = json.loads(pathlib.Path(__file__).with_name('manifest.json').read_text())
assert hashlib.sha256(archive.read_bytes()).hexdigest() == manifest['original_zip_sha256']
assert not dest.exists()
dest.mkdir(parents=True)
with zipfile.ZipFile(archive) as z:
    for name in ('divergence.py','p3_assessment.py','test_engine.py'):
        matches=[p for p in z.namelist() if pathlib.PurePosixPath(p).name==name]
        assert len(matches)==1, matches
        dest.joinpath(name).write_bytes(z.read(matches[0]))
for name in ('server.py','engine.py','scan_observation.py'):
    shutil.copyfile(overlay/name, dest/name)
for name, expected in manifest['source_hashes'].items():
    assert hashlib.sha256(dest.joinpath(name).read_bytes()).hexdigest()==expected, name
print('Verified source subset:', dest.resolve())
