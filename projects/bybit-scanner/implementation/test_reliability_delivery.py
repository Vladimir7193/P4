from causal_test_support import materialize
"""Offline regressions for snapshot retries and delivery integrity. No network."""
import asyncio
import copy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import AsyncMock, patch

import server
from engine import Candle, entry_15s
from test_engine import entry_fixture


class ReliabilityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        with patch.object(server, 'ROOT', Path(self.temp.name)):
            self.s = server.Scanner(self.temp.name)
        self.s.get = AsyncMock(side_effect=AssertionError('No external REST in tests'))

    async def asyncTearDown(self):
        await self.s.close()
        self.temp.cleanup()

    def prepare(self):
        bars, setup, rules = entry_fixture()
        s = self.s
        s.symbols = ['TESTUSDT']
        s.tickers['TESTUSDT'] = {'turnover24h': '1'}
        s.ready.add('TESTUSDT')
        s.seconds['TESTUSDT'] = bars
        s.minutes['TESTUSDT'] = [Candle(780000, 100, 101, 99, 100, 1)]
        s.now = lambda: bars[-1].t + 18000
        s.offset, s.last_sync = 0, time.monotonic()
        s.config['rules'] = rules
        materialize(s, 'TESTUSDT')
        return bars, setup, rules

    async def test_minute_update_requeues_and_recovers_same_breakout(self):
        bars, setup, rules = self.prepare()
        entered, release = threading.Event(), threading.Event()
        def calculate(*args):
            result, reason = entry_15s(bars, setup, rules)
            entered.set()
            if not release.wait(5):
                raise AssertionError('test calculation timed out')
            return (('fixture',), setup, 'fixture'), (setup, 'fixture', result, reason)
        with patch.object(self.s, 'calculate_snapshot', side_effect=calculate):
            task = asyncio.create_task(self.s.evaluate_async('TESTUSDT'))
            self.assertTrue(await asyncio.to_thread(entered.wait, 5))
            self.s.put('TESTUSDT', 60, [Candle(840000, 100, 101, 99, 100, 1)])
            release.set()
            await task
            self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0], 0)
            self.assertEqual(self.s.scan_queue.qsize(), 1)
            admission = self.s.scan_queue.get_nowait()
            symbol = admission.symbol
            self.s.scan_queued.discard(symbol)
            await self.s.evaluate_async(symbol, admission=admission)
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0], 1)

    async def test_change_to_earlier_15s_candle_invalidates_inflight_snapshot(self):
        bars, setup, rules = self.prepare()
        entered, release = threading.Event(), threading.Event()
        def calculate(*args):
            result, reason = entry_15s(bars, setup, rules)
            entered.set()
            if not release.wait(5):
                raise AssertionError('test calculation timed out')
            return (('fixture',), setup, 'fixture'), (setup, 'fixture', result, reason)
        with patch.object(self.s, 'calculate_snapshot', side_effect=calculate):
            task = asyncio.create_task(self.s.evaluate_async('TESTUSDT'))
            self.assertTrue(await asyncio.to_thread(entered.wait, 5))
            self.s.seconds['TESTUSDT'] = list(bars)
            self.s.seconds['TESTUSDT'][-3] = replace(bars[-3], v=bars[-3].v + 1)
            release.set()
            await task
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0], 0)
        self.assertEqual(self.s.scan_queue.qsize(), 1)

    async def test_continuity_pending_blocks_sync_and_async_candidates(self):
        bars, setup, rules = self.prepare()
        self.s.candle_pending = {'TESTUSDT': {840000}}
        result, reason = entry_15s(bars, setup, rules)
        self.s.evaluate('TESTUSDT', (setup, reason, result, reason))
        await self.s.evaluate_async('TESTUSDT')
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0], 0)
        self.assertIn('Проверка непрерывности', self.s.reasons['TESTUSDT'])

    def insert_candidates(self, count=1):
        bars, setup, rules = self.prepare()
        result, reason = entry_15s(bars, setup, rules)
        result['symbol'] = 'TESTUSDT'
        result['rules'] = rules
        self.s.config['telegram_enabled'] = True
        for i in range(count):
            # Delivery fixture now supplies the same frozen provenance as evaluate().
            self.s.freeze_event(result,False,'TESTUSDT','pending')
            self.s.db.execute('INSERT INTO signals(symbol,setup_id,t,payload,delivery) VALUES(?,?,?,?,?)',
                              ('TESTUSDT', str(i), result['time'], json.dumps(result), 'pending'))
        self.s.db.commit()
        return result

    async def run_virtual_notifier(self, clock, delays):
        async def sleep(delay):
            delays.append(delay)
            clock[0] += int(delay * 1000)
            # Synthetic feed advances with the virtual pacing clock. Do not
            # weaken delivery freshness to keep the old scheduler fixture green.
            bars=self.s.seconds['TESTUSDT']
            price=bars[-1].c
            for t in range(bars[-1].t+15000,clock[0]//15000*15000,15000):
                bars.append(Candle(t,price,price,price,price))
            self.s.minutes['TESTUSDT']=[Candle(clock[0]//60000*60000-60000,price,price,price,price)]
            if not self.s.db.execute("SELECT 1 FROM signals WHERE delivery='pending'").fetchone():
                raise asyncio.CancelledError()
        with patch('server.asyncio.sleep', side_effect=sleep):
            with self.assertRaises(asyncio.CancelledError):
                await self.s.notifier()

    async def test_hundred_ready_candidates_do_not_expire_due_to_local_double_sleep(self):
        result = self.insert_candidates(100)
        clock, delays = [result['time'] + 3000], []
        self.s.now = lambda: clock[0]
        self.s.telegram = AsyncMock(return_value=('sent', 'Доставлено', 0))
        await self.run_virtual_notifier(clock, delays)
        self.assertEqual(self.s.telegram.await_count, 100)
        self.assertEqual(self.s.db.execute("SELECT count(*) FROM signals WHERE delivery='sent'").fetchone()[0], 100)
        self.assertLess(clock[0] - result['time'], 90000)

    async def test_pending_revocation_is_persistent_and_never_sent(self):
        result = self.insert_candidates()
        self.s.revoke_pending('TESTUSDT', 'Поздняя сделка')
        self.s.telegram = AsyncMock(return_value=('sent', '', 0))
        await self.run_virtual_notifier([result['time'] + 3000], [])
        self.s.telegram.assert_not_awaited()
        state, detail = self.s.db.execute('SELECT delivery,detail FROM signals').fetchone()
        self.assertEqual(state, 'revoked')
        self.assertIn('Поздняя сделка', detail)
        reopened = server.Scanner(self.temp.name)
        try:
            self.assertEqual(reopened.db.execute('SELECT delivery FROM signals').fetchone()[0], 'revoked')
        finally:
            await reopened.close()

    async def test_actual_late_trade_revokes_dependent_pending_signal(self):
        result = self.insert_candidates()
        self.s.allowed_from['TESTUSDT'] = 0
        self.s.trade({'s': 'TESTUSDT', 'T': result['bar_time'] + 1000,
                      'p': '90', 'v': '100'})
        self.assertNotIn(result['bar_time'], [c.t for c in self.s.seconds['TESTUSDT']])
        self.assertEqual(self.s.db.execute('SELECT delivery FROM signals').fetchone()[0], 'revoked')
        self.s.telegram = AsyncMock(return_value=('sent', '', 0))
        await self.run_virtual_notifier([result['time'] + 3000], [])
        self.s.telegram.assert_not_awaited()

    async def test_revocation_during_http_is_not_misreported_as_canceled(self):
        result = self.insert_candidates()
        clock = [result['time'] + 3000]
        self.s.now = lambda: clock[0]
        async def send(_):
            self.s.revoke_pending('TESTUSDT', 'Свеча изменена')
            return 'sent', 'Доставлено', 0
        self.s.telegram = send
        await self.run_virtual_notifier(clock, [])
        state, detail = self.s.db.execute('SELECT delivery,detail FROM signals').fetchone()
        self.assertEqual(state, 'sent_revoked')
        self.assertIn('уже выполнялся', detail)

    async def test_telegram_retry_after_is_not_shortened(self):
        result = self.insert_candidates()
        clock, delays = [result['time'] + 3000], []
        self.s.now = lambda: clock[0]
        self.s.telegram = AsyncMock(return_value=('pending', 'rate limit', 125))
        await self.run_virtual_notifier(clock, delays)
        self.assertIn(125, delays)
        self.s.telegram.assert_awaited_once()
        self.assertEqual(self.s.db.execute('SELECT delivery FROM signals').fetchone()[0], 'expired')


if __name__ == '__main__':
    unittest.main()
