"""Offline scheduler unit diagnostics; never imports/starts server.
Usage: python prefix_scheduler_diagnostics.py SOURCE_DIR OUTPUT_JSON
SOURCE_DIR contains reviewed engine/divergence/p3_assessment/test_engine/server.py.
Scheduler/evaluate methods are AST-extracted unchanged from server.py. Setup is a
synthetic fixed fixture, evidence freeze/manual-candidate/operational logging are
stubbed; actual entry_15s, worker, snapshot invalidation, evaluate and SQLite
signal dedup are used. This is not an end-to-end scanner or load benchmark.
"""
import ast, asyncio, copy, hashlib, json, pathlib, socket, sqlite3, sys, time, types, unittest
from unittest.mock import patch

def denied(*a, **k): raise AssertionError('External network forbidden')
socket.socket.connect = socket.socket.connect_ex = denied
socket.create_connection = socket.getaddrinfo = denied
ROOT = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(sys.argv[2]).resolve()
sys.path.insert(0, str(ROOT))
from scan_observation import ScanObservation
from engine import Candle, aggregate, setup_7m, entry_15s
from p3_assessment import delivery_allowed
from test_engine import entry_fixture
SOURCE = ROOT.joinpath('server.py').read_text()
METHODS = {'scan_observe', 'evaluate', 'calculate_snapshot', 'evaluate_async', 'queue_symbol', 'scan_worker'}
original = next(n for n in ast.parse(SOURCE).body if isinstance(n, ast.ClassDef) and n.name == 'Scanner')
selected = [n for n in original.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in METHODS]
assert {n.name for n in selected} == METHODS
# Node bodies/decorators unmodified, only class base and surrounding context removed.
cls = ast.ClassDef(name='ExtractedScanner', bases=[], keywords=[], body=selected, decorator_list=[])
ns = dict(ScanObservation=ScanObservation, asyncio=asyncio, time=time, copy=copy, json=json, aggregate=aggregate,
          setup_7m=setup_7m, entry_15s=entry_15s, delivery_allowed=delivery_allowed)
exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(ROOT/'server.py'), 'exec'), ns)
ExtractedScanner = ns['ExtractedScanner']
RESULTS = []

class PrefixSchedulerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bars, self.setup, rules = entry_fixture()
        self.clock = self.bars[-1].t + 18000
        self.symbol = 'SYNTHETIC'
        self.s = s = ExtractedScanner()
        s.run_id = 'offline-test'
        s.config = dict(scan_enabled=True, telegram_enabled=False, rules=rules)
        s.ready = {self.symbol}; s.history_pending = set(); s.candle_pending = {}
        s.symbols = [self.symbol]; s.allowed_from = {}; s.async_setup_cache = {}
        s.minutes = {self.symbol: [Candle(self.clock//60000*60000-60000, 100, 110, 90, 100)]}
        s.seconds = {self.symbol: list(self.bars)}
        s.now = lambda: self.clock; s.synchronized = lambda: True
        s.current_setup = lambda symbol: (copy.deepcopy(self.setup), 'synthetic fixed setup', [])
        s.record_manual_candidate = lambda *a: None
        s.freeze_event = lambda *a: {'diagnostic_stub': True}
        s.event = lambda *a: None
        self.reasons = []; self.errors = []; self.computed = []
        s.reason = lambda symbol, reason: self.reasons.append(reason)
        s.runtime_error = lambda scope, exc: self.errors.append(repr(exc))
        s.scan_queue = asyncio.Queue(); s.scan_queued = set()
        s.db = sqlite3.connect(':memory:')
        s.db.executescript('CREATE TABLE signals(id INTEGER PRIMARY KEY,symbol,setup_id,t,payload,delivery,UNIQUE(symbol,setup_id)); CREATE TABLE observation_inputs(table_name,record_id,payload);')
        self.original_calc = s.calculate_snapshot
        def calc(minutes, bars15, rules, cached):
            # Only higher-timeframe setup discovery is mocked. Actual entry formula.
            with patch.dict(ns, setup_7m=lambda *a: (copy.deepcopy(self.setup), 'fixed fixture')):
                result = self.original_calc(minutes, bars15, rules, cached)
            self.computed.append({'last_bar_open': bars15[-1].t, 'positive': result[1][2] is not None})
            return result
        s.calculate_snapshot = calc
        self.worker = None

    async def asyncTearDown(self):
        if self.worker:
            self.worker.cancel()
            try: await self.worker
            except asyncio.CancelledError: pass
        assert not self.errors, self.errors
        self.s.db.close()

    def append_next(self):
        last = self.s.seconds[self.symbol][-1]
        self.s.seconds[self.symbol].append(Candle(last.t+15000,last.c,last.c+.05,last.c-.05,last.c,1))
        self.clock += 15000

    async def drain(self):
        self.worker = asyncio.create_task(self.s.scan_worker())
        await asyncio.wait_for(self.s.scan_queue.join(), 3)

    def report(self, expected_signals):
        rows = self.s.db.execute('SELECT t,payload FROM signals').fetchall()
        assert len(rows) == expected_signals, (rows,self.computed,self.reasons)
        accounting = self.s.scan_observe('snapshot')
        assert not accounting.get('instrumentation_errors'), accounting
        if 'queued_prefix' in self._testMethodName:
            assert accounting['outcomes'].get('superseded_before_start') == 1, accounting
        if 'inflight_positive' in self._testMethodName:
            assert accounting['outcomes'].get('discarded_after_compute') == 1, accounting
        if 'minute_only' in self._testMethodName or 'repeated_identical' in self._testMethodName:
            assert accounting['retained'] == 1 and accounting['rows'][0]['attempts'] == 2, accounting
        RESULTS.append({'accounting':accounting, 'test':self._testMethodName,'computed':self.computed,
                        'recorded_trigger_close_at':[r[0] for r in rows],
                        'queue_remaining':self.s.scan_queue.qsize(),'reasons':self.reasons,
                        'actual_signal_count':len(rows),'expected_signal_count':expected_signals})

    async def test_control_timely_prefix_records_one_trigger(self):
        self.s.queue_symbol(self.symbol); await self.drain(); self.report(1)

    async def test_queued_prefix_is_superseded_before_worker_starts(self):
        self.s.queue_symbol(self.symbol)
        self.append_next(); self.s.queue_symbol(self.symbol)
        self.assertEqual(self.s.scan_queue.qsize(),1)
        await self.drain(); self.report(0)
        self.assertEqual([x['last_bar_open'] for x in self.computed],[900000])

    async def gated_update(self, update):
        calculated = asyncio.Event(); release = asyncio.Event(); first = True
        real_to_thread = asyncio.to_thread
        async def delayed_result(func,*args):
            nonlocal first
            result = await real_to_thread(func,*args)
            if first:
                first=False; calculated.set(); await release.wait()
            return result
        proxy = types.SimpleNamespace(to_thread=delayed_result,wait_for=asyncio.wait_for,
                  TimeoutError=asyncio.TimeoutError,CancelledError=asyncio.CancelledError)
        with patch.dict(ns,asyncio=proxy):
            self.s.queue_symbol(self.symbol)
            self.worker=asyncio.create_task(self.s.scan_worker())
            await asyncio.wait_for(calculated.wait(),3)
            update(); self.s.queue_symbol(self.symbol); release.set()
            await asyncio.wait_for(self.s.scan_queue.join(),3)

    async def test_inflight_positive_is_discarded_then_next_prefix_has_no_cross(self):
        await self.gated_update(self.append_next)
        self.report(0)
        self.assertEqual([x['positive'] for x in self.computed],[True,False])
        self.assertTrue(any('Данные обновились' in x for x in self.reasons))

    async def test_minute_only_update_retries_same_trigger_and_recovers(self):
        def update():
            old=self.s.minutes[self.symbol][-1]
            self.s.minutes[self.symbol][-1]=Candle(old.t,old.o,old.h,old.l,old.c+.01)
        await self.gated_update(update); self.report(1)
        self.assertEqual([x['positive'] for x in self.computed],[True,True])

    async def test_repeated_identical_prefix_deduplicates_sqlite_signal(self):
        await self.s.evaluate_async(self.symbol)
        await self.s.evaluate_async(self.symbol)
        self.report(1)

    async def test_rules_change_discards_inflight_positive_and_retries(self):
        def update(): self.s.config['rules']['min_rr']=1000
        await self.gated_update(update); self.report(0)
        self.assertEqual([x['positive'] for x in self.computed],[True,False])

    async def test_observation_failure_does_not_change_signal(self):
        class Broken:
            def register(self,*a,**k): raise RuntimeError('injected observation failure')
        self.s.scan_observation = Broken()
        self.s.queue_symbol(self.symbol)
        await self.drain()
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0],1)
        self.assertGreater(self.s.scan_observation_errors,0)

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(PrefixSchedulerTests)
    outcome=unittest.TextTestRunner(verbosity=2).run(suite)
    artifact={'scope':'AST-extracted actual scheduler/evaluate + actual entry formula + SQLite; mocked fixed setup and observation sink; deterministic ordering, not load benchmark',
              'python':sys.version,'tests_run':outcome.testsRun,'failures':len(outcome.failures),'errors':len(outcome.errors),
              'source_hashes':{n:hashlib.sha256(ROOT.joinpath(n).read_bytes()).hexdigest() for n in ['server.py','engine.py','divergence.py','p3_assessment.py','test_engine.py']},
              'methods':{n.name:{'first_line':n.lineno,'last_line':n.end_lineno,'ast_sha256':hashlib.sha256(ast.dump(n).encode()).hexdigest()} for n in selected},
              'results':RESULTS,'market_performance_claim':False}
    OUT.write_text(json.dumps(artifact,ensure_ascii=False,indent=2)+'\n')
    sys.exit(not outcome.wasSuccessful())
