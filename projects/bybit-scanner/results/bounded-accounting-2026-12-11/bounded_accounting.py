"""Pure reviewed module only; synthetic bars, no Scanner import, sockets or disk DB."""
import sys, importlib.util, hashlib, json, time, statistics, platform, resource, socket
from pathlib import Path
from types import SimpleNamespace as Bar

def blocked(*a,**k): raise RuntimeError('External access prohibited by diagnostic')
socket.socket.connect=blocked; socket.socket.connect_ex=blocked; socket.getaddrinfo=blocked
source=Path(sys.argv[1]); output=Path(sys.argv[2])
spec=importlib.util.spec_from_file_location('scan_observation',source); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
ScanObservation=mod.ScanObservation
rules={'fixture':'bounded-synthetic-v1'}
o=ScanObservation(); durations=[]; bursts=[]; at=15_000*999
bars=[Bar(t=15_000*i) for i in range(1000)]
start=time.perf_counter()
for cycle in range(60):
    if cycle: at+=15000; bars=bars[1:]+[Bar(t=at)]
    batch=time.perf_counter()
    for i in range(100):
        before=time.perf_counter(); k=o.register(f'S{i:03}',bars,rules,0,'synthetic',at+18000)
        o.mark(k,'started',at+18000); o.mark(k,'computed',at+18000,positive=False); o.mark(k,'accepted',at+18000)
        durations.append((time.perf_counter()-before)*1000)
    bursts.append((time.perf_counter()-batch)*1000)
elapsed=time.perf_counter()-start
before=time.perf_counter(); report=o.snapshot(); encoded=json.dumps(report); export_ms=(time.perf_counter()-before)*1000
checks={
 '6000_unique_expected':o.totals['expected_observed']==6000,
 '4096_retained':len(o.rows)==4096,
 '1904_evicted':o.totals['evicted_records']==1904,
 'no_pending_eviction':o.totals['evicted_pending']==0,
 'accepted_retained':report['outcomes']=={'accepted':4096},
 'no_unmatched_updates':o.totals['unmatched_updates']==0,
 'bounded_scope_map':len(o.last)==100,
}
# Row, scope and generation churn are separate capacity controls.
x=ScanObservation(capacity=8)
for i in range(30): x.register('X',[Bar(t=0)],{'rule':i},0,'churn',18000)
checks['scope_and_rows_bound_under_rules_churn']=len(x.rows)==8 and len(x.last)==8 and x.totals['scope_evictions']==22
for i in range(8): x.reset(f'G{i}')
try: x.reset('overflow'); raised=False
except RuntimeError: raised=True
checks['generation_capacity_explicit_failure']=raised and len(x.generations)==8 and x.totals['generation_capacity_failures']==1
# Failure isolation is NOT tested here: direct module errors are expected to propagate to Scanner's wrapper.
# Isolate counter denominator vs retained records at capacity.
def stats(v):
 s=sorted(v)
 return {'min_ms':min(v),'median_ms':statistics.median(v),'p95_nearest_rank_ms':s[(95*len(s)+99)//100-1], 'max_ms':max(v)}
result={'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
 'python':platform.python_version(),'platform':platform.platform(),'scenario':{'symbols':100,'rounds':60,'bars_retained_per_input':1000,'capacity':4096,'attempt_capacity':256,'synthetic_spacing_ms':15000,'scheduled_symbols_serial_not_live':True},
 'checks':checks,'all_checks_pass':all(checks.values()),'elapsed_seconds':elapsed,'register_and_three_marks':stats(durations),'serial_100_symbol_bursts':stats(bursts),'snapshot_and_json_ms':export_ms,'snapshot_utf8_bytes':len(encoded.encode()),'max_rss_kib_linux':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
 'cumulative':dict(o.totals),'retained':report['retained'],'retained_outcomes':report['outcomes'],
 'limitations':['Single synthetic run; local hardware/scheduling only, no SLA or live latency inference.','No market data, no actual Scanner worker, notifier, hashing outside this module, SQLite, HTTP export handler, network or 15s replay.','No precision/recall/PnL measurement. Retained expected coverage excludes history before first observation.','RSS is whole diagnostic process peak, not telemetry-only allocation or production footprint.','No production/module changes. Generation overflow is explicit and Scanner failure isolation requires its existing separate tests.']}
output.write_text(json.dumps(result,indent=2)+'\n'); print(json.dumps(result,indent=2)); assert result['all_checks_pass']
