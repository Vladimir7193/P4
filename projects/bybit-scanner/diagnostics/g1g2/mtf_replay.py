"""Research-only MTF exact-call snapshot. No Scanner integration, DB or network.

Run with the isolated ZIP+overlay directory on sys.path. Hash is integrity, not
proof of provenance. Keep exact input order, duplicate/invalid/open bars: the
algorithm, not this recorder, owns validation. Never use pickle/eval for replay.
"""
import hashlib
import json
import math
from engine import Candle
from pathlib import Path
import mtf_liquidity

SCHEMA = 'research-mtf-exact-call-v1'

def runtime_algorithm_sha256():
    # On-disk module identity, not an attestation of a compromised interpreter.
    return hashlib.sha256(Path(mtf_liquidity.__file__).read_bytes()).hexdigest()

def _pack(value):
    # JSON-safe tagged nonfinites preserve failure fixtures without NaN JSON.
    if isinstance(value, float) and not math.isfinite(value):
        return {'$float': 'nan' if math.isnan(value) else 'inf' if value > 0 else '-inf'}
    if isinstance(value, dict):
        return {str(k): _pack(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_pack(v) for v in value]
    return value

def _unpack(value):
    if isinstance(value, dict):
        if set(value) == {'$float'}:
            return float(value['$float'])
        return {k: _unpack(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_unpack(v) for v in value]
    return value

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def _bar(bar):
    return {k: getattr(bar, k) for k in ('t', 'o', 'h', 'l', 'c')}

def capture(histories, price, direction, as_of, recent_bars, algorithm_sha256,
            reference=None, acquisition=None):
    """Capture the actual analyze_liquidity call, not an inferred setup prefix.

    reference/acquisition are descriptive caller metadata, not trusted facts.
    Candle volume is omitted: this algorithm never reads it. recent is ordered,
    already closure-filtered by caller; durations cannot be inferred from Candle.
    Production capture should additionally tag per-recent source/duration at
    caller boundary. This prototype does NOT establish historic availability.
    """
    if any(type(tf) is not int for tf in histories):
        raise ValueError('history keys must be integer timeframe minutes')
    if algorithm_sha256 != runtime_algorithm_sha256():
        raise ValueError('runtime algorithm hash mismatch')
    payload = _pack({'histories': {str(tf): [_bar(b) for b in bars]
                                 for tf, bars in histories.items()},
                     'price': price, 'direction': direction, 'as_of': as_of,
                     'recent_bars': [_bar(b) for b in recent_bars]})
    identity = {'schema': SCHEMA, 'algorithm_sha256': algorithm_sha256,
                'inputs': payload, 'reference': _pack(reference),
                'acquisition': _pack(acquisition)}
    return {**identity, 'snapshot_sha256': digest(identity)}

def replay(snapshot, algorithm_sha256):
    identity = {k: v for k, v in snapshot.items() if k != 'snapshot_sha256'}
    if snapshot.get('schema') != SCHEMA:
        raise ValueError('unsupported schema')
    if (snapshot.get('algorithm_sha256') != algorithm_sha256
            or algorithm_sha256 != runtime_algorithm_sha256()):
        raise ValueError('algorithm hash mismatch')
    if digest(identity) != snapshot.get('snapshot_sha256'):
        raise ValueError('snapshot integrity mismatch')
    p = _unpack(snapshot['inputs'])
    histories = {int(tf): [Candle(**b) for b in bars]
                 for tf, bars in p['histories'].items()}
    return mtf_liquidity.analyze_liquidity(histories, p['price'], p['direction'], p['as_of'],
                             [Candle(**b) for b in p['recent_bars']])
