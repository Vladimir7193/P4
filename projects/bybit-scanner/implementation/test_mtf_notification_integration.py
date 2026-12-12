from causal_test_support import materialize, stub_setup
"""Offline regression tests: liquidity is an annotation, never a filter."""
import asyncio
import copy
import json
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch

import server
from engine import Candle
from test_engine import entry_fixture


class LiquidityNotificationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = server.Scanner(self.tmp.name)
        bars, self.setup, _ = entry_fixture()
        self.clock = bars[-1].t + 18000
        s = self.s
        s.now = lambda: self.clock
        s.offset = 0
        s.last_sync = time.monotonic()
        s.symbols = ['EULUSDT']
        s.ready.add('EULUSDT')
        s.seconds['EULUSDT'] = bars
        s.minutes['EULUSDT'] = [Candle(self.clock//60000*60000-60000, 100, 110, 90, 100, 1)]
        s.current_setup = lambda symbol: (self.setup, 'fixture', [])
        materialize(s, 'EULUSDT')
        stub_setup(self, lambda: self.setup)
        s.config['telegram_enabled'] = True
        s.telegram = AsyncMock(return_value=('sent', 'Доставлено', 0))

    async def asyncTearDown(self):
        await self.s.close()
        self.tmp.cleanup()

    def annotation(self, status='in_zone'):
        return {'status': status, 'price': 100, 'as_of': self.clock,
                'reason': 'fixture', 'matches': [] if status != 'in_zone' else
                [{'timeframe': 60, 'label': '1ч', 'side': 'buy',
                  'low': 99, 'high': 101, 'level': 100}]}

    async def test_manual_annotation_persisted_and_original_setup_preserved(self):
        self.s.record_manual_candidate('EULUSDT', self.setup)
        before = json.loads(self.s.db.execute('SELECT payload FROM manual_candidates').fetchone()[0])
        self.assertEqual(before['mtf_reference_price'], 100)
        with patch('server.analyze_liquidity', return_value=self.annotation()), \
             patch('server.asyncio.sleep', new=AsyncMock()):
            await self.s.notify_manual_candidate()
        payload, state = self.s.db.execute('SELECT payload,delivery FROM manual_candidates').fetchone()
        after = json.loads(payload)
        self.assertEqual(state, 'sent')
        self.assertEqual(after['setup'], before['setup'])
        self.assertEqual(after['rules'], before['rules'])
        self.assertEqual(after['mtf_liquidity']['status'], 'in_zone')
        text = self.s.telegram.call_args.args[0]
        self.assertIn('Кандидат в зоне MTF-ликвидности', text)
        self.assertIn('НЕ готовый сигнал входа', text)

    async def test_outside_and_unavailable_never_filter_candidates(self):
        for status in ('outside', 'unavailable'):
            with self.subTest(status=status):
                self.s.db.execute('DELETE FROM manual_candidates')
                self.s.db.commit()
                self.s.record_manual_candidate('EULUSDT', self.setup)
                with patch('server.analyze_liquidity', return_value=self.annotation(status)), \
                     patch('server.asyncio.sleep', new=AsyncMock()):
                    await self.s.notify_manual_candidate()
                self.assertEqual(self.s.db.execute('SELECT delivery FROM manual_candidates').fetchone()[0], 'sent')
                self.assertNotIn('Кандидат в зоне MTF-ликвидности', self.s.telegram.call_args.args[0])

    async def test_signal_delivery_contains_annotation_without_changing_levels(self):
        self.s.config['manual_candidates_enabled'] = False
        self.s.evaluate('EULUSDT')
        before = json.loads(self.s.db.execute('SELECT payload FROM signals').fetchone()[0])
        sent = asyncio.Event()

        async def telegram(text):
            sent.set()
            return 'sent', 'Доставлено', 0

        self.s.telegram = AsyncMock(side_effect=telegram)
        with patch('server.analyze_liquidity', return_value=self.annotation()):
            task = asyncio.create_task(self.s.notifier())
            try:
                await asyncio.wait_for(sent.wait(), 3)
            finally:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        text = self.s.telegram.call_args.args[0]
        self.assertIn('Сигнал в зоне MTF-ликвидности', text)
        after = json.loads(self.s.db.execute('SELECT payload FROM signals').fetchone()[0])
        for key in ('entry', 'stop', 'target', 'rr', 'zone', 'rules', 'p3'):
            self.assertEqual(before.get(key), after.get(key))

    async def test_history_failure_keeps_candidate_deliverable(self):
        self.s.session = object()
        self.s.fetch_klines = AsyncMock(side_effect=RuntimeError('private URL must not leak'))
        self.s.record_manual_candidate('EULUSDT', self.setup)
        try:
            with patch('server.asyncio.sleep', new=AsyncMock()):
                await self.s.notify_manual_candidate()
        finally:
            self.s.session = None
        payload, state = self.s.db.execute('SELECT payload,delivery FROM manual_candidates').fetchone()
        self.assertEqual(state, 'sent')
        self.assertEqual(json.loads(payload)['mtf_liquidity']['status'], 'unavailable')
        self.assertNotIn('private URL', payload)

    async def test_settings_changed_during_enrichment_prevent_send(self):
        self.s.record_manual_candidate('EULUSDT', self.setup)
        async def changed(*args):
            self.s.config['telegram_enabled'] = False
        self.s.enrich_notification_liquidity = changed
        await self.s.notify_manual_candidate()
        self.s.telegram.assert_not_awaited()
        self.assertEqual(self.s.db.execute('SELECT delivery FROM manual_candidates').fetchone()[0], 'revoked')

    async def test_higher_timeframe_text_includes_annotation(self):
        data = {'timeframe': 60, 'time': self.clock, 'symbol': 'EULUSDT',
                'direction': self.setup['direction'], 'setup': copy.deepcopy(self.setup),
                'mtf_liquidity': self.annotation()}
        text = server.Scanner.manual_candidate_text(data)
        self.assertIn('Кандидат в зоне MTF-ликвидности', text)
        self.assertIn('НЕ ПОДТВЕРЖДЁННЫЙ ВХОД', text)

    async def test_no_future_lower_timeframe_data_passed_to_analysis(self):
        self.s.record_manual_candidate('EULUSDT', self.setup)
        ident, raw = self.s.db.execute('SELECT id,payload FROM manual_candidates').fetchone()
        self.s.minutes['EULUSDT'].append(Candle(self.clock, 100, 1000, 1, 100))
        with patch('server.analyze_liquidity', return_value=self.annotation('outside')) as analyze:
            await self.s.enrich_notification_liquidity(json.loads(raw), 'manual_candidates', ident)
        self.assertTrue(all(c.t < self.clock for c in analyze.call_args.args[4]))


if __name__ == '__main__':
    unittest.main()
