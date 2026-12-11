"""Bounded process-local telemetry. Never decides eligibility or sends messages.
No market requests, SQLite writes, background tasks or raw-input replay storage.
"""
from collections import Counter, OrderedDict, deque
import hashlib
import json
import time


class ScanObservation:
    def __init__(self, capacity=4096, attempt_capacity=256):
        self.capacity = capacity
        self.rows = OrderedDict()
        self.last = {}
        self.generations = Counter()
        self.totals = Counter()
        self.attempts = deque(maxlen=attempt_capacity)
        self.attempt_capacity = attempt_capacity

    def reset(self, symbol):
        if symbol not in self.generations and len(self.generations) >= self.capacity:
            self.totals["generation_capacity_failures"] += 1
            raise RuntimeError("symbol generation capacity exceeded")
        self.generations[symbol] += 1
        for row in self.rows.values():
            if row['symbol'] == symbol and row['outcome'] in ('scheduled', 'started', 'computed'):
                row['outcome'] = 'generation_ended'
                self.totals['generation_ended'] += 1
        # No unbounded per-symbol history after a reset.
        self.last = {k: v for k, v in self.last.items() if k[0] != symbol}

    def register(self, symbol, bars, rules, boundary, run_id, now):
        rule_hash = hashlib.sha256(json.dumps(rules, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        scope = (symbol, self.generations[symbol], boundary, rule_hash)
        eligible = [c for c in bars if c.t >= boundary and c.t+15000 <= now]
        if not eligible:
            return None
        last = self.last.get(scope)
        # First observation establishes a baseline, never invents past coverage.
        new = [eligible[-1]] if last is None else [c for c in eligible if c.t > last]
        if last is not None and new and new[0].t > last+15000:
            self.totals["observed_time_gaps_unknown_closes"] += 1
        if len(new) > self.capacity:
            self.totals['unretained_new_prefixes'] += len(new)-self.capacity
            new = new[-self.capacity:]
        for c in new:
            key = (run_id, *scope, c.t+15000)
            if key not in self.rows:
                self.rows[key] = dict(identity=list(key), symbol=symbol, bar_close_at=c.t+15000,
                    stream_generation=scope[1], boundary=boundary, rules_hash=rule_hash,
                    outcome='scheduled', evaluated=False, attempts=0, discard_reasons=[],
                    scheduled_at=now, scheduled_monotonic=time.monotonic())
                self.totals['expected_observed'] += 1
        self.last[scope] = eligible[-1].t
        # Bound auxiliary maps as well as records (rule edits / symbol churn).
        while len(self.last) > self.capacity:
            del self.last[next(iter(self.last))]
            self.totals['scope_evictions'] += 1
        latest_key = (run_id, *scope, eligible[-1].t+15000)
        for key, row in self.rows.items():
            if key[0:5] == latest_key[0:5] and row['bar_close_at'] < latest_key[-1] and row['outcome'] == 'scheduled':
                row['outcome'] = 'superseded_before_start'
                self.totals['superseded_before_start'] += 1
        while len(self.rows) > self.capacity:
            _, old = self.rows.popitem(last=False)
            self.totals['evicted_records'] += 1
            if old['outcome'] in ('scheduled', 'started', 'computed'):
                self.totals['evicted_pending'] += 1
        return latest_key

    def mark(self, key, outcome, now, reasons=None, positive=None):
        row = self.rows.get(key)
        if row is None:
            self.totals['unmatched_updates'] += 1
            return
        row['outcome'] = outcome
        row['updated_at'] = now
        self.totals[outcome] += 1
        if outcome == 'started':
            row['attempts'] += 1
            row['last_start_age_ms'] = now-row['bar_close_at']
            row['last_schedule_to_start_ms'] = max(0, (time.monotonic()-row['scheduled_monotonic'])*1000)
        if outcome == 'computed':
            row['evaluated'] = True
            row['last_computed_positive'] = positive
        if reasons:
            row['discard_reasons'] = sorted(set(reasons))

    def actionability(self, data, bars, now):
        after = [c for c in bars if c.t >= data['time'] and c.t+15000 <= now]
        closed = [c for c in bars if c.t+15000 <= now]
        long = data['direction'] == 'long'
        stop_seen = any(c.l <= data['stop'] if long else c.h >= data['stop'] for c in after)
        target_seen = any(c.h >= data['target'] if long else c.l <= data['target'] for c in after)
        if len(self.attempts) == self.attempt_capacity:
            self.totals['actionability_evictions'] += 1
        self.attempts.append(dict(symbol=data['symbol'], setup_id=data['setup_id'], at=now,
            trigger_close_at=data['time'], trigger_age_ms=now-data['time'],
            latest_closed_reference=closed[-1].c if closed else None,
            latest_closed_at=closed[-1].t+15000 if closed else None,
            observed_post_trigger_bars=len(after),
            stop_traversed_in_observed_closed_bars=True if stop_seen else None,
            target_traversed_in_observed_closed_bars=True if target_seen else None,
            semantics='observed closed OHLC only; null means unknown, never actionable/fill; no rejection'))

    def snapshot(self):
        rows = [{k:v for k,v in r.items() if k != 'scheduled_monotonic'} for r in self.rows.values()]
        return dict(version='scan-observation-v1', storage='bounded_process_local_not_persisted',
            capacity=self.capacity, cumulative=dict(self.totals), retained=len(rows),
            outcomes=dict(Counter(r['outcome'] for r in rows)),
            evaluated_retained=sum(r['evaluated'] for r in rows), rows=rows,
            actionability_attempts=list(self.attempts),
            limits=['Expected universe starts at first observed latest prefix per scope, then observed newer closed bars at scheduling/start; not all exchange closes.',
                    'No causal replay, no recall/precision; computed positive is not persisted baseline or author entry.',
                    'Outcomes are latest attempt per identity; cumulative stage counters are attempts, not unique identity denominators.',
                    'Restart clears telemetry; eviction/scope loss counters limit coverage claims; no claim of full history.',
                    'Actionability uses only retained completed OHLC, not ticks, executable quote, fill or new filter.'])
