"""Targeted synthetic integration; no network, process start or notifications."""
import copy
import json
import time
import unittest
from unittest.mock import patch
from collections import Counter
import server
from engine import Candle, DEFAULT_RULES
from temporal_slice import ObservedRevisions, TemporalUnknown
import test_manual_candidates as fixtures

class ContextTests(unittest.TestCase):
    def setUp(self):
        self.s = s = server.Scanner.__new__(server.Scanner)
        self.m = Candle(0,1,2,0,1,1)
        self.future = Candle(60000,1,9,0,1,1)
        self.sec = Candle(45000,1,2,0,1,1)
        s.minutes = {'X':[self.m, self.future]}
        s.seconds = {'X':[self.sec]}
        s.allowed_from = {}
        s.temporal_generation = Counter()
        s.config = {'rules':copy.deepcopy(DEFAULT_RULES)}
        self.index = ObservedRevisions(5700)
        s.temporal_revisions = {'X':self.index}
        for tf, c in [(60,self.m),(60,self.future),(15,self.sec)]:
            self.index.observe('X',tf,c,usable_mono_ns=1)

    def test_exact_event_slice_excludes_future_minute(self):
        c = self.s.capture_entry_context('X')
        self.assertEqual(c['slice'].minutes,(self.m,))
        self.assertEqual(c['slice'].trigger_close_ms,60000)
        self.assertTrue(self.s.entry_context_current('X',c))

    def test_unknown_archive_blocks(self):
        self.index.rows.clear()
        with self.assertRaises(TemporalUnknown):self.s.capture_entry_context('X')

    def test_generation_rule_and_revision_updates_invalidate(self):
        c = self.s.capture_entry_context('X')
        self.s.temporal_generation['X'] += 1
        self.assertFalse(self.s.entry_context_current('X',c))
        self.s.temporal_generation['X'] -= 1
        self.s.config['rules']['min_rr'] += 1
        self.assertFalse(self.s.entry_context_current('X',c))

    def test_correction_away_and_back_is_not_same_knowledge(self):
        c = self.s.capture_entry_context('X');D=c['slice'].decision_mono_ns
        self.index.observe('X',60,Candle(0,1,3,0,1,1),usable_mono_ns=D+1)
        self.index.observe('X',60,self.m,usable_mono_ns=D+2)
        self.assertFalse(self.s.entry_context_current('X',c))

    def test_replaced_clock_domain_invalidates_inflight(self):
        c = self.s.capture_entry_context('X')
        self.s.temporal_revisions.clear()
        self.assertFalse(self.s.entry_context_current('X',c))

    def test_clock_regression_unknown_not_signal(self):
        with patch('server.time.monotonic_ns',return_value=0):
            with self.assertRaises(TemporalUnknown):self.s.capture_entry_context('X')
        self.assertFalse(self.s.temporal_revisions)

class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await fixtures.ManualCandidateTests.asyncSetUp(self)
        self.s.temporal_revisions.clear()
    async def asyncTearDown(self):await fixtures.ManualCandidateTests.asyncTearDown(self)

    def certify_fixture(self):
        index=ObservedRevisions(5700);self.s.temporal_revisions['EULUSDT']=index
        for tf,bars in [(60,self.s.minutes['EULUSDT']),(15,self.s.seconds['EULUSDT'])]:
            for c in bars:index.observe('EULUSDT',tf,c,usable_mono_ns=time.monotonic_ns())

    async def test_sync_supplied_analysis_cannot_bypass_unknown(self):
        self.s.evaluate('EULUSDT',analysis=(self.setup,'fake',{'fake':1},'fake'))
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0],0)
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM manual_candidates').fetchone()[0],1)

    async def test_sync_entry_freezes_selected_inputs(self):
        self.certify_fixture()
        with patch('server.setup_7m',return_value=(copy.deepcopy(self.setup),'fixture')):
            self.s.evaluate('EULUSDT')
        row=self.s.db.execute('SELECT payload FROM signals').fetchone()
        self.assertIsNotNone(row)
        event=json.loads(row[0]); contract=event['temporal_contract']
        self.assertLessEqual(contract['max_usable_mono_ns'],contract['decision_mono_ns'])
        frozen=json.loads(self.s.db.execute("SELECT payload FROM observation_inputs WHERE table_name='signals'").fetchone()[0])
        self.assertTrue(all(c['t']+60000<=contract['trigger_close_ms'] for c in frozen['setup_bars']))

    async def test_async_unknown_does_not_run_worker(self):
        with patch.object(self.s,'calculate_snapshot',side_effect=AssertionError('bypass')):
            await self.s.evaluate_async('EULUSDT')
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0],0)
