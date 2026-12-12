"""Bounded offline characterization, NOT acceptance tests for a repaired design.

Pinned ZIP + overlay at 4705add; production code unchanged. All transport is
AsyncMock. SQL RAISE(ABORT) models a deterministic statement failure, not a
physical disk crash. Run with existing run_offline_tests.py network guard.
"""
import asyncio
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock

import server
import test_stale_delivery as fixtures

RESULTS = []


class AckFaultReview(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await fixtures.DeliveryTests.asyncSetUp(self)

    async def asyncTearDown(self):
        await fixtures.DeliveryTests.asyncTearDown(self)

    def second_pending(self):
        data = copy.deepcopy(self.data)
        data['setup_id'] += ':second'
        data['delivery_source']['event_uid'] += '-second'
        self.s.db.execute('INSERT INTO signals(symbol,setup_id,t,payload,delivery) VALUES(?,?,?,?,?)',
            (data['symbol'], data['setup_id'], data['time'], json.dumps(data), 'pending'))
        self.s.db.commit()

    def fail(self, stage):
        sql = {
            'outcome': "CREATE TRIGGER review_fault BEFORE UPDATE OF outcome ON delivery_attempts BEGIN SELECT RAISE(ABORT,'review outcome fault'); END",
            'final_state': "CREATE TRIGGER review_fault BEFORE UPDATE OF delivery ON signals WHEN NEW.delivery='sent' BEGIN SELECT RAISE(ABORT,'review final state fault'); END",
        }[stage]
        self.s.db.execute(sql)
        self.s.db.commit()

    def snapshot(self, name):
        row = self.s.db.execute('SELECT delivery FROM signals WHERE id=?', (self.ident,)).fetchone()
        outcome = self.s.db.execute('SELECT outcome FROM delivery_attempts').fetchall()
        projected = self.s.records('signals')[0]['notification']
        result = dict(case=name, state=row[0], attempts=[r[0] for r in outcome],
            transport_calls=self.s.telegram.await_count,
            api_acceptance=projected['api_acceptance'],
            acceptance_provenance=projected['acceptance_provenance'],
            pending=self.s.db.execute("SELECT count(*) FROM signals WHERE delivery='pending'").fetchone()[0])
        RESULTS.append(result)
        return result

    async def expect_notifier_death(self, match):
        task = asyncio.create_task(self.s.notifier())
        with self.assertRaisesRegex(Exception, match):
            await asyncio.wait_for(task, 2)
        self.assertTrue(task.done())
        self.assertEqual(self.s.telegram.await_count, 1)

    def reopen(self):
        self.s.db.close()
        replacement = server.Scanner(self.temp.name)
        self.s.db = replacement.db

    async def test_01_outcome_write_fault_kills_notifier_but_optional_ack_survives(self):
        self.second_pending()
        self.fail('outcome')
        await self.expect_notifier_death('review outcome fault')
        r = self.snapshot('outcome_fault_before_restart')
        self.assertEqual((r['state'], r['attempts'], r['pending']), ('sending', [None], 1))
        self.assertEqual(r['api_acceptance'], 'accepted')
        self.reopen()
        r = self.snapshot('outcome_fault_after_restart')
        self.assertEqual(r['state'], 'unknown')
        self.assertEqual(r['api_acceptance'], 'accepted')

    async def test_02_final_write_fault_leaves_durable_sent_attempt(self):
        self.second_pending()
        self.fail('final_state')
        await self.expect_notifier_death('review final state fault')
        r = self.snapshot('final_state_fault_with_observation')
        self.assertEqual((r['state'], r['attempts'], r['pending']), ('sending', ['sent'], 1))
        self.assertEqual(r['api_acceptance'], 'accepted')

    async def test_03_durable_sent_attempt_not_used_when_optional_journal_missing(self):
        self.s.observe = lambda *a, **k: None
        self.fail('final_state')
        await self.expect_notifier_death('review final state fault')
        r = self.snapshot('durable_ack_without_optional_journal_before_restart')
        self.assertEqual(r['attempts'], ['sent'])
        self.assertEqual(r['api_acceptance'], 'unknown')
        self.reopen()
        r = self.snapshot('durable_ack_without_optional_journal_after_restart')
        self.assertEqual((r['state'], r['attempts'], r['api_acceptance']), ('unknown', ['sent'], 'unknown'))
        self.assertEqual(self.s.db.execute("SELECT count(*) FROM signals WHERE delivery='pending'").fetchone()[0], 0)

    async def test_04_combined_optional_and_outcome_fault_is_truthfully_unknown(self):
        self.s.observe = lambda *a, **k: None
        self.fail('outcome')
        await self.expect_notifier_death('review outcome fault')
        self.reopen()
        r = self.snapshot('no_durable_ack_after_two_faults')
        self.assertEqual((r['state'], r['attempts'], r['api_acceptance']), ('unknown', [None], 'unknown'))

    async def test_05_cancel_during_mock_request_never_returns_to_pending(self):
        started = asyncio.Event()
        async def transport(text):
            started.set()
            await asyncio.Event().wait()
        self.s.telegram = AsyncMock(side_effect=transport)
        task = asyncio.create_task(self.s.notifier())
        await asyncio.wait_for(started.wait(), 2)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        r = self.snapshot('cancel_during_mock_transport')
        self.assertEqual((r['state'], r['attempts']), ('sending', [None]))
        self.reopen()
        r = self.snapshot('cancel_after_restart')
        self.assertEqual((r['state'], r['pending'], r['api_acceptance']), ('unknown', 0, 'unknown'))

    async def test_06_control_optional_journal_absent_clean_send_still_accepted(self):
        self.s.observe = lambda *a, **k: None
        state = await fixtures.DeliveryTests.run_notifier(self)
        self.assertEqual(state, 'sent')
        r = self.snapshot('clean_send_without_optional_journal')
        self.assertEqual((r['attempts'], r['api_acceptance']), (['sent'], 'accepted'))


def tearDownModule():
    Path('ack-fault-results.json').write_text(json.dumps(RESULTS, indent=2)+'\n')
