"""Offline probes of admission/observation identity, not market-quality tests.

Run: python probe_accounting.py --candidate EXTRACTED_CANDIDATE_DIR --output result.json
Uses the candidate's real synthetic Contract A fixture; no detector stubs.
"""
import argparse
import asyncio
from dataclasses import replace
import json
import pathlib
import socket
import sys
from unittest.mock import AsyncMock, patch


def deny(*args, **kwargs):
    raise AssertionError('external network forbidden in audit probe')


async def main(root, output):
    sys.path.insert(0, str(root))
    import test_contract_a_acceptance as fixture
    case = fixture.ContractA()
    await case.asyncSetUp()
    try:
        s = case.s
        case.ingest()
        first_outcome = s.queue_symbol('X')
        first = next(iter(s.scan_queue._queue.values()))
        second_outcome = s.queue_symbol('X')
        second = next(iter(s.scan_queue._queue.values()))
        same_snapshot = (first.context['raw_minutes'] == second.context['raw_minutes']
                         and first.context['raw_seconds'] == second.context['raw_seconds']
                         and first.context['rules'] == second.context['rules'])
        assert same_snapshot and first.identity != second.identity
        assert second_outcome == 'superseded_pending'
        s.scan_queue.get_nowait()
        s.scan_queue.task_done()
        # A newer cache prefix arrives before the captured old ticket starts.
        old_close = second.context['slice'].trigger_close_ms
        newer = replace(case.seconds[-1], t=case.seconds[-1].t + 15000)
        s.put('X', 15, [newer])
        s.now = lambda: case.T + 18000
        await s.evaluate_async('X', admission=second)
        observation = s.scan_observe('snapshot')
        rows = observation['rows']
        old_rows = [r for r in rows if r['bar_close_at'] == old_close]
        new_rows = [r for r in rows if r['bar_close_at'] == old_close + 15000]
        assert old_rows[0]['outcome'] == 'superseded_before_start'
        assert new_rows[0]['outcome'] == 'guard_blocked'
        assert case.signal() is None
        result = {
            'scope': 'synthetic real Scanner accounting only; not live throughput or market quality',
            'repeated_unchanged_schedule': {
                'first_outcome': first_outcome, 'second_outcome': second_outcome,
                'same_raw_inputs_and_rules': same_snapshot,
                'same_ticket_identity': first.identity == second.identity,
                'different_decision_mono_ns': first.context['slice'].decision_mono_ns != second.context['slice'].decision_mono_ns,
                'admission_counts': dict(s.scan_admission_counts),
            },
            'old_ticket_started_after_new_cache_prefix': {
                'ticket_trigger_close': old_close,
                'recorded_start_close': new_rows[0]['bar_close_at'],
                'old_prefix_outcome': old_rows[0]['outcome'],
                'new_prefix_outcome': new_rows[0]['outcome'],
                'signals': s.db.execute('SELECT count(*) FROM signals').fetchone()[0],
                'instrumentation_errors': observation['instrumentation_errors'],
                'explanation': 'Start observation registers current cache, not admitted ticket. Safe rejection is attributed to a different prefix. No unsafe signal observed.',
            },
        }
        # Reproduce cold-clock dependence without waiting or changing runtime.
        s.last_universe = s.now()
        s.history_pending['X'] = object()
        maintenance = []
        for mono in (30.0, 61.0):
            s.warm = AsyncMock()
            s.get = AsyncMock(return_value={})
            with patch('server.time.monotonic', return_value=mono), patch(
                    'server.asyncio.sleep', side_effect=asyncio.CancelledError):
                try:
                    await s.maintenance()
                except asyncio.CancelledError:
                    pass
            maintenance.append({'monotonic_seconds': mono, 'warm_awaits': s.warm.await_count})
        assert [r['warm_awaits'] for r in maintenance] == [0, 1]
        result['maintenance_first_iteration_clock_dependence'] = maintenance
        output.write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, indent=2))
    finally:
        await case.asyncTearDown()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--candidate', type=pathlib.Path, required=True)
    p.add_argument('--output', type=pathlib.Path, required=True)
    args = p.parse_args()
    socket.socket.connect = deny
    socket.socket.connect_ex = deny
    socket.getaddrinfo = deny
    asyncio.run(main(args.candidate.resolve(), args.output))
