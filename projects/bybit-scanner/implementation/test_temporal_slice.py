"""Offline unit tests for the NOT-YET-INTEGRATED contract A primitive."""
import unittest
from engine import Candle
from temporal_slice import ObservedRevisions, TemporalUnknown


def c(t, close=1):
    return Candle(t, 1, max(1, close), min(1, close), close, 1)


class TemporalSliceTests(unittest.TestCase):
    def setUp(self):
        self.index = ObservedRevisions()
        self.minutes = [c(0), c(60000)]
        self.seconds = [c(45000), c(60000)]
        for tf, bars in ((60, self.minutes), (15, self.seconds)):
            for bar in bars:
                self.index.observe('X', tf, bar, usable_mono_ns=10)

    def select(self, **kwargs):
        return self.index.select('X', self.minutes, self.seconds,
            trigger_close_ms=kwargs.get('T', 75000), decision_mono_ns=kwargs.get('D', 10))

    def test_close_boundary_cuts_future_minute(self):
        s = self.select()
        self.assertEqual(s.minutes, (self.minutes[0],))
        self.assertEqual(s.seconds, tuple(self.seconds))
        self.assertEqual(s.max_usable_mono_ns, 10)

    def test_after_T_revision_is_allowed_when_usable_by_D(self):
        # Clocks have different domains; no false requirement usable<=T.
        self.seconds[-1] = c(60000, 2)
        self.index.observe('X', 15, self.seconds[-1], usable_mono_ns=100000000000)
        self.assertEqual(self.select(D=100000000000).trigger_close_ms, 75000)

    def test_unknown_history_fails_closed(self):
        self.minutes.insert(0, c(-60000))
        with self.assertRaisesRegex(TemporalUnknown, 'revision_unknown'): self.select()

    def test_unknown_future_row_is_excluded_not_required(self):
        self.minutes.append(c(120000))
        self.assertEqual(len(self.select().minutes), 1)

    def test_corrected_revision_not_usable_at_past_D(self):
        self.minutes[0] = c(0, 2)
        self.index.observe('X', 60, self.minutes[0], usable_mono_ns=11)
        with self.assertRaisesRegex(TemporalUnknown, 'after_decision'): self.select()
        self.assertEqual(self.select(D=11).minutes[0].c, 2)

    def test_old_snapshot_is_unknown_after_correction(self):
        self.index.observe('X', 60, c(0, 2), usable_mono_ns=11)
        with self.assertRaisesRegex(TemporalUnknown, 'revision_unknown'): self.select(D=11)

    def test_eviction_is_unknown(self):
        self.index = ObservedRevisions(capacity=1)
        self.index.observe('X', 60, self.minutes[0], usable_mono_ns=10)
        self.index.observe('X', 15, self.seconds[-1], usable_mono_ns=10)
        self.assertEqual(self.index.evicted, 1)
        with self.assertRaises(TemporalUnknown): self.select()

    def test_wrong_symbol_does_not_reuse_provenance(self):
        with self.assertRaises(TemporalUnknown):
            self.index.select('Y', self.minutes, self.seconds, trigger_close_ms=75000, decision_mono_ns=10)

    def test_missing_exact_trigger_rejected(self):
        with self.assertRaisesRegex(TemporalUnknown, 'missing_trigger'): self.select(T=80000)

    def test_duplicate_input_rejected(self):
        self.seconds.append(self.seconds[-1])
        with self.assertRaisesRegex(TemporalUnknown, 'duplicate'): self.select()

    def test_clock_regression_rejected(self):
        with self.assertRaisesRegex(TemporalUnknown, 'clock_regression'):
            self.index.observe('X', 60, c(0), usable_mono_ns=9)

    def test_invalid_clocks_rejected(self):
        for value in (None, float('nan'), -1, True):
            with self.subTest(value=value), self.assertRaises(TemporalUnknown): self.select(D=value)

    def test_identical_frozen_inputs_reproduce(self):
        self.assertEqual(self.select(), self.select())

    def test_same_revision_keeps_actual_first_observation(self):
        self.index.observe('X', 60, self.minutes[0], usable_mono_ns=20)
        self.assertEqual(self.select().max_usable_mono_ns, 10)


if __name__ == '__main__': unittest.main()
