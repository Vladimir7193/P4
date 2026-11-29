"""Offline condition fixtures; NOT a TradingView parity certification."""
import copy
import random
import unittest
from unittest.mock import patch

from divergence import oscillator_divergences
from engine import Candle, DEFAULT_RULES, cci, divergence_events, setup_7m

STEP = 420000


def fixture(values=None, direction="long", hidden=False):
    values = values or [4, 2, -5, 2, 4, 3, -2, 3, 4]
    bars = [Candle(i*STEP, 100, 105, 95, 100) for i in range(len(values))]
    bars[2] = Candle(2*STEP, 100, 105, 90, 100)
    bars[6] = Candle(6*STEP, 100, 105, 92 if hidden else 85, 100)
    if direction == "short":
        values = [-v if v is not None else None for v in values]
        bars = [Candle(c.t, 200-c.o, 200-c.l, 200-c.h, 200-c.c) for c in bars]
    return bars, values


class DivergenceTests(unittest.TestCase):
    def events(self, bars, values, **kwargs):
        return oscillator_divergences(bars, values, left=1, right=1,
                                      range_min=3, range_max=3, **kwargs)

    def test_regular_both_directions_and_confirmation_close(self):
        for direction in ("long", "short"):
            bars, values = fixture(direction=direction)
            events = self.events(bars, values)
            self.assertEqual(len(events), 1)
            event = events[0]
            self.assertEqual((event["a"]["i"], event["b"]["i"]), (2, 6))
            self.assertEqual(event["direction"], direction)
            self.assertEqual(event["type"], "regular")
            self.assertEqual(event["range_bars"], 3)
            self.assertEqual(event["confirmed_at"], 8*STEP)

    def test_no_event_until_right_candle_closed_and_prefix_stability(self):
        bars, values = fixture()
        self.assertEqual(self.events(bars[:7], values[:7]), [])
        first = self.events(bars[:8], values[:8])
        self.assertEqual(first, self.events(bars, values))
        for size in range(1, len(bars)+1):
            self.assertEqual(self.events(bars[:size], values[:size]),
                             [e for e in first if e["confirmed_at"] <= size*STEP])

    def test_pine_shifted_range_not_raw_pivot_distance(self):
        bars, values = fixture()
        for low, high, expected in ((3, 3, 1), (4, 4, 0), (0, 2, 0), (0, 3, 1)):
            self.assertEqual(len(oscillator_divergences(bars, values, 1, 1, low, high)), expected)

    def test_hidden_both_directions_opt_in_only(self):
        for direction in ("long", "short"):
            bars, values = fixture(values=[4, 2, -2, 2, 4, 3, -5, 3, 4],
                                   direction=direction, hidden=True)
            self.assertEqual(self.events(bars, values), [])
            events = self.events(bars, values, hidden=True)
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["type"], "hidden")
            self.assertEqual(events[0]["direction"], direction)

    def test_equal_price_or_equal_oscillator_not_divergence(self):
        bars, values = fixture()
        equal_price = list(bars)
        equal_price[6] = Candle(6*STEP, 100, 105, 90, 100)
        self.assertEqual(self.events(equal_price, values), [])
        values[6] = values[2]
        self.assertEqual(self.events(bars, values), [])

    def test_only_previous_same_type_pivot_is_compared(self):
        bars, values = fixture(values=[4, 2, -5, 2, -1, 3, -2, 3, 4])
        # Intervening low i=4 updates valuewhen even without a divergence.
        self.assertEqual(self.events(bars, values), [])

    def test_rightmost_tie_and_no_flat_pivots(self):
        bars, values = fixture(values=[4, -5, -5, 2, 4, -2, -2, 3, 4])
        events = self.events(bars, values)
        self.assertEqual([e["b"]["i"] for e in events], [6])
        self.assertEqual(self.events(bars, [0]*len(bars)), [])

    def test_asymmetric_pivot_window(self):
        bars, values = fixture()
        events = oscillator_divergences(bars, values, 2, 1, 3, 3)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["confirmed_at"], 8*STEP)

    def test_gap_none_nan_inf_reset_history(self):
        bars, values = fixture()
        gapped = [Candle(c.t+(STEP if i >= 4 else 0), c.o, c.h, c.l, c.c)
                  for i, c in enumerate(bars)]
        self.assertEqual(self.events(gapped, values), [])
        for missing in (None, float('nan'), float('inf')):
            broken = list(values)
            broken[4] = missing
            self.assertEqual(self.events(bars, broken), [])

    def test_input_validation(self):
        bars, values = fixture()
        with self.assertRaises(ValueError):
            self.events(bars, values[:-1])
        for params in ((0, 1, 0, 3), (1, True, 0, 3), (1, 1, 4, 3)):
            with self.assertRaises(ValueError):
                oscillator_divergences(bars, values, *params)

    def test_default_range_and_five_bar_confirmation(self):
        # Two asymmetric troughs, far enough apart for default windows.
        values = [float(abs(i-10)) for i in range(19)]
        values += [float(abs(i-25)+2) for i in range(19, 33)]
        bars = [Candle(i*STEP, 100, 105, 95 if i != 25 else 90, 100)
                for i in range(len(values))]
        events = oscillator_divergences(bars, values)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["confirmed_at"], 31*STEP)
        self.assertEqual(events[0]["b"]["t"], 25*STEP)


class SetupIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.bars = [Candle(i*STEP, 100, 101, 99, 100) for i in range(64)]
        self.points = [{"i": i, "t": i*STEP, "p": p, "kind": kind,
                        "confirmed_at": (i+2)*STEP}
                       for i, p, kind in zip((5, 15, 25, 40, 48, 55),
                                              (120, 100, 110, 90, 95, 80), "HLHLHL")]
        for point in self.points:
            i, p = point["i"], point["p"]
            self.bars[i] = Candle(i*STEP, 100, max(101, p), min(99, p), 100)
        anchors = [(0, 20), (40, -100), (48, 20), (55, -50), (63, 20)]
        self.values = []
        for i in range(64):
            for (a, x), (b, y) in zip(anchors, anchors[1:]):
                if a <= i <= b:
                    self.values.append(x+(y-x)*(i-a)/(b-a))
                    break
        self.rules = copy.deepcopy(DEFAULT_RULES)
        self.rules["divergence_mode"] = "oscillator_pivots"

    def setup(self, size=64):
        with patch('engine.cci', return_value=self.values[:size]), \
                patch('engine.pivots', return_value=self.points), \
                patch('engine.historical_zone', return_value={"low": 79, "high": 101, "tolerance": 1}):
            return setup_7m(self.bars[:size], self.rules)[0]

    def test_strict_wave_match_positive_and_later_confirmation(self):
        setup = self.setup()
        self.assertIsNotNone(setup)
        self.assertEqual(setup["confirmed_at"], 61*STEP)
        self.assertEqual(setup["divergence"]["mode"], "oscillator_pivots")
        self.assertIsNone(self.setup(60))
        self.assertIsNotNone(self.setup(61))

    def test_unrelated_or_hidden_event_never_authorizes_setup(self):
        event = divergence_events(self.bars, self.rules, self.values)[0]
        for variant in ("hidden", "unrelated"):
            changed = copy.deepcopy(event)
            if variant == "hidden":
                changed["type"] = "hidden"
            else:
                changed["b"]["t"] -= STEP
            with patch('engine.divergence_events', return_value=[changed]):
                self.assertIsNone(self.setup())

    def test_legacy_mode_does_not_require_oscillator_pivot_confirmation(self):
        self.rules["divergence_mode"] = "price_waves"
        setup = self.setup(60)
        self.assertIsNotNone(setup)
        self.assertEqual(setup["confirmed_at"], 58*STEP)
        self.assertEqual(setup["divergence"]["mode"], "price_waves")

    def test_cci_default_unchanged_and_selectable_source(self):
        self.assertEqual(cci(self.bars), cci(self.bars, 20, 'hlc3'))
        self.assertNotEqual(cci(self.bars, 20, 'close'), cci(self.bars, 20, 'hlc3'))
        varied = [Candle(c.t, 100+(i % 3)*0.1, c.h, c.l, c.c)
                  for i, c in enumerate(self.bars)]
        self.assertNotEqual(cci(varied, 20, 'ohlc4'), cci(varied, 20, 'hlc3'))
        with self.assertRaises(ValueError):
            cci(self.bars, 20, 'unknown')

    def test_post_gap_cci_and_events_equal_independent_segment(self):
        rng = random.Random(0)
        bars = []
        for i in range(70):
            close = 100+rng.uniform(-10, 10)
            bars.append(Candle((i+(i >= 35))*STEP, close,
                               close+rng.uniform(1, 8), close-rng.uniform(1, 8), close))
        rules = {**DEFAULT_RULES, "cci_source": "close", "div_left": 1,
                 "div_right": 1, "div_range_min": 0}
        full_values = cci(bars, 20, 'close', step=STEP)
        self.assertEqual(full_values[35:54], [None]*19)
        self.assertEqual(full_values[35:], cci(bars[35:], 20, 'close', step=STEP))
        full = [e for e in divergence_events(bars, rules) if e['b']['i'] >= 35]
        separate = divergence_events(bars[35:], rules)
        for event in separate:
            for point in ('a', 'b'):
                event[point]['i'] += 35
        self.assertEqual(full, separate)


if __name__ == '__main__':
    unittest.main()
