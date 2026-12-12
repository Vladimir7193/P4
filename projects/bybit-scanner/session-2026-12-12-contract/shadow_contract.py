"""Research-only selection oracle. Not imported by scanner; no trading gates.

Two independent cutoffs: market event close and local usable-at observation.
This selects raw revisions only; caller must recompute ALL derived features.
"""
from dataclasses import dataclass
import hashlib
import json

@dataclass(frozen=True)
class Revision:
    symbol: str
    timeframe_ms: int
    open_at: int
    usable_at: int
    ingress_seq: int
    generation: str
    payload_hash: str

    @property
    def close_at(self):
        return self.open_at + self.timeframe_ms


def select(revisions, *, symbol, generation, event_cutoff, knowledge_cutoff):
    """As-of selection from a COMPLETE ledger. Absence never proves coverage.

    usable_at is recorded at local validation/insertion into usable cache,
    not exchange timestamp. seq orders revisions sharing the same timestamp.
    Input order must not determine the result. Clocks here share a documented
    local/UTC mapping; production clock jumps need separate validity controls.
    """
    if knowledge_cutoff < event_cutoff:
        raise ValueError('decision precedes event cutoff')
    selected, seen = {}, {}
    for r in revisions:
        if (r.timeframe_ms <= 0 or r.usable_at < r.close_at
                or r.ingress_seq < 0 or not r.payload_hash):
            raise ValueError('invalid or unclosed revision')
        if r.symbol != symbol or r.generation != generation:
            continue
        # seq is a unique local ordering key within symbol/generation.
        if r.ingress_seq in seen and seen[r.ingress_seq] != r:
            raise ValueError('conflicting ingress sequence')
        seen[r.ingress_seq] = r
        if r.close_at > event_cutoff or r.usable_at > knowledge_cutoff:
            continue
        key = (r.timeframe_ms, r.open_at)
        prior = selected.get(key)
        if prior is None or (r.usable_at, r.ingress_seq) > (prior.usable_at, prior.ingress_seq):
            selected[key] = r
    return tuple(selected[k] for k in sorted(selected))


def fingerprint(rows):
    values = [r.__dict__ for r in sorted(rows, key=lambda r:(r.symbol,r.generation,r.timeframe_ms,r.open_at))]
    return hashlib.sha256(json.dumps(values,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def audit_dependency_horizon(*, trigger_close, decision_at, max_input_close,
                             max_input_usable_at):
    """Necessary conditions, NOT proof of complete provenance or eligibility."""
    if trigger_close is None or decision_at is None:
        return {'state':'unknown', 'event_time_ok':None, 'decision_time_ok':None}
    if trigger_close > decision_at:
        raise ValueError('trigger in decision future')
    def le(value, cutoff):
        return None if value is None else value <= cutoff
    def conjunction(a, b):
        if a is False or b is False: return False
        if a is None or b is None: return None
        return True
    return {'state':'observed_bounds_only',
            'event_time_ok':conjunction(le(max_input_close, trigger_close), le(max_input_usable_at, decision_at)),
            'decision_time_ok':conjunction(le(max_input_close, decision_at), le(max_input_usable_at, decision_at))}
