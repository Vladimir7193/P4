"""Offline research witness, not a production patch or profitability backtest.
Run from repository: python projects/bybit-scanner/session-2026-12-12/causal_boundary_diagnostic.py --repo . --output /tmp/causal-boundary.json
Uses only verified ZIP modules and AST-extracted pure/async methods; never imports server.
"""
import argparse
import ast
import asyncio
import copy
import hashlib
import json
import pathlib
import sys
import tempfile
import types
import zipfile
from dataclasses import replace

ZIP_SHA = 'cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca'
ENGINE_SHA = 'f55f4fcfb4c8eb8f2cdc904460afb2341dca08a9353345cec3571614f7601f6e'
SERVER_SHA = 'd8065b7da71e25febd67481d35add43879e4c3a6799f26c619a2c47739592041'

def sha(b):
    return hashlib.sha256(b).hexdigest()

def extracted_server_methods(source, namespace):
    tree = ast.parse(source)
    selected = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in ('calculate_snapshot', 'evaluate_async'):
            node = copy.deepcopy(node)
            node.decorator_list = []
            selected.append(node)
    assert len(selected) == 2
    # No module imports, constructor, database, server startup or networking executed.
    exec(compile(ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[])), '<server-methods-only>', 'exec'), namespace)
    return namespace['calculate_snapshot'], namespace['evaluate_async']

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', type=pathlib.Path, required=True)
    parser.add_argument('--output', type=pathlib.Path, required=True)
    args = parser.parse_args()
    root = args.repo.resolve()
    zip_path = root / 'Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip'
    overlay = root / 'projects/bybit-scanner/implementation'
    archive = zip_path.read_bytes()
    engine_bytes = (overlay / 'engine.py').read_bytes()
    server_bytes = (overlay / 'server.py').read_bytes()
    assert sha(archive) == ZIP_SHA, 'Unexpected source ZIP'
    assert sha(engine_bytes) == ENGINE_SHA, 'Engine differs from pinned input; review before applying diagnostic'
    assert sha(server_bytes) == SERVER_SHA, 'Server differs from pinned input; review before applying diagnostic'
    with tempfile.TemporaryDirectory(prefix='bybit-event-time-') as directory:
        temp = pathlib.Path(directory)
        with zipfile.ZipFile(zip_path) as z:
            for name in ('engine.py', 'divergence.py', 'p3_assessment.py', 'test_engine.py', 'test_engine_release.py'):
                (temp / name).write_bytes(z.read('Bybit-Scanner-MANUAL-MTF/' + name))
        (temp / 'engine.py').write_bytes(engine_bytes)
        sys.path.insert(0, directory)
        import engine
        from test_engine_release import complete_market, STEP
        calculate, evaluate_async = extracted_server_methods(server_bytes, {
            'aggregate': engine.aggregate, 'setup_7m': engine.setup_7m, 'entry_15s': engine.entry_15s,
            'json': json, 'copy': copy, 'asyncio': asyncio,
        })
        minute_unused, fine = complete_market()
        split = 105 * 28
        # Consistent closed 15s path: postpone existing local motif by 23 bars,
        # inserting actual flat candles rather than shifting higher-TF timestamps.
        local = [replace(c, t=c.t+345000) for c in fine[split:]]
        prefix = fine[:split] + [engine.Candle(105*STEP+i*15000, 85,85,85,85,1) for i in range(23)] + local
        trigger_close = prefix[-1].t + 15000
        boundary = trigger_close + 15000
        now = boundary + 1000
        assert all(b.t-a.t == 15000 for a,b in zip(prefix,prefix[1:]))
        rows = []
        # Fixed scenarios, no search/optimization: ordinary continuation, wick,
        # and intentionally extreme stress case (not a realistic frequency claim).
        for label, final_high in [('ordinary',84.3), ('wick',100.0), ('extreme_stress',2000.0)]:
            full = prefix + [engine.Candle(trigger_close,84.28,final_high,84.28,84.28,1)]
            minutes = []
            for i in range(0,len(full),4):
                group = full[i:i+4]
                assert len(group) == 4
                minutes.append(engine.Candle(group[0].t,group[0].o,max(c.h for c in group),min(c.l for c in group),group[-1].c,sum(c.v for c in group)))
            assert all(b.t-a.t == 60000 for a,b in zip(minutes,minutes[1:]))
            for policy, observed_minutes in [('trigger_cutoff',[c for c in minutes if c.t+60000 <= trigger_close]), ('current_mixed',minutes)]:
                bars = engine.aggregate(observed_minutes,7)
                setup, setup_reason = engine.setup_7m(bars,engine.DEFAULT_RULES)
                assert setup is not None, setup_reason
                signal, reason = engine.entry_15s(prefix,setup,engine.DEFAULT_RULES)
                events, accepted = [], []
                fake = types.SimpleNamespace(
                    config={'scan_enabled':True,'rules':copy.deepcopy(engine.DEFAULT_RULES)},
                    ready={'TEST'},history_pending=set(),candle_pending={},
                    minutes={'TEST':observed_minutes},seconds={'TEST':prefix},allowed_from={'TEST':0},
                    async_setup_cache={},symbols={'TEST'},
                    synchronized=lambda:True,now=lambda:now,
                    scan_observe=lambda name,*a,**k: events.append(name),
                    calculate_snapshot=calculate,
                    evaluate=lambda symbol,analysis=None: accepted.append(analysis),
                    reason=lambda *a:None, queue_symbol=lambda *a:None)
                asyncio.run(evaluate_async(fake,'TEST'))
                assert events[-1] == 'accepted_current', events
                assert accepted[0] is not None
                assert accepted[0][2] == signal
                rows.append({'case':label,'policy':policy,'trigger_close':trigger_close,
                    'setup_input_max_close':bars[-1].t+STEP,'setup_confirmed_at':setup['confirmed_at'],
                    'input_ahead_of_trigger_ms':max(0,bars[-1].t+STEP-trigger_close),
                    'minute_age_at_compute_ms':now-(observed_minutes[-1].t+60000),
                    'seconds_age_at_compute_ms':now-trigger_close,
                    'setup_atr':setup['atr'],'signal':bool(signal),'reason':reason,
                    'entry':signal and signal['entry'],'stop':signal and signal['stop'],
                    'target':signal and signal['target'],'rr':signal and signal['rr'],
                    'setup_id':setup['id'],'async_events':events})
        causal = [r for r in rows if r['policy']=='trigger_cutoff']
        assert all(r == {**causal[0],'case':r['case']} for r in causal), 'Future suffix leaked into causal reference'
        ordinary = next(r for r in rows if r['case']=='ordinary' and r['policy']=='current_mixed')
        wick = next(r for r in rows if r['case']=='wick' and r['policy']=='current_mixed')
        stress = next(r for r in rows if r['case']=='extreme_stress' and r['policy']=='current_mixed')
        assert causal[0]['stop'] != ordinary['stop'] != wick['stop']
        assert causal[0]['setup_id'] == ordinary['setup_id'] == wick['setup_id']
        assert causal[0]['setup_confirmed_at'] == wick['setup_confirmed_at']
        assert causal[0]['signal'] and not stress['signal']
        result = {'schema':'causal-boundary-research-v1','input_commit':'b54436ac4e9c0a203ceb219c029fc37abdf7c853',
            'hashes':{'zip_sha256':sha(archive),'overlay_engine_sha256':sha(engine_bytes),'overlay_server_sha256':sha(server_bytes)},
            'python':sys.version.split()[0],'rows':rows,
            'checks':{'consistent_15s_to_1m_inputs':True,'unchanged_real_strategy_gates':True,
                'actual_async_method_accepted_all_six_snapshots':True,'causal_reference_suffix_invariant':True,
                'mixed_snapshot_changes_frozen_stop':True,'extreme_stress_changes_eligibility':True},
            'limits':['Synthetic mechanism witness, no market frequency or predictive lift estimate.',
                'Inputs are known at compute time: not use of future relative to wall clock.',
                'AST harness replaces final evaluate persistence with observation; no database/transport or full production race simulation.',
                'Not proof a real live stream reaches this state; stale-delivery checks may subsequently hold it.',
                'No production files, rules, scheduling, timeouts or delivery changed.']}
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps({'checks':result['checks'],'output':str(args.output)},indent=2))

if __name__ == '__main__':
    main()
