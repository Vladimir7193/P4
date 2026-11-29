"""Deterministic, offline research-rule regression tests (stdlib unittest)."""
import copy
import unittest
from unittest.mock import patch

from engine import Candle, DEFAULT_RULES, aggregate, analogs, cci, entry_15s, five_wave, pivots


def entry_fixture(direction="long"):
    """A genuine six-pivot local impulse followed by a closed trendline cross.

    The higher-timeframe setup is constructed directly, not claimed to reproduce
    any proprietary indicator or a historical exchange signal.
    """
    anchors = [(0, 110), (20, 120), (26, 110), (32, 115),
               (38, 100), (46, 105), (52, 95), (58, 96), (59, 97)]
    prices = []
    for i in range(60):
        for (a, x), (b, y) in zip(anchors, anchors[1:]):
            if a <= i <= b:
                prices.append(x + (y-x)*(i-a)/(b-a))
                break
    bars = [Candle(i*15000, p, p+0.05, p-0.05, p, 1) for i, p in enumerate(prices)]
    if direction == "short":
        bars = [Candle(c.t, 220-c.o, 220-c.l, 220-c.h, 220-c.c, c.v) for c in bars]
    points = pivots(bars[:-1], 2)
    setup = {"direction": direction, "points": copy.deepcopy(points),
             "zone": {"low": 94, "high": 98, "tolerance": 0.25},
             "atr": 10, "confirmed_at": 55*15000,
             "id": direction+":fixture", "divergence": {"cci_a": -150, "cci_b": -100}}
    # Higher-timeframe wave precedes the independently formed local wave.
    for point in setup["points"]:
        point["t"] -= 60*15000
        point["confirmed_at"] -= 60*15000
    if direction == "short":
        setup["zone"].update(low=122, high=126)
    return bars, setup, copy.deepcopy(DEFAULT_RULES)


class AggregateTests(unittest.TestCase):
    def bars(self, n, start=0):
        return [Candle(start+i*60000, i+1, i+3, i, i+2, 2) for i in range(n)]

    def test_complete_only_ohlcv_sorted(self):
        source = self.bars(15)
        result = aggregate(list(reversed(source)), 7)
        self.assertEqual([c.t for c in result], [0, 420000])
        self.assertEqual(result[0], Candle(0, 1, 9, 0, 8, 14))

    def test_missing_duplicate_and_partial_buckets_are_not_manufactured(self):
        source = self.bars(14)
        for corrupt in (source[1:], source[:3]+source[4:], source+[source[2]]):
            with self.subTest(times=[c.t for c in corrupt]):
                self.assertEqual([c.t for c in aggregate(corrupt, 7)], [420000])
        self.assertEqual(aggregate(self.bars(6), 7), [])

    def test_utc_day_short_tail_omitted_not_carried_into_next_day(self):
        source = self.bars(20, 1430*60000)
        result = aggregate(source, 7)
        self.assertEqual([c.t for c in result], [1440*60000])
        # 1435 is a five-minute day-end bucket: it must NOT be emitted.
        self.assertTrue(all(c.t//86400000 == (c.t+419999)//86400000 for c in result))

    def test_epoch_can_cross_day_but_only_with_seven_real_minutes(self):
        start = (86400000//420000)*420000
        self.assertEqual(len(aggregate(self.bars(7, start), 7, "epoch")), 1)


class IndicatorTests(unittest.TestCase):
    def test_cci_flat_finite_and_warmup(self):
        result = cci([Candle(i*420000, 5, 5, 5, 5) for i in range(30)], 20)
        self.assertEqual(result[:19], [None]*19)
        self.assertEqual(result[19:], [0.0]*11)

    def test_pivot_needs_closed_right_wing_and_records_confirmation(self):
        bars = [Candle(i*15000, p, p+0.1, p-0.1, p) for i, p in enumerate([1, 2, 5, 3, 2])]
        self.assertEqual(pivots(bars[:4], 2), [])
        self.assertEqual(pivots(bars, 2), [{"i": 2, "t": 30000, "p": 5.1,
                                          "kind": "H", "confirmed_at": 60000}])

    def test_tied_or_outside_bars_not_pivots(self):
        tied = [Candle(i, 2, h, 1, 2) for i, h in enumerate([3, 3, 3])]
        self.assertEqual(pivots(tied, 1), [])
        outside = [Candle(0, 2, 3, 1, 2), Candle(1, 2, 5, 0, 2), Candle(2, 2, 3, 1, 2)]
        self.assertEqual(pivots(outside, 1), [])

    def test_five_wave_both_directions_valid_and_invalid(self):
        for direction in ("long", "short"):
            bars, setup, _ = entry_fixture(direction)
            points = setup["points"]
            self.assertEqual(len(points), 6)
            self.assertTrue(five_wave(points, direction))
            self.assertFalse(five_wave(points[:-1], direction))
            bad = copy.deepcopy(points)
            bad[2]["kind"] = bad[1]["kind"]
            self.assertFalse(five_wave(bad, direction))
            bad = copy.deepcopy(points)
            bad[4]["p"] = points[1]["p"]  # wave-four overlap
            self.assertFalse(five_wave(bad, direction))
            values = [120, 110, 115, 108, 109, 99]
            bad = [{"kind": k, "p": p if direction == "long" else -p}
                   for k, p in zip("HLHLHL" if direction == "long" else "LHLHLH", values)]
            self.assertFalse(five_wave(bad, direction), "wave three must not be shortest")


class EntryTests(unittest.TestCase):
    def reject(self, bars, setup, rules, reason):
        result, message = entry_15s(bars, setup, rules)
        self.assertIsNone(result)
        self.assertIn(reason, message)

    def test_positive_default_local_five_both_directions(self):
        for direction in ("long", "short"):
            with self.subTest(direction=direction):
                bars, setup, rules = entry_fixture(direction)
                result, reason = entry_15s(bars, setup, rules)
                self.assertIsNotNone(result, reason)
                self.assertEqual(result["time"], bars[-1].t+15000)
                self.assertEqual(result["bar_time"], bars[-1].t)
                self.assertGreaterEqual(result["rr"], rules["min_rr"])
                self.assertTrue(all(p["confirmed_at"] <= bars[-2].t for p in result["line_15s"]))
                self.assertIn("не точная копия", result["method"])

    def test_no_setup_insufficient_history_gap_and_preconfirmation(self):
        bars, setup, rules = entry_fixture()
        self.reject(bars, None, rules, "Накапливаются")
        self.reject(bars[-49:], setup, rules, "Накапливаются")
        self.reject(bars[:10]+bars[11:], setup, rules, "Разрыв")
        setup["confirmed_at"] = bars[-1].t+15000
        self.reject(bars, setup, rules, "после подтверждения")

    def test_strict_close_cross_not_wick_or_equal_or_already_crossed(self):
        for direction in ("long", "short"):
            bars, setup, rules = entry_fixture(direction)
            highs = [p for p in pivots(bars[:-1], 2) if p["kind"] == ("H" if direction == "long" else "L")]
            a, b = highs[-2:]
            level = lambda t: a["p"]+(b["p"]-a["p"])*(t-a["t"])/(b["t"]-a["t"])
            last = bars[-1]
            for close in (level(last.t), level(last.t)+(-0.1 if direction == "long" else 0.1)):
                changed = bars[:-1]+[Candle(last.t, last.o, last.h+5, last.l-5, close)]
                self.reject(changed, setup, rules, "закрытого пробоя")
            previous = bars[-2]
            crossed = level(previous.t)+(0.1 if direction == "long" else -0.1)
            changed = bars[:-2]+[Candle(previous.t, crossed, crossed+0.05, crossed-0.05, crossed), last]
            self.reject(changed, setup, rules, "закрытого пробоя")

    def test_zone_no_chase_rr_and_local_five_guards(self):
        bars, setup, rules = entry_fixture()
        setup["zone"].update(low=90, high=91, tolerance=0.01)
        self.reject(bars, setup, rules, "вне разрешённой зоны")
        bars, setup, rules = entry_fixture()
        rules["max_entry_atr"] = 0.01
        self.reject(bars, setup, rules, "не догоняем")
        bars, setup, rules = entry_fixture()
        rules["min_rr"] = 100
        self.reject(bars, setup, rules, "R/R")
        with patch("engine.five_wave", return_value=False):
            self.reject(bars, setup, rules, "пятиволновки")


class AnalogTests(unittest.TestCase):
    def test_outcomes_finish_before_query_and_matches_do_not_overlap(self):
        source = [Candle(i*420000, 100+i%9, 102+i%9, 99+i%9, 100+i%9) for i in range(200)]
        window, horizon = 24, 8
        result = analogs(source, window, horizon, 4)
        self.assertTrue(result)
        query_start = source[-window].t
        for match in result:
            self.assertLess(match["end"]+horizon*420000, query_start)
            self.assertLessEqual(abs(match["correlation"]), 1.00000001)
        for i, a in enumerate(result):
            for b in result[i+1:]:
                self.assertGreaterEqual(abs(a["start"]-b["start"]), window*420000)
        # Altering the held-out query changes similarity, never candidate outcomes.
        altered = source[:-window]+[Candle(c.t, c.o, c.h, c.l, c.c+30) for c in source[-window:]]
        original = {m["start"]: m["return_pct"] for m in result}
        for match in analogs(altered, window, horizon, 4):
            if match["start"] in original:
                self.assertEqual(match["return_pct"], original[match["start"]])

    def test_flat_short_and_query_gap_excluded(self):
        source = [Candle(i*420000, 1, 1, 1, 1) for i in range(100)]
        self.assertEqual(analogs(source), [])
        self.assertEqual(analogs(source[:20]), [])
        source = [Candle(i*420000, 1, 2, 0, 1+i%5) for i in range(100)]
        self.assertEqual(analogs(source[:-5]+source[-4:]), [])


if __name__ == "__main__":
    unittest.main()
