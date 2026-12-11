"""Offline synthetic delivery cases. Run via run_offline_tests.py (network denied)."""
import asyncio
import copy
import json
import math
import unittest
from unittest.mock import AsyncMock, patch
from engine import Candle
from stale_delivery import check, retry_delay
import server
import test_manual_candidates as candidate_fixture


def bar(t, lo=99, hi=101):
    return dict(t=t,o=100,h=hi,l=lo,c=100,v=1)

def event(direction='LONG'):
    return dict(time=60000,entry=100,stop=90 if direction=='LONG' else 110,
                target=110 if direction=='LONG' else 90,direction=direction)

class PolicyTests(unittest.TestCase):
    def gate(self,e=None,closed=None,now=78000,partial=(),guards=()):
        return check(e or event(),now=now,closed=[bar(45000),bar(60000)] if closed is None else closed,partial=partial,guards=guards)

    def test_both_sides_inclusive_stop_target_and_both(self):
        for side in ('LONG','SHORT'):
            for lo,hi,expected in ((90,101,'REVOKED_STOP_OBSERVED' if side=='LONG' else 'REVOKED_TARGET_OBSERVED'),(99,110,'REVOKED_TARGET_OBSERVED' if side=='LONG' else 'REVOKED_STOP_OBSERVED'),(90,110,'BOTH_TOUCHED_ORDER_UNKNOWN')):
                with self.subTest(side=side,lo=lo,hi=hi):
                    r=self.gate(event(side),[bar(45000),bar(60000,lo,hi)])
                    self.assertEqual(r['status'],expected)

    def test_trigger_excursion_excluded_tail_explicit(self):
        r=self.gate(closed=[bar(45000,80,120),bar(60000)])
        self.assertEqual(r['status'],'ELIGIBLE_OBSERVED_PREFIX');self.assertTrue(r['tail_unknown'])
        self.assertEqual(r['tail_interval'],[75000,78000])
        r=self.gate(closed=[bar(45000)],now=63000)
        self.assertEqual(r['status'],'ELIGIBLE_OBSERVED_PREFIX')
        self.assertTrue(r['tail_unknown'])

    def test_gap_truncated_duplicate_bad_nan_future(self):
        for bars in ([bar(45000),bar(75000)],[bar(60000)],[bar(45000),bar(60000),bar(60000)],[bar(45000),bar(60000,math.nan,101)],[]):
            with self.subTest(bars=bars): self.assertEqual(self.gate(closed=bars,now=93000)['status'],'HELD_UNKNOWN')
        self.assertEqual(self.gate(now=59000,closed=[])['status'],'HELD_UNKNOWN')

    def test_gap_does_not_hide_positive_veto(self):
        self.assertEqual(self.gate(closed=[bar(45000),bar(75000,90,101)],now=93000)['status'],'REVOKED_STOP_OBSERVED')

    def test_partial_hit_and_invalid_time(self):
        for side in ('LONG','SHORT'):
            p=dict(bar(75000,90,110),first=75001,last=77999)
            self.assertEqual(self.gate(event(side),partial=[p])['status'],'BOTH_TOUCHED_ORDER_UNKNOWN')
        for side in ('LONG','SHORT'):
            for lo,hi in ((90,101),(99,110)):
                r=self.gate(event(side),partial=[dict(bar(75000,lo,hi),first=75001,last=77999)])
                self.assertTrue(r['status'].startswith('REVOKED_'))
        self.assertEqual(retry_delay(90001),90001)
        p['last']=79000
        self.assertEqual(self.gate(partial=[p])['status'],'HELD_UNKNOWN')
        self.assertEqual(self.gate(partial=[dict(bar(45000,80,120),first=45001,last=59000)])['status'],'ELIGIBLE_OBSERVED_PREFIX')

    def test_original_ttl_boundaries_and_guards(self):
        for age in (89999,90000,90001):
            now=60000+age
            bars=[bar(t) for t in range(45000,now//15000*15000,15000)]
            self.assertEqual(self.gate(now=now,closed=bars)['status'],'EXPIRED' if age>90000 else 'ELIGIBLE_OBSERVED_PREFIX')
        self.assertEqual(self.gate(guards=['clock_unknown'])['status'],'HELD_UNKNOWN')
        for v in (-1,0,None,'bad',float('nan'),float('inf')):self.assertGreaterEqual(retry_delay(v),1)

class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await candidate_fixture.ManualCandidateTests.asyncSetUp(self)
        self.s.config['manual_candidates_enabled']=False
        self.s.evaluate('EULUSDT')
        self.ident,self.payload=self.s.db.execute('SELECT id,payload FROM signals').fetchone()
        self.data=json.loads(self.payload)
        self.s.enrich_notification_liquidity=AsyncMock()
        self.s.notify_manual_candidate=AsyncMock()

    async def asyncTearDown(self): await candidate_fixture.ManualCandidateTests.asyncTearDown(self)

    def decision(self):return self.s.baseline_delivery_gate(self.ident,self.data)

    def hit(self):
        d=self.data;t=d['time'];lo=min(d['entry'],d['stop']);hi=max(d['entry'],d['stop'])
        self.clock=t+18000
        self.s.seconds['EULUSDT'].append(Candle(t,d['entry'],hi,lo,d['entry'],1))

    async def run_notifier(self, sends=1):
        real_sleep=asyncio.sleep
        async def sleep(n): await real_sleep(0)
        task=asyncio.create_task(self.s.notifier())
        with patch('server.asyncio.sleep',side_effect=sleep):
            for _ in range(100):
                await real_sleep(0)
                row=self.s.db.execute('SELECT delivery FROM signals').fetchone()[0]
                if row not in ('pending','sending'):break
            task.cancel()
            try:await task
            except asyncio.CancelledError:pass
        return self.s.db.execute('SELECT delivery FROM signals').fetchone()[0]

    async def test_clean_send_and_attempt_identity(self):
        self.assertEqual(await self.run_notifier(),'sent')
        self.assertEqual(self.s.telegram.await_count,1)
        self.assertEqual(self.s.db.execute('SELECT outcome FROM delivery_attempts').fetchone()[0],'sent')
        await self.run_notifier();self.assertEqual(self.s.telegram.await_count,1)

    async def test_hit_during_enrichment_blocks_http(self):
        async def enrich(*a):self.hit()
        self.s.enrich_notification_liquidity.side_effect=enrich
        self.assertEqual(await self.run_notifier(),'revoked');self.s.telegram.assert_not_awaited()

    async def test_terminal_veto_survives_return_price_and_telemetry_exception(self):
        self.hit();self.assertEqual(self.decision()['status'],'REVOKED_STOP_OBSERVED')
        self.s.seconds['EULUSDT'].pop()
        self.assertEqual(self.decision()['status'],'REVOKED_STOP_OBSERVED')
        await self.run_notifier();self.s.telegram.assert_not_awaited()

    async def test_429_rechecks_touch_and_original_ttl(self):
        for cause in ('touch','ttl'):
            with self.subTest(cause=cause):
                self.s.db.execute("DELETE FROM delivery_safety");self.s.db.execute("UPDATE signals SET delivery='pending'");self.s.db.commit()
                self.s.seconds['EULUSDT']=[c for c in self.s.seconds['EULUSDT'] if c.t<self.data['time']]
                self.clock=self.data['time']+3000
                async def send(text):
                    if cause=='touch':self.hit()
                    else:self.clock=self.data['time']+90001
                    return 'pending','429',1
                self.s.telegram=AsyncMock(side_effect=send)
                self.assertIn(await self.run_notifier(),('revoked','expired'))
                self.assertEqual(self.s.telegram.await_count,1)

    async def test_unknown_no_retry_and_diagnostics_do_not_mask_ack(self):
        self.s.telegram=AsyncMock(return_value=('unknown','unknown',0))
        self.assertEqual(await self.run_notifier(),'unknown')
        await self.run_notifier();self.assertEqual(self.s.telegram.await_count,1)

    async def test_optional_observation_failure_does_not_enable_or_duplicate(self):
        self.s.observe=lambda *a,**k: (_ for _ in ()).throw(RuntimeError('diagnostic'))
        self.assertEqual(await self.run_notifier(),'sent')
        await self.run_notifier();self.assertEqual(self.s.telegram.await_count,1)

    async def test_hold_gap_source_change_and_dedup(self):
        self.s.seconds['EULUSDT']=[]
        self.assertEqual(self.decision()['status'],'HELD_UNKNOWN')
        await self.run_notifier();self.s.telegram.assert_not_awaited()
        self.s.allowed_from['EULUSDT']=self.data['time']+15000
        self.assertEqual(self.decision()['status'],'REVOKED_SOURCE_INVALID')
        self.s.db.execute('INSERT OR IGNORE INTO signals(symbol,setup_id,t,payload,delivery) VALUES(?,?,?,?,?)',('EULUSDT',self.data['setup_id'],self.data['time'],self.payload,'pending'))
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0],1)

    async def test_429_clean_retry_new_attempt_same_event(self):
        self.s.telegram=AsyncMock(side_effect=[('pending','429',1),('sent','accepted',0)])
        self.assertEqual(await self.run_notifier(),'sent')
        self.assertEqual(self.s.telegram.await_count,2)
        rows=self.s.db.execute('SELECT attempt_id,event_uid,outcome FROM delivery_attempts').fetchall()
        self.assertEqual(len(rows),2);self.assertNotEqual(rows[0][0],rows[1][0]);self.assertEqual(rows[0][1],rows[1][1])

    async def test_restart_sending_unknown_no_retry(self):
        self.s.db.execute("UPDATE signals SET delivery='sending'");self.s.db.commit()
        self.s.db.close()
        replacement=server.Scanner(self.temp.name)
        self.s.db=replacement.db
        self.assertEqual(self.s.db.execute('SELECT delivery FROM signals').fetchone()[0],'unknown')
        await self.run_notifier();self.s.telegram.assert_not_awaited()

    async def test_db_claim_failure_zero_http(self):
        self.s.db.execute("CREATE TRIGGER fail_claim BEFORE UPDATE OF delivery ON signals WHEN NEW.delivery='sending' BEGIN SELECT RAISE(ABORT,'claim blocked'); END")
        task=asyncio.create_task(self.s.notifier())
        with self.assertRaises(Exception): await asyncio.wait_for(task,1)
        self.s.telegram.assert_not_awaited()

    async def test_hit_during_request_keeps_ack_and_marks_attempt(self):
        async def send(text):self.hit();return 'sent','accepted',0
        self.s.telegram=AsyncMock(side_effect=send)
        self.assertEqual(await self.run_notifier(),'sent_revoked')
        self.assertEqual(self.s.db.execute('SELECT outcome FROM delivery_attempts').fetchone()[0],'sent')
        self.assertEqual(self.s.telegram.await_count,1)

    async def test_short_notifier_stop_and_optional_scan_failure(self):
        self.data.update(direction='short',entry=100,stop=110,target=90)
        self.s.db.execute('UPDATE signals SET payload=?',(json.dumps(self.data),));self.s.db.commit()
        self.clock=self.data['time']+3000
        self.s.builders['EULUSDT']={self.data['time']:dict(bar(self.data['time'],99,110),first=self.data['time'],last=self.clock)}
        self.assertEqual(await self.run_notifier(),'revoked');self.s.telegram.assert_not_awaited()

    async def test_scan_diagnostic_throw_does_not_interrupt_claim(self):
        self.s.scan_observe=lambda *a,**k: (_ for _ in ()).throw(RuntimeError('optional diagnostic'))
        self.assertEqual(await self.run_notifier(),'sent')
        self.assertEqual(self.s.telegram.await_count,1)
