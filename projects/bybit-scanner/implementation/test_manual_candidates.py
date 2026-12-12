from causal_test_support import materialize, stub_setup
"""Offline checks: 7m review alerts remain separate from confirmed entries."""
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


class ManualCandidateTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.s = server.Scanner(self.temp.name)
        s = self.s
        bars, self.setup, _ = entry_fixture()
        self.clock = bars[-1].t + 18000
        s.now = lambda: self.clock
        s.offset = 0
        s.last_sync = time.monotonic()
        s.symbols = ['EULUSDT']
        s.tickers['EULUSDT'] = {}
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
        self.temp.cleanup()

    def rows(self):
        return self.s.db.execute('SELECT payload,delivery,detail FROM manual_candidates').fetchall()

    async def send(self):
        with patch('server.asyncio.sleep', new=AsyncMock()):
            await self.s.notify_manual_candidate()

    async def test_7m_candidate_without_any_15s_history_is_sent(self):
        self.s.seconds['EULUSDT'] = []
        self.s.evaluate('EULUSDT')
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0], 0)
        await self.send()
        self.assertEqual(self.rows()[0][1], 'sent')
        text = self.s.telegram.call_args.args[0]
        self.assertIn('EULUSDT', text)
        self.assertIn('КАНДИДАТ 7м', text)
        self.assertIn('НЕ готовый сигнал входа', text)
        self.assertIn('Стоп, цель и R/R входа не рассчитаны', text)

    async def test_candidate_does_not_wait_for_local_five(self):
        with patch('server.entry_15s', return_value=(None, 'Ожидание локальной пятиволновки 15с')):
            self.s.evaluate('EULUSDT')
        self.assertEqual(self.s.reasons['EULUSDT'], 'Ожидание локальной пятиволновки 15с')
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0], 0)

    async def test_15s_continuity_hold_does_not_block_7m_candidate(self):
        self.s.candle_pending['EULUSDT'] = {123}
        self.s.evaluate('EULUSDT')
        await self.send()
        self.assertEqual(self.rows()[0][1], 'sent')
        self.assertIn('непрерывности 15с', self.s.reasons['EULUSDT'])

    async def test_strict_p3_does_not_filter_review_alert(self):
        self.s.config['rules']['p3_strict'] = True
        self.s.evaluate('EULUSDT')
        await self.send()
        self.assertEqual(self.rows()[0][1], 'sent')

    async def test_candidate_and_real_entry_have_independent_deduplication(self):
        self.s.evaluate('EULUSDT')
        self.s.evaluate('EULUSDT')
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0], 1)
        self.assertEqual(len(self.s.status()['manual_candidates']), 1)
        self.assertFalse(json.loads(self.rows()[0][0])['entry_confirmed'])

    async def test_dedup_survives_restart(self):
        self.s.evaluate('EULUSDT')
        reopened = server.Scanner(self.temp.name)
        try:
            reopened.config['telegram_enabled'] = True
            reopened.record_manual_candidate('EULUSDT', self.setup)
            self.assertEqual(reopened.db.execute('SELECT count(*) FROM manual_candidates').fetchone()[0], 1)
        finally:
            await reopened.close()

    async def test_new_setup_creates_new_candidate(self):
        self.s.evaluate('EULUSDT')
        self.setup['id'] += ':new'
        self.s.evaluate('EULUSDT')
        self.assertEqual(len(self.rows()), 2)

    async def test_invalid_setup_produces_no_candidate(self):
        self.setup = None
        self.s.evaluate('EULUSDT')
        self.assertEqual(self.rows(), [])

    async def test_7m_guards_still_apply(self):
        s = self.s
        for mode in ('scan_off', 'not_ready', 'history_pending', 'stale_clock', 'stale_minutes'):
            with self.subTest(mode=mode):
                s.config['scan_enabled'] = mode != 'scan_off'
                s.ready = set() if mode == 'not_ready' else {'EULUSDT'}
                s.history_pending = {'EULUSDT': 1} if mode == 'history_pending' else {}
                s.last_sync = time.monotonic()-1000 if mode == 'stale_clock' else time.monotonic()
                self.clock = 99999999 if mode == 'stale_minutes' else 903000
                s.evaluate('EULUSDT')
                self.assertEqual(self.rows(), [])

    async def test_candidate_switch_off_keeps_real_entry_unchanged(self):
        self.s.config['manual_candidates_enabled'] = False
        self.s.evaluate('EULUSDT')
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.s.db.execute('SELECT count(*) FROM signals').fetchone()[0], 1)

    async def test_telegram_disabled_archives_without_retroactive_delivery(self):
        self.s.config['telegram_enabled'] = False
        self.s.evaluate('EULUSDT')
        self.assertEqual(self.rows()[0][1], 'off')
        self.s.config['telegram_enabled'] = True
        self.s.evaluate('EULUSDT')
        await self.send()
        self.s.telegram.assert_not_awaited()

    async def test_pending_candidate_expires_after_90_seconds(self):
        self.s.evaluate('EULUSDT')
        self.clock += 90001
        await self.send()
        self.assertEqual(self.rows()[0][1], 'expired')
        self.s.telegram.assert_not_awaited()

    async def test_changed_setup_revokes_pending_delivery(self):
        self.s.evaluate('EULUSDT')
        self.setup = None
        await self.send()
        self.assertEqual(self.rows()[0][1], 'revoked')
        self.s.telegram.assert_not_awaited()

    async def test_rule_change_revokes_pending_candidate(self):
        self.s.evaluate('EULUSDT')
        self.s.config['rules']['cci_period'] += 1
        await self.send()
        self.assertEqual(self.rows()[0][1], 'revoked')
        self.s.telegram.assert_not_awaited()

    async def test_ambiguous_delivery_is_not_retried(self):
        self.s.telegram.return_value = ('unknown', 'Нет подтверждения', 0)
        self.s.evaluate('EULUSDT')
        await self.send()
        await self.send()
        self.assertEqual(self.rows()[0][1], 'unknown')
        self.assertEqual(self.s.telegram.await_count, 1)

    async def test_restart_does_not_retry_inflight_candidate(self):
        self.s.evaluate('EULUSDT')
        self.s.db.execute("UPDATE manual_candidates SET delivery='sending'")
        self.s.db.commit()
        reopened = server.Scanner(self.temp.name)
        try:
            self.assertEqual(reopened.db.execute('SELECT delivery FROM manual_candidates').fetchone()[0], 'unknown')
        finally:
            await reopened.close()

    async def test_change_during_request_marked_sent_revoked(self):
        async def changed(text):
            self.setup = None
            return 'sent', 'Доставлено', 0
        self.s.telegram.side_effect = changed
        self.s.evaluate('EULUSDT')
        await self.send()
        self.assertEqual(self.rows()[0][1], 'sent_revoked')

    async def test_default_enabled_and_config_persists(self):
        self.assertTrue(self.s.config['manual_candidates_enabled'])
        self.s.config['manual_candidates_enabled'] = False
        self.s.save_config()
        self.assertFalse(server.load_config(self.s.config_path)['manual_candidates_enabled'])

    async def test_async_path_also_records_without_15s(self):
        self.s.seconds['EULUSDT'] = []
        await self.s.evaluate_async('EULUSDT')
        self.assertEqual(len(self.rows()), 1)


if __name__ == '__main__':
    unittest.main()
