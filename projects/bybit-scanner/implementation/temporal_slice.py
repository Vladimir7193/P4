"""Contract A selection primitive; not yet wired into Scanner ingestion.

T is exchange UTC milliseconds. D/usable are local monotonic nanoseconds from
actual validated materialization, never candle close+grace. Only the current
observed revision is retained. Missing/evicted/older revisions fail closed;
this is NOT a historical revision ledger or a market availability assertion.
"""
from collections import OrderedDict
from dataclasses import dataclass
import math


class TemporalUnknown(ValueError):
    """Causal input cannot be established; do not emit an entry."""


def revision(c):
    values = (c.t, c.o, c.h, c.l, c.c, c.v)
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool)
               and math.isfinite(v) for v in values):
        raise TemporalUnknown('invalid_revision')
    return values


def clock(value):
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise TemporalUnknown('invalid_clock')
    return value


@dataclass(frozen=True)
class Slice:
    minutes: tuple
    seconds: tuple
    trigger_close_ms: int
    decision_mono_ns: int
    max_usable_mono_ns: int


class ObservedRevisions:
    """Bounded current-version index; call only after validation, on event loop.

    The caller must reset it on clock-domain/process restart; never hydrate
    timestamps from archived OHLC. Snapshot and select must be atomic with
    respect to ingestion. Eviction is explicit unknown, not a no-signal label.
    """
    def __init__(self, capacity=10000):
        if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity < 1:
            raise ValueError('capacity must be positive integer')
        self.capacity = capacity
        self.rows = OrderedDict()
        self.evicted = 0
        self.last_observed_ns = -1

    def observe(self, symbol, tf_seconds, candle, *, usable_mono_ns):
        at = clock(usable_mono_ns)
        if tf_seconds not in (15, 60):
            raise ValueError('unsupported raw timeframe')
        if at < self.last_observed_ns:
            raise TemporalUnknown('clock_regression')
        rev = revision(candle)
        key = (symbol, tf_seconds, candle.t)
        old = self.rows.get(key)
        # Reobserving identical current bytes does not move their first usability.
        first = old[1] if old is not None and old[0] == rev else at
        self.rows[key] = (rev, first)
        self.rows.move_to_end(key)
        self.last_observed_ns = at
        if len(self.rows) > self.capacity:
            self.rows.popitem(last=False)
            self.evicted += 1

    def select(self, symbol, minutes, seconds, *, trigger_close_ms, decision_mono_ns):
        T, D = clock(trigger_close_ms), clock(decision_mono_ns)
        max_usable = 0
        def choose(candles, tf):
            nonlocal max_usable
            selected = []
            previous = None
            for c in candles:
                rev = revision(c)
                if previous is not None and c.t <= previous:
                    raise TemporalUnknown('unordered_or_duplicate')
                previous = c.t
                if c.t + tf * 1000 > T:
                    continue
                observed = self.rows.get((symbol, tf, c.t))
                if observed is None or observed[0] != rev:
                    raise TemporalUnknown('revision_unknown')
                if observed[1] > D:
                    raise TemporalUnknown('revision_after_decision')
                max_usable = max(max_usable, observed[1])
                selected.append(c)
            return tuple(selected)
        mins, secs = choose(minutes, 60), choose(seconds, 15)
        if not mins or not secs or secs[-1].t + 15000 != T:
            raise TemporalUnknown('missing_trigger_or_setup_history')
        return Slice(mins, secs, T, D, max_usable)
