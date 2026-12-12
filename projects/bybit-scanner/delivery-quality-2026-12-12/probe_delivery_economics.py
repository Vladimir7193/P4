"""Offline sensitivity witness, NOT market performance or native Scanner replay.
Usage: python probe_delivery_economics.py --candidate ROOT --original ROOT --output result.json
Only stdlib; no application files are written. All prices/costs after trigger are hypothetical.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys


def deny_network(*args, **kwargs):
    raise AssertionError('offline experiment forbids sockets/DNS')


def block_network():
    socket.socket.connect = deny_network
    socket.socket.connect_ex = deny_network
    socket.getaddrinfo = deny_network


def digest_sources(root):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(root).glob('*.py'))}


# Isolated interpreter imports EACH engine and dependencies from its own tree.
WORKER = '''
import sys,json,socket
sys.dont_write_bytecode=True
sys.path.insert(0,sys.argv[1])
def deny(*a,**kw): raise AssertionError('offline worker forbids sockets/DNS')
socket.socket.connect=socket.socket.connect_ex=socket.getaddrinfo=deny
import engine
p=json.load(sys.stdin)
minute=[engine.Candle(**c) for c in p['minute']]
fine=[engine.Candle(**c) for c in p['fine']]
setup,setup_reason=engine.setup_7m(engine.aggregate(minute,7,p['rules']['anchor_7m']),p['rules'])
signal,reason=engine.entry_15s(fine,setup,p['rules'])
print(json.dumps({'setup':setup,'setup_reason':setup_reason,'signal':signal,'reason':reason},sort_keys=True))
'''


def engine_run(root, payload):
    p = subprocess.run([sys.executable, '-I', '-c', WORKER, str(root)],
                       input=json.dumps(payload), text=True, capture_output=True, timeout=30)
    if p.returncode:
        raise RuntimeError(p.stderr)
    return json.loads(p.stdout)


def economics(event, fill, bps):
    sign = 1 if event['direction'] == 'long' else -1
    risk = sign*(fill-event['stop'])
    reward = sign*(event['target']-fill)
    c = bps/10000
    net_risk = risk+c*(fill+event['stop'])
    net_reward = reward-c*(fill+event['target'])
    return dict(gross_rr=reward/risk, net_rr=net_reward/net_risk,
                fill_assumption=fill, per_leg_friction_bps=bps)


def path_after_trigger(event, trigger, delay_ms, fraction):
    """Closed-only linear path, zero-width valid bars, not observed market prices."""
    count = delay_ms//15000
    start = event['entry']
    end = start+fraction*(event['target']-start)
    closed = [copy.deepcopy(trigger)]
    for n in range(count):
        a = start+(end-start)*n/count
        b = start+(end-start)*(n+1)/count
        closed.append(dict(t=event['time']+n*15000, o=a, h=max(a,b), l=min(a,b), c=b))
    return closed, end


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--original', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    a = parser.parse_args()
    sys.dont_write_bytecode = True
    block_network()
    before = {name: digest_sources(root) for name,root in [('candidate',a.candidate),('original',a.original)]}
    sys.path.insert(0,str(a.candidate))
    from test_engine_release import complete_market
    from engine import DEFAULT_RULES
    from stale_delivery import check
    results = []
    for direction in ('long','short'):
        for midnight in (False,True):
            minute,fine = complete_market(direction,midnight)
            payload = dict(minute=[c.json() for c in minute], fine=[c.json() for c in fine], rules=DEFAULT_RULES)
            old = engine_run(a.original,payload)
            new = engine_run(a.candidate,payload)
            stripped = copy.deepcopy(new)
            if stripped['signal']:
                stripped['signal'].pop('trigger_evidence',None)
            assert old == stripped, ('original/candidate snapshot mismatch', direction,midnight)
            event = new['signal']
            assert event is not None, (direction,midnight,new['reason'])
            assert abs(economics(event,event['entry'],0)['net_rr']-event['rr']) < 1e-12
            threshold = DEFAULT_RULES['min_rr']
            zero_cost_adverse_margin = ((abs(event['target']-event['entry'])
                                        -threshold*abs(event['entry']-event['stop']))/(1+threshold))
            rows = []
            trigger = fine[-1].json()
            for delay in (15000,60000,90000,90001):
                for fraction in (0,.1,.25,.5,.75):
                    closed,fill = path_after_trigger(event,trigger,delay,fraction)
                    decision = check(event,now=event['time']+delay,closed=closed)
                    expected = 'EXPIRED' if delay > 90000 else 'ELIGIBLE_OBSERVED_PREFIX'
                    assert decision['status'] == expected, (decision,expected)
                    for bps in (0,5,10):
                        e = economics(event,fill,bps)
                        rows.append(dict(delay_ms=delay,target_progress_fraction=fraction,
                                         delivery_status=decision['status'], **e,
                                         below_min_rr=e['net_rr'] < threshold))
            # Independent positive and negative guard controls: real helper sees post-trigger touch.
            controls = {}
            for label,price in [('stop',event['stop']),('target',event['target'])]:
                touched = dict(t=event['time'],o=event['entry'],h=max(event['entry'],price),
                               l=min(event['entry'],price),c=price)
                d = check(event,now=event['time']+15000,closed=[trigger,touched])
                expected = 'REVOKED_'+label.upper()+'_OBSERVED'
                assert d['status'] == expected, d
                controls[label] = d['status']
            witnesses = [r for r in rows if r['delivery_status']=='ELIGIBLE_OBSERVED_PREFIX' and r['below_min_rr']]
            assert witnesses, 'no witness of economic condition outside helper contract'
            results.append(dict(fixture=direction+('_midnight' if midnight else '_normal'),
                                input_sha256=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest(),
                                original_candidate_snapshot_equal=True,
                                signal={k:event[k] for k in ('time','direction','entry','stop','target','rr')},
                                p3_status=event['p3']['status'],min_rr=threshold,
                                zero_cost_max_adverse_price_move_at_min_rr=zero_cost_adverse_margin,
                                controls=controls,rows=rows,
                                eligible_below_min_rr_scenarios=len(witnesses),
                                zero_cost_witness=next((r for r in witnesses if r['per_leg_friction_bps']==0),None)))
    after = {name: digest_sources(root) for name,root in [('candidate',a.candidate),('original',a.original)]}
    assert before == after, 'source mutation'
    report = dict(schema_version=1, result='PASS_CONTRACT_GAP_WITNESS',
                  scope='4 constructed engine-positive snapshots; hypothetical post-trigger paths/costs; not market recording/fills/precision/PnL/native replay',
                  preregistered_source_head='c82b673f916bab066e2db37a25158f2e3cf03346',
                  fixtures=results,summary=dict(engine_positive_snapshots=4,scenarios=240,
                    eligible_scenarios=sum(r['delivery_status']=='ELIGIBLE_OBSERVED_PREFIX' for f in results for r in f['rows']),
                    eligible_below_min_rr_scenarios=sum(f['eligible_below_min_rr_scenarios'] for f in results),
                    expired_scenarios=sum(r['delivery_status']=='EXPIRED' for f in results for r in f['rows']),
                    source_hashes_unchanged=True,network_order_notifier_calls=0),source_sha256=before)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps(report['summary'],sort_keys=True))


if __name__ == '__main__':
    main()
