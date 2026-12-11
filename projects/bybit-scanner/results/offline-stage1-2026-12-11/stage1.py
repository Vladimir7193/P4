"""Bounded, stdlib-only offline stage1. Usage: python stage1.py SOURCE_DIR OUT_DIR
Place unchanged accounting_scheduler_tests.py alongside this file. Source subset:
canonical server/engine/scan_observation + original ZIP divergence/p3_assessment/test_engine.
No server import/start. No external socket/DNS. Source and production files read-only.
"""
import ast, asyncio, collections, copy, hashlib, importlib.util, json, math, os
import pathlib, platform, resource, socket, sqlite3, sys, tempfile, time, unittest

def denied(*a, **k):
    raise AssertionError('Network forbidden in stage1')
socket.socket.connect = socket.socket.connect_ex = denied
socket.create_connection = socket.getaddrinfo = denied
ROOT, OUT = map(lambda p: pathlib.Path(p).resolve(), sys.argv[1:3])
OUT.mkdir(parents=True, exist_ok=True)
spec = importlib.util.spec_from_file_location('legacy', pathlib.Path(__file__).with_name('accounting_scheduler_tests.py'))
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
Candle = legacy.Candle

def dump(name, obj):
    OUT.joinpath(name).write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n')

def stats(values):
    x = sorted(values)
    if not x:
        return {'n': 0, 'p50_ms': None, 'p95_ms': None, 'max_ms': None}
    return dict(n=len(x), p50_ms=x[math.ceil(.5*len(x))-1],
                p95_ms=x[math.ceil(.95*len(x))-1], max_ms=x[-1])

class LongTests(legacy.PrefixSchedulerTests):
    async def test_generation_reset_does_not_mix_identity(self):
        self.s.queue_symbol(self.symbol)
        self.s.scan_observe('reset', self.symbol)
        self.s.queue_symbol(self.symbol)
        await self.drain()
        self.report(1)
        snap = self.s.scan_observe('snapshot')
        assert snap['retained'] == 2
        assert snap['outcomes'] == {'generation_ended': 1, 'accepted_current': 1}

    async def test_three_prefix_burst_coalesces_with_explicit_misses(self):
        self.s.queue_symbol(self.symbol)
        for _ in range(2):
            self.append_next()
            self.s.queue_symbol(self.symbol)
        await self.drain()
        self.report(0)
        snap = self.s.scan_observe('snapshot')
        assert snap['retained'] == 3
        assert snap['outcomes'] == {'superseded_before_start': 2, 'accepted_current': 1}

class ShortTests(LongTests):
    async def asyncSetUp(self):
        original = legacy.entry_fixture
        legacy.entry_fixture = lambda: original('short')
        try:
            await super().asyncSetUp()
        finally:
            legacy.entry_fixture = original

def deterministic():
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(cls)
                               for cls in (LongTests, ShortTests))
    with OUT.joinpath('deterministic-tests.log').open('w') as log:
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    dump('deterministic.json', dict(tests=result.testsRun, failures=len(result.failures),
         errors=len(result.errors), rows=legacy.RESULTS,
         note='Two failure-isolation tests assert separately and do not append a snapshot row.'))
    assert result.wasSuccessful(), 'See deterministic-tests.log'

# Add the actual notifier method unchanged to the already AST-extracted class.
# Its helpers below are explicit test doubles, not production HTTP/Telegram paths.
notifier_node = next(n for n in legacy.original.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'notifier')
module = ast.Module(body=[notifier_node], type_ignores=[])
legacy.ns.update(format_liquidity=lambda value: '', unavailable=lambda: {'label':'mock', 'reason':'offline'},
                 TELEGRAM_SEND_INTERVAL=0)
exec(compile(ast.fix_missing_locations(module), str(ROOT/'server.py'), 'exec'), legacy.ns)
legacy.ExtractedScanner.notifier = legacy.ns['notifier']

async def workload(enabled, repetition, rounds=45, symbols=100):
    # Separate temporary SQLite file and fresh Scanner state for every repetition.
    harness = LongTests(methodName='test_control_timely_prefix_records_one_trigger')
    await harness.asyncSetUp()
    s = harness.s
    s.db.close()
    temp = tempfile.TemporaryDirectory(prefix='p4-stage1-')
    s.db = sqlite3.connect(str(pathlib.Path(temp.name)/'fixture.db'))
    s.db.executescript('''CREATE TABLE signals(id INTEGER PRIMARY KEY,symbol,setup_id,t,payload,delivery,detail,
        UNIQUE(symbol,setup_id)); CREATE TABLE observation_inputs(table_name,record_id,payload);
        CREATE TABLE manual_candidates(delivery);''')
    names = ['SYNTH%03d'%i for i in range(symbols)]
    s.symbols = names; s.ready = set(names)
    s.seconds = {name: list(harness.bars) for name in names}
    s.minutes = {name: list(s.minutes[harness.symbol]) for name in names}
    s.config['telegram_enabled'] = True
    s.delivery_invalidated = {}
    if not enabled:
        s.scan_observe = lambda *a, **k: None
    queued, detected = {}, {}
    timings = collections.defaultdict(list)
    sent, worker_errors = [], []
    active = True
    real_calculate = harness.original_calc
    # Fixed global setup, no patch.dict inside concurrent worker threads.
    old_setup = legacy.ns['setup_7m']
    legacy.ns['setup_7m'] = lambda *a: (copy.deepcopy(harness.setup), 'fixed workload setup')
    def calculate(*args):
        start = time.perf_counter_ns()
        result = real_calculate(*args)
        timings['calculation_thread'].append((time.perf_counter_ns()-start)/1e6)
        return result
    s.calculate_snapshot = calculate
    real_evaluate = s.evaluate_async
    async def evaluate(symbol):
        start = time.perf_counter_ns()
        timings['schedule_to_worker_start'].append((start-queued.pop(symbol))/1e6)
        await real_evaluate(symbol)
        timings['evaluate_async_wall'].append((time.perf_counter_ns()-start)/1e6)
    s.evaluate_async = evaluate
    def freeze(data, *args):
        detected[data['symbol']] = time.perf_counter_ns()
        return {'diagnostic_stub': True}
    s.freeze_event = freeze
    async def no_manual():
        return None
    s.notify_manual_candidate = no_manual
    async def enrich(data, table, ident):
        start = time.perf_counter_ns()
        await asyncio.sleep(0)
        timings['mock_enrichment'].append((time.perf_counter_ns()-start)/1e6)
    s.enrich_notification_liquidity = enrich
    async def transport(data, table, ident, text):
        start = time.perf_counter_ns()
        timings['detection_to_mock_attempt'].append((start-detected[data['symbol']])/1e6)
        await asyncio.sleep(0)
        timings['mock_send'].append((time.perf_counter_ns()-start)/1e6)
        sent.append(data['symbol'])
        return 'sent', 'offline mock; no API', 0
    s.observed_telegram = transport
    async def heartbeat():
        # Real monotonic scheduler delay, not fake-clock age. Includes loop load.
        while active:
            due = time.perf_counter_ns()+2_000_000
            await asyncio.sleep(.002)
            timings['event_loop_lag'].append(max(0, (time.perf_counter_ns()-due)/1e6))
    exports = []
    async def export():
        # This is scan_accounting snapshot+JSON, NOT /api/latency-export full HTTP/DB.
        start = time.perf_counter_ns()
        snap = s.scan_observe('snapshot')
        text = json.dumps(snap, ensure_ascii=False)
        timings['accounting_snapshot_json'].append((time.perf_counter_ns()-start)/1e6)
        exports.append(dict(bytes=len(text.encode()), retained=snap.get('retained') if snap else None))
    tasks = [asyncio.create_task(s.scan_worker()), asyncio.create_task(s.notifier()), asyncio.create_task(heartbeat())]
    cpu0, wall0 = time.process_time_ns(), time.perf_counter_ns()
    failure = None
    try:
        for step in range(rounds):
            if step:
                harness.clock += 15000
                for name in names:
                    last = s.seconds[name][-1]
                    s.seconds[name].append(Candle(last.t+15000,last.c,last.c+.05,last.c-.05,last.c,1))
                    # Keep the minute freshness guard valid without future data.
                    s.minutes[name] = [Candle(harness.clock//60000*60000-60000,100,110,90,100)]
            for name in names:
                queued[name] = time.perf_counter_ns()
                s.queue_symbol(name)
            # Exports run with queued/in-flight work, no sleeps to simulate exchange.
            if step % 5 == 0:
                await export()
            await asyncio.wait_for(s.scan_queue.join(), 15)
            # Drain each round's signals before advancing fake market time.
            deadline = time.monotonic()+3
            while s.db.execute("SELECT count(*) FROM signals WHERE delivery='pending'").fetchone()[0]:
                assert time.monotonic() < deadline, 'Mock notifier did not drain'
                await asyncio.sleep(.001)
        await export()
        snapshot = s.scan_observe('snapshot')
        payloads = [json.loads(r[0]) for r in s.db.execute('SELECT payload FROM signals ORDER BY symbol')]
        assert len(payloads) == symbols and len(sent) == symbols
        assert not harness.errors
        assert all(row[0]=='sent' for row in s.db.execute('SELECT delivery FROM signals'))
        if enabled:
            totals = snapshot['cumulative']
            assert totals['expected_observed'] == rounds*symbols
            assert snapshot['retained'] == 4096
            assert totals['evicted_records'] == rounds*symbols-4096
            assert snapshot['outcomes'] == {'accepted_current':4096}
            assert snapshot['evaluated_retained'] == 4096
            assert totals['started'] == totals['computed'] == totals['accepted_current'] == rounds*symbols
            assert totals.get('evicted_pending',0) == 0
            assert totals.get('unmatched_updates',0) == snapshot['instrumentation_errors'] == 0
        # Exclude measured fake clock metadata; equal input means semantic payload equality.
        signature = hashlib.sha256(json.dumps(payloads, sort_keys=True).encode()).hexdigest()
        return dict(telemetry=enabled, repetition=repetition, symbols=symbols, rounds=rounds,
            wall_ms=(time.perf_counter_ns()-wall0)/1e6, process_cpu_ms=(time.process_time_ns()-cpu0)/1e6,
            peak_rss_kib_process_cumulative=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            metrics={key: stats(value) for key,value in timings.items()}, exports=exports,
            signal_count=len(payloads), mock_sent=len(sent), payload_sha256=signature,
            accounting_summary=({key:value for key,value in snapshot.items()
                 if key not in ('rows','actionability_attempts')} if snapshot else None),
            fake_clock_note='Market clock advances 15s only after round drain; no real close-to-detection/send latency measured.')
    finally:
        active = False
        for task in tasks:
            task.cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        legacy.ns['setup_7m'] = old_setup
        s.db.close(); temp.cleanup()
        assert all(isinstance(x,asyncio.CancelledError) for x in results), [repr(x) for x in results]

async def main():
    results = []
    # Alternating order reduces one-direction warmup bias; no precision claim from n=3.
    for repetition in range(3):
        for enabled in ((False,True) if repetition%2==0 else (True,False)):
            result = await workload(enabled, repetition)
            results.append(result)
            dump('workloads.json', results)
    assert len({r['payload_sha256'] for r in results}) == 1, 'on/off changed semantic payloads'
    paired=[]
    for rep in range(3):
        on=next(r for r in results if r['repetition']==rep and r['telemetry'])
        off=next(r for r in results if r['repetition']==rep and not r['telemetry'])
        paired.append(dict(repetition=rep, wall_delta_ms=on['wall_ms']-off['wall_ms'],
            wall_delta_percent=(on['wall_ms']/off['wall_ms']-1)*100,
            cpu_delta_ms=on['process_cpu_ms']-off['process_cpu_ms']))
    dump('summary.json', dict(status='PASS', deterministic_tests=18,
        total_workloads=len(results), paired=paired,
        methods={'notifier':dict(first_line=notifier_node.lineno,last_line=notifier_node.end_lineno,
            ast_sha256=hashlib.sha256(ast.dump(notifier_node).encode()).hexdigest())},
        limits=['Synthetic fixed LONG setup in load; deterministic tests cover LONG and SHORT.',
            'One actual worker and actual notifier method, matching source start(); not complete Scanner bootstrap.',
            'No actual setup discovery/evidence freeze/manual candidate paths/network/Telegram/retry_after transport.',
            'Mock enrichment and send yield only; no external service latency or failure model.',
            'No real close-to-detection latency: fake market age is controlled, not an observed production metric.',
            'Snapshot+JSON is accounting-only; not full latency_report DB/HTTP export.',
            'RSS is cumulative process high-water, not isolated telemetry allocation.',
            'No full scanner suite or patch rebuild: production files unchanged.',
            'Three pairs are descriptive, no statistically established SLA or production overhead.']))

if __name__ == '__main__':
    started=time.time()
    try:
        deterministic()
        asyncio.run(main())
    finally:
        dump('manifest.json',dict(input_commit='01d8789957ca9650cc99f5d5887c5a70f66b121d',
            original_zip_sha256='cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca',
            python=sys.version, sqlite=sqlite3.sqlite_version, platform=platform.platform(),
            started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(started)),
            ended_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
            network='socket connect/connect_ex/create_connection/getaddrinfo denied before source imports; not OS sandbox',
            source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('*.py')},
            runner_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [pathlib.Path(__file__),pathlib.Path(__file__).with_name('accounting_scheduler_tests.py')]}))
