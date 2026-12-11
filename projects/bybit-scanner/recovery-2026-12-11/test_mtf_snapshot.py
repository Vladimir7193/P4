"""Offline observational integration. Synthetic fixtures, no strategy tuning."""
import asyncio
import copy
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import mtf_snapshot as snap
import server
from engine import Candle, aggregate
from event_contract import project
from test_mtf_liquidity import fixture, history
import test_manual_candidates as candidate_fixture


def capture(histories=None, price=90, direction='long', now=None, recent=()):
    histories0, now0 = fixture()
    return snap.capture(histories0 if histories is None else histories, price, direction,
        now0 if now is None else now, recent,
        reference={'basis': 'synthetic'}, acquisition={'60': {'source': 'fixture'}},
        recent_sources=[{'source': 'fixture', 'duration_ms': 15000} for _ in recent], captured_at=now0)


def evidence(snapshot=None):
    s = capture() if snapshot is None else snapshot
    result = server.analyze_liquidity(*snap.call_arguments(s))
    return snap.assessment(s, result, 'calculated', completed_at=1)


def database(path=':memory:'):
    db = sqlite3.connect(path)
    for table in ('signals', 'manual_candidates'):
        db.execute(f'CREATE TABLE {table}(id INTEGER PRIMARY KEY,payload TEXT)')
        db.execute(f'INSERT INTO {table} VALUES(1,?)', ('{"legacy":true}',))
    db.commit()
    snap.init_schema(db)
    return db


class SnapshotTests(unittest.TestCase):
    def test_differential_exact_call_matrix(self):
        base, now = fixture()
        cases = [base, {}, {60: [], 240: []},
                 {60: list(reversed(base[60])), 240: base[240]},
                 {60: base[60]+base[60][-1:], 240: base[240]},
                 {60: [replace(base[60][0], h=float('nan'))]+base[60][1:], 240: base[240]},
                 {**base, 60: base[60]+[replace(base[60][-1], t=now+3600000)]}]
        for h in cases:
            for direction in ('long', 'short', 'invalid'):
                for price in (90, 110, 100, None, float('nan')):
                    for as_of in (now, now-1):
                        with self.subTest(case=len(h), direction=direction, price=price, as_of=as_of):
                            recent = [Candle(now-15000, 100, 101, 90, 100)]
                            expected = server.analyze_liquidity(h, price, direction, as_of, recent)
                            s = capture(h, price, direction, as_of, recent)
                            e = snap.assessment(s, expected, 'calculated', completed_at=now)
                            self.assertEqual(snap.pack(snap.replay(json.loads(snap.canonical(e)))), snap.pack(expected))

    def test_mutation_after_capture_does_not_change_input(self):
        histories, _ = fixture()
        source = [{'source': 'seconds_cache', 'duration_ms': 15000}]
        recent = [SimpleNamespace(t=1, o=100, h=101, l=99, c=100)]
        s = snap.capture(histories, 90, 'long', 1, recent, reference=None,
            acquisition={}, recent_sources=source, captured_at=1)
        encoded = snap.canonical(s)
        histories[60].clear(); recent[0].c=999; source[0]['duration_ms']=1
        self.assertEqual(snap.canonical(s), encoded)
        args = snap.call_arguments(s); args[4][0].c=42
        self.assertEqual(snap.canonical(s), encoded)

    def test_tamper_code_constants_schema_and_result_rejected(self):
        for field in ('inputs', 'result', 'schema', 'algorithm'):
            e = evidence()
            if field == 'inputs': e['snapshot']['inputs']['price']=91
            elif field == 'result': e['result']['status']='outside'
            elif field == 'schema': e['schema']='unsupported'
            else: e['snapshot']['algorithm']['module_sha256']='bad'
            with self.assertRaises(ValueError): snap.replay(e)
        e = evidence(); e['snapshot']['algorithm']['constants']['LEFT']=999
        e['snapshot']['input_sha256']=snap.digest({k:v for k,v in e['snapshot'].items() if k!='input_sha256'})
        e['assessment_sha256']=snap.digest({k:v for k,v in e.items() if k!='assessment_sha256'})
        with self.assertRaisesRegex(ValueError,'algorithm'): snap.replay(e)
        e = evidence(); e['result']['status']='outside'
        e['assessment_sha256']=snap.digest({k:v for k,v in e.items() if k!='assessment_sha256'})
        with self.assertRaisesRegex(ValueError,'replay result'): snap.replay(e)

    def test_operational_failure_never_replayed_as_empty_formula(self):
        e = snap.assessment(None, {'status':'unavailable'}, 'operational_timeout', completed_at=1)
        snap.verify(e)
        with self.assertRaisesRegex(ValueError,'operational'): snap.replay(e)

    def test_missing_duration_metadata_and_noninteger_tf_rejected(self):
        with self.assertRaises(ValueError):
            snap.capture({'60':[]},90,'long',1,[],reference=None,acquisition={},recent_sources=[],captured_at=1)
        with self.assertRaises(ValueError):
            snap.capture({},90,'long',1,[Candle(0,1,1,1,1)],reference=None,acquisition={},recent_sources=[],captured_at=1)


class StorageTests(unittest.TestCase):
    def test_additive_idempotent_migration_legacy_and_immutable(self):
        db = database(); snap.init_schema(db)
        self.assertEqual(db.execute('SELECT payload FROM signals').fetchone()[0],'{"legacy":true}')
        e=evidence(); data=snap.persist(db,'signals',1,{'mtf_liquidity':e['result']},e);db.commit()
        self.assertEqual(data['mtf_assessment']['assessment_sha256'],e['assessment_sha256'])
        with self.assertRaises(sqlite3.IntegrityError): db.execute("UPDATE mtf_assessment_inputs SET payload='bad'")
        db.rollback()
        with self.assertRaises(ValueError): snap.persist(db,'signals',1,{},e)
        self.assertEqual(snap.replay(snap.export_rows(db)[0]['evidence']),e['result']);db.close()

    def test_crash_before_commit_loses_both_after_commit_keeps_both(self):
        with tempfile.TemporaryDirectory() as d:
            path=str(Path(d)/'test.sqlite3');db=database(path)
            snap.persist(db,'signals',1,{'mtf_liquidity':evidence()['result']},evidence())
            db.close()  # implicit rollback = simulated process loss before commit
            db=sqlite3.connect(path)
            self.assertEqual(snap.export_rows(db),[])
            self.assertEqual(json.loads(db.execute('SELECT payload FROM signals').fetchone()[0]),{'legacy':True})
            snap.persist(db,'signals',1,{'mtf_liquidity':evidence()['result']},evidence());db.commit();db.close()
            db=sqlite3.connect(path)
            row=snap.export_rows(db)[0]; snap.replay(row['evidence'])
            payload=json.loads(db.execute('SELECT payload FROM signals').fetchone()[0])
            self.assertEqual(payload['mtf_assessment']['assessment_sha256'],row['evidence']['assessment_sha256']);db.close()

    def test_write_failure_rolls_back_result_and_inputs(self):
        db=database();db.execute("CREATE TRIGGER fail_mtf BEFORE UPDATE ON signals BEGIN SELECT RAISE(ABORT,'injected'); END;")
        with self.assertRaises(sqlite3.IntegrityError): snap.persist(db,'signals',1,{},evidence())
        self.assertEqual(snap.export_rows(db),[])
        self.assertEqual(json.loads(db.execute('SELECT payload FROM signals').fetchone()[0]),{'legacy':True});db.close()

    def test_retention_size_bound_delete_id_reuse_and_no_orphan(self):
        db=database()
        with patch.object(snap,'MAX_ROWS',2):
            for i in range(1,5):
                db.execute('INSERT OR IGNORE INTO signals VALUES(?,?)',(i,'{}'))
                snap.persist(db,'signals',i,{},evidence());db.commit()
            self.assertEqual([r['record_id'] for r in snap.export_rows(db)],[3,4])
        db.execute('DELETE FROM signals WHERE id=4');db.commit()
        self.assertEqual([r['record_id'] for r in snap.export_rows(db)],[3])
        db.execute('INSERT INTO signals VALUES(4,?)',('{}',));db.commit()
        snap.persist(db,'signals',4,{},evidence());db.commit()
        with patch.object(snap,'MAX_PAYLOAD_BYTES',1):
            result=snap.persist(db,'manual_candidates',1,{},evidence());db.commit()
            self.assertEqual(result['mtf_assessment']['capture'],'not_stored_size_limit')
        with self.assertRaises(ValueError): snap.persist(db,'signals',999,{},evidence())
        self.assertEqual(len(snap.export_rows(db)),2);db.close()


class IntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self): await candidate_fixture.ManualCandidateTests.asyncSetUp(self)
    async def asyncTearDown(self): await candidate_fixture.ManualCandidateTests.asyncTearDown(self)

    def create(self):
        h, now=fixture(); self.clock=now
        self.s.liquidity_history={('EULUSDT',tf):list(bars) for tf,bars in h.items()}
        self.s.record_manual_candidate('EULUSDT',self.setup)
        ident,payload=self.s.db.execute('SELECT id,payload FROM manual_candidates').fetchone()
        return ident,json.loads(payload)

    async def test_integrated_formula_parity_immutable_inputs_and_repeat_skip(self):
        ident,data=self.create(); data['mtf_reference_price']=90
        real=server.analyze_liquidity; observed={}
        def calculate(*args):
            # Arguments are detached even if cache changes before worker executes.
            self.s.liquidity_history[('EULUSDT',60)].clear()
            observed['result']=real(*args); return observed['result']
        with patch('server.analyze_liquidity',side_effect=calculate):
            await self.s._enrich_notification_liquidity(data,'manual_candidates',ident)
        e=snap.export_rows(self.s.db)[0]['evidence']
        self.assertEqual(data['mtf_liquidity'],observed['result'])
        self.assertEqual(snap.replay(e),observed['result'])
        self.assertEqual(len(e['snapshot']['inputs']['histories']['60']),80)
        self.assertEqual(e['snapshot']['acquisition']['60']['source'],'liquidity_history_cache')
        for b,src in zip(e['snapshot']['inputs']['recent_bars'], e['snapshot']['recent_sources']):
            self.assertLessEqual(b['t']+src['duration_ms'],self.clock)
        with patch('server.analyze_liquidity',side_effect=AssertionError('must not recalculate')):
            await self.s._enrich_notification_liquidity(data,'manual_candidates',ident)
        self.assertEqual(len(snap.export_rows(self.s.db)),1)

    async def test_no_session_formula_unavailable_is_calculated_not_operational(self):
        ident,data=self.create();self.s.liquidity_history={};self.s.mtf_bars={}
        await self.s._enrich_notification_liquidity(data,'manual_candidates',ident)
        e=snap.export_rows(self.s.db)[0]['evidence']
        self.assertEqual(e['outcome'],'calculated')
        self.assertEqual(snap.replay(e)['status'],'unavailable')
        self.assertEqual(e['snapshot']['acquisition']['60']['source'],'no_session')

    async def test_timeout_category_not_replayed_and_no_secret_exception_text(self):
        ident,data=self.create();self.s.liquidity_history={};self.s.session=SimpleNamespace()
        self.s.fetch_klines=AsyncMock(side_effect=TimeoutError('https://SECRET-CREDENTIAL@host'))
        await self.s._enrich_notification_liquidity(data,'manual_candidates',ident)
        self.s.session=None
        e=snap.export_rows(self.s.db)[0]['evidence']
        self.assertEqual(e['outcome'],'operational_timeout');self.assertIsNone(e['snapshot'])
        self.assertNotIn('SECRET',snap.canonical(e))
        with self.assertRaises(ValueError):snap.replay(e)

    async def test_failure_after_call_records_operational_not_fake_formula(self):
        ident,data=self.create()
        with patch('server.analyze_liquidity',side_effect=RuntimeError('secret')):
            await self.s._enrich_notification_liquidity(data,'manual_candidates',ident)
        e=snap.export_rows(self.s.db)[0]['evidence']
        self.assertEqual(e['outcome'],'operational_error');self.assertIsNotNone(e['snapshot'])
        with self.assertRaises(ValueError):snap.replay(e)

    async def test_distinct_anchors_midnight_and_native_legacy_null(self):
        symbol='EULUSDT';self.clock=13*86400000+6*60000+3000
        start=13*86400000-20*60000
        self.s.minutes[symbol]=[Candle(t,100,111,89,90 if t==self.clock//60000*60000-60000 else 100)
            for t in range(start,self.clock//60000*60000,60000)]
        self.s.record_manual_candidate(symbol,self.setup)
        row=self.s.records('manual_candidates')[0]
        self.assertEqual(row['mtf_reference']['timeframe_m'],1)
        self.assertEqual(row['mtf_reference']['bar_close_at']-row['setup_last_complete_bar_close_at'],11*60000)
        self.assertEqual(row['observed_times']['bar_close_at'],row['setup_last_complete_bar_close_at'])
        for tf in (15,60,120,240):
            self.s.mtf_bars[(symbol,tf)]=[Candle(0,100,110,90,100)]
            self.s.record_manual_candidate(symbol,dict(self.setup,id=f'native{tf}'),tf)
            row=self.s.records('manual_candidates')[-1]
            self.assertEqual(row['setup_last_complete_bar_close_at'],row['mtf_reference']['bar_close_at'])
        row=project({'time':1,'mtf_reference_price':90},'manual_candidates',99,'off','')
        self.assertIsNone(row['mtf_reference']);self.assertIsNone(row['setup_timeframe_m'])
        self.assertIsNone(row['setup_last_complete_bar_close_at']);self.assertIsNone(row['mtf_assessment'])

    async def test_signal_reference_and_no_complete_7m_unknown(self):
        self.s.evaluate('EULUSDT')
        signal=self.s.records('signals')[0]
        self.assertEqual(signal['mtf_reference']['bar_open_at'],signal['bar_time'])
        self.assertEqual(signal['mtf_reference']['bar_close_at'],signal['time'])
        self.assertEqual(signal['mtf_reference']['price'],signal['entry'])
        self.assertIsNone(signal['setup_last_complete_bar_close_at'])

    async def test_export_and_eviction_availability(self):
        ident,data=self.create()
        await self.s._enrich_notification_liquidity(data,'manual_candidates',ident)
        req=SimpleNamespace(app={'scanner':self.s})
        exported=json.loads((await server.export_evidence(req)).text)
        self.assertEqual(len(exported['mtf_assessments']),1)
        snap.replay(exported['mtf_assessments'][0]['evidence'])
        self.assertEqual(self.s.records('manual_candidates')[0]['mtf_evidence_availability'],'retained')
        self.s.db.execute('DELETE FROM mtf_assessment_inputs');self.s.db.commit()
        self.assertEqual(self.s.records('manual_candidates')[0]['mtf_evidence_availability'],'not_retained')

    async def test_evidence_only_storage_failure_does_not_kill_notification(self):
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
        payload,delivery=self.s.db.execute('SELECT payload,delivery FROM manual_candidates WHERE id=?',(ident,)).fetchone()
        stored=json.loads(payload)
        self.assertEqual(delivery,'sent')
        self.assertEqual(stored['mtf_assessment']['capture'],'not_stored_observation_failure')
        self.assertIsNone(stored['mtf_assessment']['input_sha256'])
        self.assertEqual(snap.export_rows(self.s.db),[])
        self.assertEqual(self.s.records('manual_candidates')[0]['mtf_evidence_availability'],'not_stored_observation_failure')
