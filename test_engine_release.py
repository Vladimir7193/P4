"""Offline release regressions: scheduled UTC rollover is not missing data.

Synthetic prices demonstrate mechanics, not historical or proprietary parity.
No server import, credentials, network, or mocked strategy gates.
"""
import unittest
from dataclasses import replace

from engine import (Candle, DEFAULT_RULES, aggregate, cci, contiguous,
                    divergence_events, entry_15s, setup_7m)
from divergence import oscillator_divergences
from test_engine import entry_fixture

STEP = 420000
DAY = 86400000
ACTUAL_SAVED_RULES = {**DEFAULT_RULES, "divergence_mode": "oscillator_pivots",
                      "div_show_hidden": True}


def prices_at(anchors, size):
    return [next(x + (y-x)*(i-a)/(b-a)
                 for (a, x), (b, y) in zip(anchors, anchors[1:]) if a <= i <= b)
            for i in range(size)]


def positive_history(direction="long", midnight=False, oscillator=False):
    anchors = [(0, 110), (8, 118), (20, 85), (30, 130), (45, 108),
               (60, 120), (70, 105), (80, 112), (84, 90), (90, 99),
               (104, 84.5), (107, 84.6)]
    bars = [Candle(i*STEP, p, p+.1, p-.1, p, 1)
            for i, p in enumerate(prices_at(anchors, 108))]
    bars[20] = Candle(20*STEP, 87, 87.1, 83.9, 87, 1)
    bars[104] = Candle(104*STEP, 84.5, 84.6, 84.0, 84.5, 1)
    if oscillator:
        for i in range(108, 114):
            p = 84.6 + (i-107)*.03
            bars.append(Candle(i*STEP, p, p+.1, p-.1, p, 1))
    if midnight:
        offset = (1428-80*7)*60000
        bars = [replace(c, t=c.t+offset+(300000 if i >= 81 else 0))
                for i, c in enumerate(bars)]
    if direction == "short":
        bars = [Candle(c.t, 200-c.o, 200-c.l, 200-c.h, 200-c.c, c.v) for c in bars]
    return bars


def complete_market(direction="long", midnight=False):
    source = positive_history()[:107]
    fine = [Candle(c.t+j*15000, c.c, c.h if j == 0 else c.c,
                   c.l if j == 0 else c.c, c.c, 1) for c in source for j in range(28)]
    local = [(0, 85), (20, 85.2), (26, 84.8), (32, 85.0), (38, 84.4),
             (46, 84.6), (52, 84.2), (58, 84.24), (59, 84.28)]
    fine = fine[:105*28] + [Candle(105*STEP+i*15000, p, p+.002, p-.002, p, 1)
                             for i, p in enumerate(prices_at(local, 60))]
    if midnight:
        offset = (1428-80*7)*60000
        fine = [replace(c, t=c.t+offset+(300000 if i >= 81*28 else 0))
                for i, c in enumerate(fine)]
    minute = []
    for i in range(0, len(fine)-3, 4):
        group = fine[i:i+4]
        minute.append(Candle(group[0].t, group[0].o, max(c.h for c in group),
                             min(c.l for c in group), group[-1].c, sum(c.v for c in group)))
    if midnight:
        p = next(c.c for c in minute if c.t == 1427*60000)
        minute += [Candle(i*60000, p, p, p, p, 4) for i in range(1435, 1440)]
        minute.sort(key=lambda c: c.t)
    if direction == "short":
        minute, fine = [[Candle(c.t, 200-c.o, 200-c.l, 200-c.h, 200-c.c, c.v)
                         for c in data] for data in (minute, fine)]
    return minute, fine


class RolloverTests(unittest.TestCase):
    def test_only_exact_utc_day_transition_is_permitted(self):
        pair = [Candle(1428*60000, 1, 2, 0, 1), Candle(DAY, 1, 2, 0, 1)]
        self.assertTrue(contiguous(pair, STEP, "utc_day"))
        self.assertFalse(contiguous(pair, STEP))
        self.assertFalse(contiguous(pair, STEP, "epoch"))
        self.assertFalse(contiguous(pair, 60000, "utc_day"))
        for delta in (-STEP, -60000, 1, 60000, STEP, DAY):
            self.assertFalse(contiguous([pair[0], replace(pair[1], t=DAY+delta)], STEP, "utc_day"))
        self.assertFalse(contiguous([replace(c, t=c.t+60000) for c in pair], STEP, "utc_day"))

    def test_cci_rollover_matches_same_prices_without_rollover(self):
        for source in ("hlc3", "close", "ohlc4"):
            normal = positive_history()
            midnight = positive_history(midnight=True)
            self.assertEqual(cci(normal, 20, source, STEP),
                             cci(midnight, 20, source, STEP, "utc_day"))
            self.assertTrue(all(x is None for x in cci(midnight, 20, source, STEP)[81:100]))
            broken = midnight[:85]+midnight[86:]
            self.assertEqual(cci(broken, 20, source, STEP, "utc_day")[85:104], [None]*19)

    def test_default_and_saved_rules_both_directions_midnight_and_real_gap(self):
        for rules in (DEFAULT_RULES, ACTUAL_SAVED_RULES):
            osc = rules["divergence_mode"] == "oscillator_pivots"
            for direction in ("long", "short"):
                with self.subTest(mode=rules["divergence_mode"], direction=direction):
                    baseline = positive_history(direction, oscillator=osc)[:110]
                    midnight = positive_history(direction, True, osc)[:110]
                    normal, reason = setup_7m(baseline, rules)
                    self.assertIsNotNone(normal, reason)
                    setup, reason = setup_7m(midnight, rules)
                    self.assertIsNotNone(setup, reason)
                    self.assertEqual(setup["divergence"]["type"], "regular")
                    self.assertEqual(setup["direction"], direction)
                    self.assertEqual([p["p"] for p in setup["points"]], [p["p"] for p in normal["points"]])
                    for missing in (79, 81, 85, 100):
                        broken, reason = setup_7m(midnight[:missing]+midnight[missing+1:], rules)
                        self.assertIsNone(broken, (missing, reason))
                    self.assertIsNone(setup_7m(midnight, {**rules, "anchor_7m": "epoch"})[0])
                    if osc:
                        self.assertIsNone(setup_7m(midnight[:109], rules)[0])
                        first, reason = setup_7m(midnight[:110], rules)
                        self.assertIsNotNone(first, reason)
                        self.assertEqual(first["confirmed_at"], midnight[109].t+STEP)
                        self.assertEqual(first["confirmed_at"]-midnight[104].t-STEP, 5*STEP)
                        extended = positive_history(direction, True, True)
                        self.assertIsNotNone(setup_7m(extended[:113], rules)[0])
                        self.assertIn("устарел", setup_7m(extended, rules)[1])

    def test_oscillator_rollover_retains_history_real_gap_and_nonfinite_reset(self):
        values = [4, 2, -5, 2, 4, 3, -2, 3, 4]
        # Scheduled midnight lies between the two troughs at indices 2 and 6.
        bars = [Candle(1428*60000+(i-3)*STEP+(300000 if i >= 4 else 0),
                       100, 105, 90 if i == 2 else 85 if i == 6 else 95, 100)
                for i in range(9)]
        def events(data, oscillator=values, **kwargs):
            return oscillator_divergences(data, oscillator, 1, 1, 3, 3, anchor="utc_day", **kwargs)
        self.assertEqual(len(events(bars)), 1)
        self.assertEqual(oscillator_divergences(bars, values, 1, 1, 3, 3), [])
        self.assertEqual(events([replace(c, t=c.t+(STEP if i >= 5 else 0))
                                 for i, c in enumerate(bars)]), [])
        for invalid in (None, float("nan"), float("inf")):
            changed = values[:]
            changed[4] = invalid
            self.assertEqual(events(bars, changed), [])

    def test_complete_minute_market_midnight_now_passes_and_real_gap_fails(self):
        for direction in ("long", "short"):
            for midnight in (False, True):
                minute, fine = complete_market(direction, midnight)
                self.assertTrue(contiguous(minute, 60000))
                bars = aggregate(minute, 7)
                setup, reason = setup_7m(bars, DEFAULT_RULES)
                self.assertIsNotNone(setup, reason)
                signal, reason = entry_15s(fine, setup, DEFAULT_RULES)
                self.assertIsNotNone(signal, reason)
                # Removing a REAL minute must still invalidate the 7m setup.
                damaged = minute[:85*7]+minute[85*7+1:]
                self.assertIsNone(setup_7m(aggregate(damaged, 7), DEFAULT_RULES)[0])


class ContinuousSuffixTests(unittest.TestCase):
    def test_gap_recovers_after_fifty_real_bars_not_entire_240_window(self):
        for direction in ("long", "short"):
            bars, setup, rules = entry_fixture(direction)
            # A gap just before the complete sixty-bar positive local fixture.
            prefix = [replace(bars[0], t=-15000*i) for i in range(100, 1, -1)]
            recovered, reason = entry_15s(prefix+bars, setup, rules)
            self.assertIsNotNone(recovered, reason)
            baseline, _ = entry_15s(bars, setup, rules)
            self.assertEqual(recovered, baseline)
            # Fifty actual bars is enough; local extrema still entirely present.
            self.assertIsNotNone(entry_15s(bars[:9]+bars[10:], setup, rules)[0])
            blocked, reason = entry_15s(bars[:10]+bars[11:], setup, rules)
            self.assertIsNone(blocked)
            self.assertIn("49/50", reason)

    def test_old_local_pivots_cannot_leak_across_gap(self):
        bars, setup, rules = entry_fixture()
        # Before-gap fixture would authorize entry; after-gap suffix is flat.
        suffix = [Candle(1000000+i*15000, 97, 97.05, 96.95, 97, 1) for i in range(60)]
        blocked, reason = entry_15s(bars+suffix, setup, rules)
        self.assertIsNone(blocked)
        self.assertIn("локальной пятиволновки", reason)

    def test_duplicates_and_reverse_time_reset_suffix_too(self):
        bars, setup, rules = entry_fixture()
        for t in (bars[-20].t, bars[-20].t-15000):
            changed = bars[:-19]+[replace(c, t=c.t-15000+(t-bars[-20].t)) for c in bars[-19:]]
            signal, reason = entry_15s(changed, setup, rules)
            self.assertIsNone(signal)
            self.assertIn("Разрыв", reason)


class SetupReasonTests(unittest.TestCase):
    def test_reasons_identify_actual_failed_gate(self):
        self.assertIn("Недостаточно истории", setup_7m([], DEFAULT_RULES)[1])
        flat = [Candle(i*STEP, 100, 101, 99, 100) for i in range(108)]
        self.assertIn("пивотов", setup_7m(flat, DEFAULT_RULES)[1])
        bars = positive_history()
        self.assertIn("устарел", setup_7m(bars, {**DEFAULT_RULES, "max_setup_bars": 0})[1])
        no_zone = bars[:]
        no_zone[20] = replace(no_zone[20], l=86.9)
        self.assertIn("исторической зоны", setup_7m(no_zone, DEFAULT_RULES)[1])
        broken = bars[:85]+bars[86:]
        self.assertIn("разрыв", setup_7m(broken, DEFAULT_RULES)[1])


if __name__ == "__main__":
    unittest.main()
