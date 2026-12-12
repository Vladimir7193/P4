"""Deterministic functional workload; no throughput/SLA or lossless claim."""
import asyncio
from dataclasses import FrozenInstanceError
import unittest
from scan_admission import Admission, AdmissionQueue
import test_contract_a_acceptance as contract_fixture

class Policy(unittest.IsolatedAsyncioTestCase):
    async def test_1_25_100_symbols_bounded_supersession_and_accounting(self):
        for n in (1,25,100):
            q=AdmissionQueue(maxsize=100)
            for i in range(n):self.assertEqual(q.admit(Admission(str(i),'v1',None)),'admitted')
            for i in range(n):self.assertEqual(q.admit(Admission(str(i),'v2',None)),'superseded_pending')
            self.assertEqual(q.qsize(),n)
            for i in range(n):
                ticket=await q.get();self.assertEqual((ticket.symbol,ticket.identity),(str(i),'v2'));q.task_done()
            await q.join()
    async def test_overload_duplicate_and_inflight_ticket_unchanged(self):
        q=AdmissionQueue(maxsize=1);a=Admission('X','v1',None)
        self.assertEqual(q.admit(a),'admitted');self.assertEqual(q.admit(a),'duplicate')
        self.assertEqual(q.admit(Admission('Y','v1',None)),'overload_rejected')
        inflight=await q.get();q.admit(Admission('X','v2',None))
        self.assertEqual(inflight.identity,'v1')
        with self.assertRaises(FrozenInstanceError):inflight.identity='x'
        q.task_done();self.assertEqual((await q.get()).identity,'v2');q.task_done();await q.join()

# Reuse only setup/teardown helpers, not the base test class (no duplicate suite).
class Runtime(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=contract_fixture.ContractA.asyncSetUp
    asyncTearDown=contract_fixture.ContractA.asyncTearDown
    ingest=contract_fixture.ContractA.ingest
    signal=contract_fixture.ContractA.signal
    async def test_fresh_positive_queue_matches_direct_and_stale_never_catches_up(self):
        self.ingest();self.assertEqual(self.s.queue_symbol('X'),'admitted')
        ticket=self.s.scan_queue.get_nowait();self.s.scan_queued.discard('X')
        await self.s.evaluate_async('X',admission=ticket);self.s.scan_queue.task_done()
        self.assertIsNotNone(self.signal())
        self.s.db.execute('DELETE FROM signals')
        self.s.queue_symbol('X');ticket=self.s.scan_queue.get_nowait()
        self.s.now=lambda:self.T+90001
        await self.s.evaluate_async('X',admission=ticket);self.s.scan_queue.task_done()
        self.assertIsNone(self.signal())
    async def test_pending_new_revision_replaces_identity_no_unknown_upgrade(self):
        self.s.queue_symbol('X');old=next(iter(self.s.scan_queue._queue.values()))
        self.ingest();self.assertEqual(self.s.queue_symbol('X'),'superseded_pending')
        current=self.s.scan_queue.get_nowait();self.assertNotEqual(old.identity,current.identity)
        await self.s.evaluate_async('X',admission=old);self.assertIsNone(self.signal())
        await self.s.evaluate_async('X',admission=current);self.assertIsNotNone(self.signal())
        self.s.scan_queue.task_done()
