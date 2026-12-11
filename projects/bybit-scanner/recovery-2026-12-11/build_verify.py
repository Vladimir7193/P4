"""Offline packaging check: original extracted ZIP + explicit implementation overlay."""
import concurrent.futures, difflib, hashlib, json, pathlib, shutil, subprocess
BASE=pathlib.Path('/tmp/bybit-audit/Bybit-Scanner-MANUAL-MTF')
OVERLAY=pathlib.Path('/tasklet/threads/a_8ntqbdk98xeej7b6693m/work/current/implementation')
OUT=pathlib.Path('/tasklet/drive/projects/bybit-test-fix-2026-12-11')
fixed=OUT/'test_mtf_snapshot.py'
s=(OVERLAY/'test_mtf_snapshot.py').read_text()
old='''    async def test_evidence_only_storage_failure_does_not_kill_notification(self):
        ident,data=self.create()
        self.s.db.execute("CREATE TRIGGER inject_evidence_failure BEFORE INSERT ON mtf_assessment_inputs BEGIN SELECT RAISE(ABORT,'injected evidence only'); END;")
        with patch('server.asyncio.sleep',new=AsyncMock()):
            await self.s.notify_manual_candidate()
'''
new='''    async def test_evidence_only_storage_failure_does_not_kill_notification(self):
        ident,data=self.create()
        # create() moves the clock to the MTF fixture; keep the notification's
        # minute-freshness prerequisite valid without weakening production guards.
        self.s.minutes['EULUSDT']=[Candle(self.clock//60000*60000-60000,100,110,90,100)]
        fault_hits=[]
        self.s.db.create_function('test_evidence_insert_fault',0,lambda: fault_hits.append(True) or 0)
        self.s.db.execute("CREATE TRIGGER inject_evidence_failure BEFORE INSERT ON mtf_assessment_inputs BEGIN SELECT test_evidence_insert_fault(); SELECT RAISE(ABORT,'injected evidence only'); END;")
        with patch('server.asyncio.sleep',new=AsyncMock()):
            await self.s.notify_manual_candidate()
        # A revoked candidate must not falsely pass as an exercised fault path.
        self.assertEqual(fault_hits,[True], 'intended evidence INSERT fault was not reached exactly once')
        self.assertEqual(self.s.telegram.await_count,1)
'''
assert s.count(old)==1
fixed.write_text(s.replace(old,new))
# Only this one existing test changes; all production overlay bytes stay untouched.
files={p.name:p.read_bytes() for p in OVERLAY.iterdir() if p.is_file()}
files[fixed.name]=fixed.read_bytes()
patch=''
for name,data in sorted(files.items()):
    old=(BASE/name).read_bytes() if (BASE/name).exists() else b''
    patch+=''.join(difflib.unified_diff(old.decode().splitlines(True),data.decode().splitlines(True),fromfile='a/'+name if (BASE/name).exists() else '/dev/null',tofile='b/'+name))
(OUT/'observation.patch').write_text(patch)
# Fresh full archive trees: never start the application or use settings/private presets.
expected=pathlib.Path('/tmp/bybit-fix-expected');applied=pathlib.Path('/tmp/bybit-fix-applied')
for d in (expected,applied):
    if d.exists():shutil.rmtree(d)
    shutil.copytree(BASE,d)
for name,data in files.items():(expected/name).write_bytes(data)
r=subprocess.run(['patch','--batch','--fuzz=0','-p1','-i',str(OUT/'observation.patch')],cwd=applied,capture_output=True,text=True)
(OUT/'results/patch-apply.log').write_text(r.stdout+r.stderr)
assert r.returncode==0,(r.returncode,r.stdout,r.stderr)
def tree(root):
    paths=[p for p in root.rglob('*') if p.is_file()]
    with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
        return dict(pool.map(lambda p:(str(p.relative_to(root)),hashlib.sha256(p.read_bytes()).hexdigest()),paths))
a,b=tree(expected),tree(applied)
assert a==b,{'missing':list(a.keys()-b.keys()),'extra':list(b.keys()-a.keys()),'different':[k for k in a.keys()&b.keys() if a[k]!=b[k]]}
managed={n:hashlib.sha256(data).hexdigest() for n,data in sorted(files.items())}
prod_names=['engine.py','server.py','manual_timeframes.py','event_contract.py','mtf_snapshot.py','scan_observation.py','index.html']
assert all(files[n]==(OVERLAY/n).read_bytes() for n in prod_names)
report={'result':'PASS','input_commit':'e0eaa579261760db207d235c6b60b32689a08c28','zip_sha256':'cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca','patch_sha256':hashlib.sha256((OUT/'observation.patch').read_bytes()).hexdigest(),'patch_bytes':(OUT/'observation.patch').stat().st_size,'patch_apply_exit':r.returncode,'patch_fuzz_allowed':0,'expected_file_count':len(a),'applied_file_count':len(b),'exact_full_relative_file_set_and_sha256_equal':a==b,'managed_overlay_files':managed,'production_overlay_unchanged':prod_names,'changed_existing_test':'test_mtf_snapshot.py; only evidence storage failure test','limits':'Content/path equality only; not permissions/timestamps, deploy or live verification.'}
(OUT/'results/package-verification.json').write_text(json.dumps(report,indent=2))
# Run suites on a safe code-only copy of the freshly patched tree, not preset/data dirs.
safe=pathlib.Path('/tmp/bybit-fix-tests');safe.mkdir(exist_ok=True)
for p in applied.iterdir():
    if p.is_file() and p.suffix in ('.py','.html','.js','.cjs'):shutil.copy2(p,safe/p.name)
(safe/'research').mkdir(exist_ok=True);shutil.copy2(applied/'research/p3-cases.json',safe/'research/p3-cases.json')
print(json.dumps({k:v for k,v in report.items() if k!='managed_overlay_files'},indent=2))
