"""Observational exact-call evidence; never a trading/delivery gate.

Only local trusted artifacts are accepted by replay (not a hostile JSON parser).
No secrets, network, pickle/eval or inferred historic availability. Snapshot rows
are immutable while retained; bounded eviction is explicit, not replay success.
"""
import hashlib
import json
import math
from pathlib import Path
import platform
import sqlite3
from types import SimpleNamespace
import mtf_liquidity

SCHEMA = 'mtf-assessment-exact-call-v1'
MAX_ROWS = 1000
MAX_PAYLOAD_BYTES = 524288  # 512 KiB; logical JSON bound, not SQLite/WAL bound
_CONSTANTS = ('TIMEFRAMES', 'LEFT', 'RIGHT', 'ATR_PERIOD', 'MAX_POOLS', 'CLOSE_GRACE_MS')


def pack(value):
    if isinstance(value, float) and not math.isfinite(value):
        return {'$float': 'nan' if math.isnan(value) else 'inf' if value > 0 else '-inf'}
    if isinstance(value, dict):
        return {str(k): pack(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [pack(v) for v in value]
    return value


def unpack(value):
    if isinstance(value, dict):
        if set(value) == {'$float'}:
            return float(value['$float'])
        return {k: unpack(v) for k, v in value.items()}
    if isinstance(value, list):
        return [unpack(v) for v in value]
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def algorithm_identity():
    return {'module_sha256': hashlib.sha256(Path(mtf_liquidity.__file__).read_bytes()).hexdigest(),
            'constants': pack({k: getattr(mtf_liquidity, k) for k in _CONSTANTS})}


def capture(histories, price, direction, as_of, recent_bars, *, reference, acquisition,
            recent_sources, captured_at):
    """Detach exact arguments synchronously BEFORE executor scheduling.

    Preserve all native/recent order, invalid and future bars: algorithm owns
    filtering. Only participating t/o/h/l/c are used by unchanged formula; v is
    irrelevant. Recent durations/sources are caller evidence, never inferred.
    """
    if any(type(tf) is not int for tf in histories):
        raise ValueError('integer timeframe keys required')
    if len(recent_sources) != len(recent_bars):
        raise ValueError('recent source metadata mismatch')
    def bar(b): return {k: getattr(b, k) for k in ('t', 'o', 'h', 'l', 'c')}
    inputs = pack({'histories': {str(tf): [bar(b) for b in bars] for tf, bars in histories.items()},
                   'price': price, 'direction': direction, 'as_of': as_of,
                   'recent_bars': [bar(b) for b in recent_bars]})
    # Canonical round trip freezes nested metadata too (no cache references).
    identity = json.loads(canonical({'schema': SCHEMA, 'algorithm': algorithm_identity(),
        'inputs': inputs, 'reference': pack(reference), 'acquisition': pack(acquisition),
        'recent_sources': pack(recent_sources), 'captured_at': captured_at,
        'clock_basis': 'corrected_estimate_or_local_if_unsynced',
        'availability_claim': 'observed_at_assessment_not_proven_available_at_detection',
        'runtime': {'python': platform.python_version(), 'implementation': platform.python_implementation()}}))
    return {**identity, 'input_sha256': digest(identity)}


def call_arguments(snapshot):
    """Fresh detached objects for the actual formula, never mutable caches."""
    p = unpack(snapshot['inputs'])
    return ({int(tf): [SimpleNamespace(**b) for b in bars] for tf, bars in p['histories'].items()},
            p['price'], p['direction'], p['as_of'],
            [SimpleNamespace(**b) for b in p['recent_bars']])


def assessment(snapshot, result, outcome, *, completed_at, partial=None):
    """Operational failures have no exact formula call/replay claim."""
    body = {'schema': SCHEMA, 'snapshot': snapshot, 'result': pack(result), 'outcome': outcome,
            'completed_at': completed_at, 'partial_acquisition': pack(partial) if partial else None}
    return {**body, 'assessment_sha256': digest(body)}


def verify(evidence):
    if evidence.get('schema') != SCHEMA:
        raise ValueError('unsupported assessment schema')
    if digest({k: v for k, v in evidence.items() if k != 'assessment_sha256'}) != evidence.get('assessment_sha256'):
        raise ValueError('assessment integrity mismatch')
    snap = evidence.get('snapshot')
    if snap is not None:
        if snap.get('schema') != SCHEMA or digest({k: v for k, v in snap.items() if k != 'input_sha256'}) != snap.get('input_sha256'):
            raise ValueError('input integrity mismatch')
    return evidence


def replay(evidence):
    verify(evidence)
    if evidence['outcome'] != 'calculated' or evidence['snapshot'] is None:
        raise ValueError('operational outcome has no reproducible formula result')
    if evidence['snapshot']['algorithm'] != algorithm_identity():
        raise ValueError('algorithm identity mismatch')
    result = mtf_liquidity.analyze_liquidity(*call_arguments(evidence['snapshot']))
    if pack(result) != evidence['result']:
        raise ValueError('replay result mismatch')
    return result


def init_schema(db):
    """Additive, idempotent migration; no legacy payload reconstruction."""
    db.executescript('''
      CREATE TABLE IF NOT EXISTS mtf_assessment_inputs(
        seq INTEGER PRIMARY KEY, table_name TEXT NOT NULL, record_id INTEGER NOT NULL,
        assessment_sha256 TEXT NOT NULL, payload TEXT NOT NULL,
        UNIQUE(table_name,record_id));
      CREATE TRIGGER IF NOT EXISTS mtf_assessment_no_update BEFORE UPDATE ON mtf_assessment_inputs
      BEGIN SELECT RAISE(ABORT,'immutable MTF assessment'); END;
    ''')
    for table in ('signals', 'manual_candidates'):
        db.executescript(f'''
          CREATE TRIGGER IF NOT EXISTS {table}_mtf_assessment_delete AFTER DELETE ON {table}
          BEGIN DELETE FROM mtf_assessment_inputs WHERE table_name='{table}' AND record_id=OLD.id; END;
        ''')


def persist(db, table, ident, data, evidence):
    """One transaction for result/reference/evidence/eviction; no inner commit.

    Existing row cannot be overwritten, even with a different hash. Caller must
    commit only after success; savepoint rolls back injected failures cleanly.
    Oversize keeps result+hash but explicitly stores no replayable inputs.
    """
    if table not in ('signals', 'manual_candidates'):
        raise ValueError('event table')
    verify(evidence)
    encoded = canonical(evidence)
    retained = len(encoded.encode()) <= MAX_PAYLOAD_BYTES
    new = dict(data)
    new['mtf_assessment'] = {'schema': SCHEMA, 'assessment_sha256': evidence['assessment_sha256'],
        'input_sha256': (evidence['snapshot'] or {}).get('input_sha256'),
        'outcome': evidence['outcome'],
        'capture': 'stored_subject_to_retention' if retained else 'not_stored_size_limit',
        'retention': {'max_rows': MAX_ROWS, 'max_payload_bytes': MAX_PAYLOAD_BYTES}}
    own_transaction = not db.in_transaction
    if own_transaction:
        db.execute('BEGIN')
    db.execute('SAVEPOINT mtf_evidence')
    try:
        # Do not create orphan evidence if a parent disappeared in a test/tool.
        if not db.execute(f'SELECT 1 FROM {table} WHERE id=?', (ident,)).fetchone():
            raise ValueError('assessment parent missing')
        if db.execute('SELECT 1 FROM mtf_assessment_inputs WHERE table_name=? AND record_id=?', (table,ident)).fetchone():
            raise ValueError('assessment already persisted')
        if retained:
            db.execute('INSERT INTO mtf_assessment_inputs(table_name,record_id,assessment_sha256,payload) VALUES(?,?,?,?)',
                       (table,ident,evidence['assessment_sha256'],encoded))
        db.execute(f'UPDATE {table} SET payload=? WHERE id=?',
                   (json.dumps(new, ensure_ascii=False), ident))
        db.execute('DELETE FROM mtf_assessment_inputs WHERE seq NOT IN (SELECT seq FROM mtf_assessment_inputs ORDER BY seq DESC LIMIT ?)', (MAX_ROWS,))
        db.execute('RELEASE mtf_evidence')
    except BaseException:
        db.execute('ROLLBACK TO mtf_evidence')
        db.execute('RELEASE mtf_evidence')
        if own_transaction:
            db.rollback()
        raise
    return new


def export_rows(db):
    return [{'table': t, 'record_id': ident, 'evidence': json.loads(payload)}
            for t,ident,payload in db.execute('SELECT table_name,record_id,payload FROM mtf_assessment_inputs ORDER BY seq')]
