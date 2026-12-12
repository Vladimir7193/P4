from causal_test_support import materialize
"""Offline persistence/delivery policy checks; no real messages or exchange calls."""
import asyncio
import copy
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch
import server
from engine import Candle, entry_15s
from test_engine import entry_fixture
from p3_assessment import LABELS


class P3DeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        with patch.object(server, 'ROOT', Path(self.temp.name)):
            self.s = server.Scanner(self.temp.name)

    async def asyncTearDown(self):
        await self.s.close()
        self.temp.cleanup()

    def prepare(self, strict, status):
        s = self.s
        bars, setup, rules = entry_fixture()
        s.symbols = ['TESTUSDT']
        s.tickers['TESTUSDT'] = {'turnover24h': '1'}
        s.ready.add('TESTUSDT')
        s.seconds['TESTUSDT'] = bars
        s.now = lambda: bars[-1].t+18000
        s.offset, s.last_sync = 0, time.monotonic()
        s.minutes['TESTUSDT'] = [Candle(780000, 100, 101, 99, 100, 1)]
        s.config['rules'] = {**rules, 'p3_strict': strict}
        s.config['telegram_enabled'] = True
        materialize(s, 'TESTUSDT')
        result, reason = entry_15s(bars, setup, rules)
        result['p3'].update(status=status, label=LABELS[status])
        return setup, result, reason

    async def test_all_baseline_candidates_are_persisted_in_both_modes(self):
        for strict in (False, True):
            for status in LABELS:
                with self.subTest(strict=strict, status=status):
                    self.s.db.execute('DELETE FROM signals')
                    setup, result, reason = self.prepare(strict, status)
                    before = copy.deepcopy(result)
                    
                    with patch.object(self.s, 'calculate_snapshot', return_value=(None, (setup, reason, result, reason))):
                        self.s.evaluate('TESTUSDT')
                    rows = self.s.db.execute('SELECT payload,delivery FROM signals').fetchall()
                    self.assertEqual(len(rows), 1)
                    payload, delivery = json.loads(rows[0][0]), rows[0][1]
                    self.assertEqual(delivery, 'p3_filtered' if strict and status != 'confirmed' else 'pending')
                    self.assertEqual(payload['p3'], before['p3'])
                    for k in ('entry', 'stop', 'target', 'direction', 'time'):
                        self.assertEqual(payload[k], before[k])
                    self.assertEqual(self.s.status()['p3_strict'], strict)

    async def test_strict_mode_protects_already_queued_signals(self):
        setup, result, reason = self.prepare(False, 'not_confirmed')
        with patch.object(self.s, 'calculate_snapshot', return_value=(None, (setup, reason, result, reason))):
            self.s.evaluate('TESTUSDT')
        self.s.config['rules']['p3_strict'] = True
        self.s.telegram = AsyncMock(return_value=('sent', '', 0))
        task = asyncio.create_task(self.s.notifier())
        try:
            await asyncio.sleep(1.1)
            self.s.telegram.assert_not_called()
            self.assertEqual(self.s.db.execute('SELECT delivery FROM signals').fetchone()[0], 'p3_filtered')
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_info_mode_telegram_contains_p3_and_unchanged_levels(self):
        setup, result, reason = self.prepare(False, 'not_confirmed')
        with patch.object(self.s, 'calculate_snapshot', return_value=(None, (setup, reason, result, reason))):
            self.s.evaluate('TESTUSDT')
        self.s.telegram = AsyncMock(return_value=('sent', '', 0))
        task = asyncio.create_task(self.s.notifier())
        try:
            await asyncio.sleep(1.1)
            self.s.telegram.assert_awaited_once()
            text = self.s.telegram.call_args.args[0]
            self.assertIn('P3 не подтвержден', text)
            self.assertIn('Авторские правила P3 не верифицированы', text)
            self.assertIn(f'{result["stop"]:.10g}', text)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


if __name__ == '__main__':
    unittest.main()
