"""Synthetic conformance only. Real detector, native worker/finalizer, no sends."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import patch
from engine import Candle
from scan_admission import Admission
from research_pipeline import ResearchScanner, deny_network
from test_engine_release import complete_market

class NativeResearch(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.s=ResearchScanner(self.root/'db',self.root/'audit.jsonl',symbol='X',virtual_now_ms=0)
        m,f=complete_market();shift=10*86400000
        m=[replace(c,t=c.t+shift) for c in m];f=[replace(c,t=c.t+shift) for c in f]
        first=m[0];extra=4500-len(m)
        self.minutes=[Candle(first.t-(extra-i)*60000,110,110.1,109.9,110,4) for i in range(extra)]+m
        self.fine=f;self.T=f[-1].t+15000
        self.s.set_clock(self.T+3000)
    async def asyncTearDown(self):
        await self.s.close();self.tmp.cleanup()
    def seed(self,minutes=None,fine=None):
        self.s.put('X',60,self.minutes if minutes is None else minutes)
        self.s.put('X',15,(self.fine if fine is None else fine)[-1200:])
        self.s.ready.add('X')
    def rows(self,kind=None):
        rows=[json.loads(s) for s in (self.root/'audit.jsonl').read_text().splitlines()]
        return [r for r in rows if kind is None or r['kind']==kind]
    async def run_ticket(self):
        self.s.queue_symbol('X')
        task=asyncio.create_task(self.s.scan_worker())
        try: await asyncio.wait_for(self.s.scan_queue.join(),10)
        finally: task.cancel();await asyncio.gather(task,return_exceptions=True)
    async def test_positive_real_detector_worker_and_paired_rr(self):
        self.seed();self.assertIsNone(self.s.warmup('X',self.s.capture_entry_context('X')))
        _,a=self.s.calculate_snapshot(self.minutes,self.fine,self.s.config['rules'],None)
        self.assertIsNotNone(a[2],a[3]);e=a[2]
        # Price remains inside frozen bracket but R/R has decayed below minimum.
        q=e['target']-(e['target']-e['stop'])*.15
        self.s.observe_quote(q-.0001,q)
        with deny_network(): await self.run_ticket()
        pairs=self.rows('shadow_pair');self.assertEqual(len(pairs),1)
        p=pairs[0];self.assertTrue(p['baseline_eligible'],p)
        self.assertEqual(p['economics'][0]['result']['state'],'rejected')
        self.assertIsNone(p['send_ns']);self.assertIsNone(p['mtf_end_ns'])
        ticket=self.rows('admission')[0]['ticket_id']
        self.assertEqual(p['ticket_id'],ticket)
        self.assertTrue(any(r['ticket_id']==ticket for r in self.rows('detector_start')))
        self.assertEqual(self.rows('terminal')[-1]['state'],'persisted_positive')
        self.assertEqual(self.s.db.execute('SELECT delivery FROM signals').fetchone()[0],'off')
    async def test_positive_native_trade_finalizer_to_worker(self):
        # Feed the last complete minute through native trade(), not put(15).
        self.seed(fine=self.fine[:-4]);self.s.virtual_now_ms=self.T-60000
        for c in self.fine[-4:]:
            self.s.set_clock(c.t+14000)
            for i,p in enumerate((c.o,c.h,c.l,c.c)):
                self.s.trade(dict(s='X',T=c.t+i*1000,p=str(p),v='.25'))
        self.s.set_clock(self.T+3000)
        self.s.shards={0:dict(connected=True,last=time.monotonic(),symbols=['X'])}
        self.s.observe_quote(self.fine[-1].c-.0001,self.fine[-1].c+.0001)
        with deny_network():
            await self.s.start_core()
            for _ in range(50):
                if self.rows('shadow_pair'):break
                await asyncio.sleep(.05)
        self.assertEqual(len(self.rows('shadow_pair')),1,self.rows('terminal'))
        self.assertEqual(self.s.seconds['X'][-1],self.fine[-1])
    async def test_insufficient_history_unknown_not_negative(self):
        self.seed(minutes=self.minutes[-500:]);await self.run_ticket()
        self.assertEqual(self.rows('terminal')[-1]['reason'],'minute_tail_incomplete')
        self.assertEqual(self.rows('shadow_pair'),[])
        self.assertEqual(self.rows('detector_start'),[])
    async def test_minute_gap_and_fine_gap_block(self):
        self.seed();c=self.s.capture_entry_context('X');a=c['slice']
        for attr,why in [('minutes','minute_tail_gap_or_invalid'),('seconds','fine_tail_incomplete')]:
            rows=list(getattr(a,attr));rows.pop(-10)
            if attr=='minutes':rows.insert(0,replace(rows[0],t=rows[0].t-60000))
            bad={**c,'slice':replace(a,**{attr:tuple(rows)})}
            self.assertEqual(self.s.warmup('X',bad),why)
    async def test_duplicate_unordered_and_lookahead_cannot_bypass_context(self):
        self.seed();c=self.s.capture_entry_context('X');T=c['slice'].trigger_close_ms
        # Put sorts/deduplicates; a correction updates revision identity.
        self.s.put('X',60,[self.minutes[-2],self.minutes[-2]])
        self.assertEqual(len(self.s.minutes['X']),4500)
        self.s.put('X',60,[Candle(T,100,101,99,100,1)])
        selected=self.s.capture_entry_context('X')['slice']
        self.assertTrue(all(x.t+60000<=T for x in selected.minutes))
        # Cache eviction due to future data loses full historical tail: unknown.
        self.assertEqual(self.s.warmup('X',self.s.capture_entry_context('X')),'minute_tail_incomplete')
    async def test_reset_requires_full_new_fine_tail_and_clears_quote(self):
        self.seed();self.s.observe_quote(100,101);self.s.reset_research('stream_disconnect')
        self.assertIsNone(self.s.quote)
        await self.run_ticket()
        self.assertEqual(self.rows('terminal')[-1]['state'],'unknown')
    async def test_stale_or_missing_quote_is_unknown_on_positive(self):
        self.seed();self.s.observe_quote(100,101,receive_mono_ns=time.monotonic_ns()-3000000000)
        await self.run_ticket();p=self.rows('shadow_pair')[0]
        self.assertEqual(p['economics'][0]['result']['state'],'unknown')
        self.assertEqual(p['economics'][0]['result']['reason'],'stale_or_reset_quote')
    async def test_missing_quote_on_positive(self):
        self.seed();await self.run_ticket()
        self.assertEqual(self.rows('shadow_pair')[0]['economics'][0]['result']['reason'],'missing_quote')
    async def test_unsafe_paths_explicitly_forbidden(self):
        for coro in (self.s.start(),self.s.get('/v5/order/create'),self.s.telegram('x'),self.s.notifier(),
                     self.s.enrich_notification_liquidity({},'signals',1)):
            with self.assertRaises(RuntimeError):await coro
        with deny_network():
            with self.assertRaises(RuntimeError): socket.getaddrinfo('example.com',443)
            with socket.socket() as s:
                with self.assertRaises(RuntimeError):s.connect(('1.1.1.1',443))
    async def test_quote_validation(self):
        for b,a in [(101,100),(float('nan'),1),(0,1),(True,2)]:self.assertFalse(self.s.observe_quote(b,a))
        self.assertFalse(self.s.observe_quote(1,2,receive_mono_ns=time.monotonic_ns()+1000000000))
    async def test_superseded_ticket_identity_and_prefix_are_separate(self):
        self.seed();self.s.queue_symbol('X');self.s.queue_symbol('X')
        rows=self.rows('admission')
        self.assertNotEqual(rows[0]['ticket_id'],rows[1]['ticket_id'])
        self.assertEqual(rows[0]['prefix_id'],rows[1]['prefix_id'])
        self.assertEqual(rows[1]['replaces_ticket_id'],rows[0]['ticket_id'])
    async def test_native_freshness_guard_preserved(self):
        self.seed();self.s.set_clock(self.T+21000);await self.run_ticket()
        self.assertFalse(self.rows('shadow_pair'))
        self.assertFalse(self.rows('detector_start'))
    async def test_new_directory_only(self):
        with self.assertRaises(ValueError):ResearchScanner(self.root/'db',self.root/'other.jsonl',symbol='X',virtual_now_ms=0)

if __name__=='__main__':unittest.main(verbosity=2)
