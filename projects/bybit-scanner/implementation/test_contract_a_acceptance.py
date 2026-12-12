"""Real detector on synthetic complete raw market; no setup/entry stubs."""
import asyncio
import copy
from dataclasses import replace
import json
import tempfile
import threading
import time
import unittest
from unittest.mock import AsyncMock, patch
import server
from engine import Candle
from test_engine_release import complete_market
from temporal_slice import TemporalUnknown

class ContractA(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=server.Scanner(self.tmp.name)
        self.s.config['manual_candidates_enabled']=False
        self.s.symbols=['X'];self.s.ready.add('X')
        self.s.offset=0;self.s.last_sync=time.monotonic()
        self.minutes,self.seconds=complete_market()
        self.T=self.seconds[-1].t+15000
        self.s.now=lambda:self.T+3000
    async def asyncTearDown(self):
        await self.s.close();self.tmp.cleanup()
    def ingest(self, minutes=None, seconds=None):
        self.s.put('X',60,self.minutes if minutes is None else minutes)
        self.s.put('X',15,self.seconds if seconds is None else seconds)
    def signal(self):
        row=self.s.db.execute('SELECT payload FROM signals').fetchone()
        return json.loads(row[0]) if row else None
    async def test_real_sync_async_both_directions_and_midnight_match_oracle(self):
        for direction in ('long','short'):
            for midnight in (False,True):
                for asynchronous in (False,True):
                    with self.subTest(direction=direction,midnight=midnight,async_=asynchronous):
                        self.s.db.execute('DELETE FROM signals');self.s.minutes.clear();self.s.seconds.clear();self.s.temporal_revisions.clear()
                        self.minutes,self.seconds=complete_market(direction,midnight)
                        self.T=self.seconds[-1].t+15000;self.ingest()
                        ctx=self.s.capture_entry_context('X');a=ctx['slice']
                        _,analysis=self.s.calculate_snapshot(a.minutes,a.seconds,ctx['rules'],None)
                        self.assertIsNotNone(analysis[2],analysis[3])
                        if asynchronous:await self.s.evaluate_async('X')
                        else:self.s.evaluate('X')
                        event=self.signal();self.assertIsNotNone(event,self.s.reasons)
                        for key in ('entry','stop','target','time','setup_id','p3','trigger_evidence'):
                            self.assertEqual(event[key],json.loads(json.dumps(analysis[2][key])))
                        self.assertLessEqual(event['temporal_contract']['max_usable_mono_ns'],event['temporal_contract']['decision_mono_ns'])
    async def test_future_minute_cannot_leak_into_setup_atr_sl_rr(self):
        self.ingest();self.s.evaluate('X');before=self.signal();self.assertIsNotNone(before)
        self.s.db.execute('DELETE FROM signals')
        # A closed minute in the live cache but beyond T; decision processing
        # still inside existing freshness limits. Contract A must exclude it.
        future=Candle(self.T,999,1000,1,999,1);self.s.put('X',60,[future]);self.s.now=lambda:self.T+63000
        # Keep the unchanged 15s freshness rule: test pure selected calculation,
        # not delivery of an aged event.
        c=self.s.capture_entry_context('X');self.assertNotIn(future,c['slice'].minutes)
        _,a=self.s.calculate_snapshot(c['slice'].minutes,c['slice'].seconds,c['rules'],None)
        for key in ('entry','stop','target','time','setup_id'):self.assertEqual(before[key],a[2][key])
    async def test_async_aba_correction_rejects_even_identical_final_ohlc(self):
        self.ingest();entered=threading.Event();release=threading.Event();real=self.s.calculate_snapshot
        def blocked(*a):
            entered.set()
            if not release.wait(5):raise AssertionError('worker timeout')
            return real(*a)
        with patch.object(self.s,'calculate_snapshot',side_effect=blocked):
            task=asyncio.create_task(self.s.evaluate_async('X'))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait,5))
                c=self.minutes[-1];self.s.put('X',60,[replace(c,v=c.v+1)]);self.s.put('X',60,[c])
            finally:release.set()
            await task
        self.assertIsNone(self.signal());self.assertEqual(self.s.scan_queue.qsize(),1)
    async def test_rest_warm_db_reload_never_certifies_archived_15s(self):
        self.ingest();self.s.db.commit();await self.s.close()
        self.s=server.Scanner(self.tmp.name);self.s.symbols=['X'];self.s.now=lambda:self.T+3000
        self.s.fetch_klines=AsyncMock(return_value=self.minutes)
        await self.s.warm('X')
        with self.assertRaises(TemporalUnknown):self.s.capture_entry_context('X')
        self.s.put('X',15,self.seconds)
        self.assertEqual(self.s.capture_entry_context('X')['slice'].trigger_close_ms,self.T)
    async def test_stream_reset_and_capacity_unknown_fail_closed(self):
        self.ingest();c=self.s.capture_entry_context('X');self.s.invalidate_streams(['X'])
        self.assertFalse(self.s.entry_context_current('X',c))
        with self.assertRaises(TemporalUnknown):self.s.capture_entry_context('X')
        self.s.allowed_from.clear();index=self.s.temporal_revisions['X'];index.rows.pop(next(iter(index.rows)))
        with self.assertRaises(TemporalUnknown):self.s.capture_entry_context('X')
    async def test_put_invalid_nonflat_zero_volume_not_certified(self):
        self.ingest();c=self.minutes[-1];self.s.put('X',60,[replace(c,v=0)])
        with self.assertRaises(TemporalUnknown):self.s.capture_entry_context('X')

    async def test_invalid_then_original_revision_invalidates_inflight(self):
        self.ingest();context=self.s.capture_entry_context('X');c=self.minutes[-1]
        self.s.put('X',60,[replace(c,v=0)]);self.s.put('X',60,[c])
        self.assertFalse(self.s.entry_context_current('X',context))
