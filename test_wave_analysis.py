"""Strict offline regression tests. Run: python -m unittest -v test_wave_analysis."""
import copy
import json
import math
import random
import unittest
from dataclasses import replace

from engine import Candle
from wave_analysis import analyze, _shapes, _subwaves


STEP = 60_000


def bars(values, step=STEP, start=0, radius=.05):
    return [Candle(start+i*step, p, p+radius, p-radius, p) for i, p in enumerate(values)]


def path(vertices, spacing=4, tail=3):
    values = []
    for a, b in zip(vertices, vertices[1:]):
        values.extend(a+(b-a)*i/spacing for i in range(spacing))
    values.append(vertices[-1])
    if tail:
        slope = 1 if vertices[-1] > vertices[-2] else -1
        values.extend(vertices[-1]+slope*.1*i for i in range(1, tail+1))
    return bars(values)


def points(values, spacing=4):
    first = "L" if values[1] > values[0] else "H"
    return [{"i": i*spacing, "t": i*spacing*STEP, "p": p,
             "kind": first if i % 2 == 0 else ("H" if first == "L" else "L"),
             "confirmed_at": (i*spacing+1)*STEP, "segment": 0}
            for i, p in enumerate(values)]


def mirror(data, center=300):
    return [Candle(c.t, center-c.o, center-c.l, center-c.h, center-c.c, c.v) for c in data]


class WaveAnalysisTests(unittest.TestCase):
    def impulse(self):
        return path([115, 100, 120, 110, 145, 125, 165, 150], spacing=5)

    def test_empty_contract(self):
        result = analyze([], STEP)
        self.assertTrue({"patterns", "levels", "zones", "summary", "warnings",
                         "ranking", "evolution"}.issubset(result))
        self.assertEqual(result["summary"]["bars_analyzed"], 0)
        self.assertIsNone(result["summary"]["as_of"])
        self.assertIsNone(result["summary"]["main_candidate_id"])
        json.dumps(result, allow_nan=False)

    def test_long_short_impulses_and_level_types(self):
        original = self.impulse()
        for data, direction in ((original, "up"), (mirror(original), "down")):
            with self.subTest(direction=direction):
                result = analyze(data, STEP)
                impulses = [p for p in result["patterns"] if p["type"] == "impulse"]
                self.assertTrue(impulses)
                p = next(p for p in impulses if p["degree"] == "wing_1")
                self.assertEqual(p["direction"], direction)
                self.assertEqual(p["status"], "structural_only")
                self.assertFalse(p["evidence"]["count_verified"])
                self.assertFalse(p["evidence"]["elliott_fully_validated"])
                self.assertEqual(len(p["subwaves"]), 5)
                self.assertEqual([x["label"] for x in p["points"]], list("012345"))
                kinds = {x["kind"] for x in result["levels"] if x["pattern_id"] == p["id"]}
                self.assertEqual(kinds, {"invalidation", "equality", "projection", "retracement"})
                self.assertTrue(all(x["confirmed_at"] <= p["confirmed_at"]
                                    for leg in p["subwaves"] for x in leg["points"]))

    def test_external_correction_classification_both_directions(self):
        fixtures = {"zigzag": [100, 120, 110, 130],
                    "flat": [100, 120, 101, 122],
                    "expanded_flat": [100, 120, 96, 125],
                    "running_flat": [100, 120, 96, 115],
                    "triangle": [100, 140, 110, 132, 118, 126],
                    "diagonal": [100, 120, 110, 128, 118, 134],
                    "flag": [100, 150, 135, 145, 130, 140]}
        for kind, values in fixtures.items():
            for sign in (1, -1):
                with self.subTest(kind=kind, sign=sign):
                    shaped = _shapes(points([sign*x for x in values]))
                    self.assertIn(kind, [s[0] for s in shaped])
                    # Also exercise real confirmed pivots, not just the classifier.
                    v = [values[0]+10]+values+[values[-1]-5]
                    data = path(v, spacing=5)
                    if sign < 0:
                        data = mirror(data)
                    found = [p for p in analyze(data, STEP)["patterns"] if p["type"] == kind]
                    self.assertTrue(found)
                    self.assertTrue(all(not p["evidence"]["count_verified"] for p in found))
                    if kind in ("diagonal", "flag"):
                        self.assertTrue(all(p["evidence"]["geometry_only"] for p in found))
                        self.assertTrue(all("geometry only" in p["label"].lower() for p in found))

    def test_impulse_rules_and_unlimited_fifth(self):
        cases = [([100, 120, 110, 145, 125, 220], True),  # extended fifth permitted
                 ([100, 120, 110, 125, 122, 150], False),  # third strictly shortest
                 ([100, 120, 110, 145, 119, 160], False),  # 4 overlaps 1
                 ([100, 120, 99, 145, 125, 165], False),   # 2 breaches origin
                 ([100, 120, 110, 130, 125, 145], True)]   # equality of motive lengths
        for values, expected in cases:
            for sign in (1, -1):
                kinds = [s[0] for s in _shapes(points([sign*x for x in values]))]
                self.assertEqual("impulse" in kinds, expected, (values, sign))

    def test_exact_close_timing_and_no_future_leak(self):
        data = self.impulse()
        final = analyze(data, STEP)
        target = next(p for p in final["patterns"]
                      if p["type"] == "impulse" and p["degree"] == "wing_2")
        endpoint = target["points"][-1]["t"]
        self.assertEqual(target["confirmed_at"], endpoint+3*STEP)
        known_count = target["confirmed_at"]//STEP
        self.assertNotIn(target["id"], {p["id"] for p in analyze(data[:known_count-1], STEP)["patterns"]})
        first = next(p for p in analyze(data[:known_count], STEP)["patterns"] if p["id"] == target["id"])
        for key in ("id", "points", "confirmed_at", "subwaves", "evidence", "model_tree"):
            self.assertEqual(first[key], target[key])
        # Every publication must exist at its stated close, never just later.
        for p in final["patterns"]:
            n = p["confirmed_at"]//STEP
            known = analyze(data[:n], STEP)
            self.assertIn(p["id"], {x["id"] for x in known["patterns"]})
            self.assertLessEqual(p["confirmed_at"], final["summary"]["as_of"])

    def test_internal_counts_are_measured_not_assumed(self):
        parent = points([100, 120, 110, 130])
        # No smaller pivots: external ABC alone cannot verify 5-3-5.
        legs = _subwaves(parent, [], (5, 3, 5), 10**9)
        self.assertTrue(all(x["observed_count"] is None and not x["count_verified"] for x in legs))
        lower = []
        # Explicit alternating sublegs with matching endpoints; delayed confirmations excluded.
        for j, (a, b) in enumerate(zip(parent, parent[1:])):
            count = (5, 3, 5)[j]
            for k in range(count+1):
                if lower and k == 0:
                    continue
                low_first = a["kind"] == "L"
                kind = ("L" if low_first else "H") if k % 2 == 0 else ("H" if low_first else "L")
                lower.append({"i": a["i"]+(b["i"]-a["i"])*k/count,
                              "t": a["t"]+(b["t"]-a["t"])*k/count,
                              "p": a["p"] if k == 0 else b["p"] if k == count else
                              a["p"]+(b["p"]-a["p"])*k/count,
                              "kind": kind, "confirmed_at": 100})
        legs = _subwaves(parent, lower, (5, 3, 5), 100)
        self.assertEqual([x["observed_count"] for x in legs], [5, 3, 5])
        self.assertTrue(all(x["count_verified"] for x in legs))
        self.assertFalse(any(x["count_verified"] for x in _subwaves(parent, lower, (5, 3, 5), 99)))

    def test_historical_pivot_replacements_do_not_erase_publications(self):
        data = self.impulse()
        early = analyze(data, STEP)
        ids = {p["id"] for p in early["patterns"] if p["type"] == "impulse"}
        extension = bars([155, 170, 180, 175, 170], start=data[-1].t+STEP)
        later = analyze(data+extension, STEP)
        retained = {p["id"]: p for p in later["patterns"]}
        self.assertTrue(ids <= retained.keys())
        for p in early["patterns"]:
            if p["id"] in ids:
                self.assertEqual(retained[p["id"]]["points"], p["points"])
                self.assertEqual(retained[p["id"]]["confirmed_at"], p["confirmed_at"])

    def test_invalidation_irreversible_and_main_eligible(self):
        data = self.impulse()
        first = analyze(data, STEP)
        p = next(p for p in first["patterns"] if p["type"] == "impulse")
        broke = bars([90], start=data[-1].t+STEP)
        recovered = bars([160, 162, 161], start=broke[-1].t+STEP)
        for future in (broke, broke+recovered):
            result = analyze(data+future, STEP)
            old = next(x for x in result["patterns"] if x["id"] == p["id"])
            self.assertEqual(old["status"], "invalidated")
            self.assertEqual(old["invalidated_at"], broke[0].t+STEP)
            self.assertNotEqual(result["summary"]["main_candidate_id"], old["id"])
        # A later time gap cannot convert an irreversible invalidation into disconnected.
        disconnected = bars([160], start=recovered[-1].t+3*STEP)
        result = analyze(data+broke+recovered+disconnected, STEP)
        old = next(x for x in result["patterns"] if x["id"] == p["id"])
        self.assertEqual(old["status"], "invalidated")

    def test_real_gaps_disconnect_without_cross_segment_models(self):
        data = self.impulse()
        prior = analyze(data, STEP)
        old_id = next(p["id"] for p in prior["patterns"] if p["type"] == "impulse")
        offset = data[-1].t+4*STEP
        after = [replace(c, t=c.t+offset) for c in self.impulse()]
        result = analyze(data+after, STEP)
        old = next(p for p in result["patterns"] if p["id"] == old_id)
        self.assertEqual(old["status"], "disconnected")
        self.assertEqual(result["summary"]["segments"], 2)
        for p in result["patterns"]:
            times = [x["t"] for x in p["points"]]
            self.assertTrue(max(times) < offset or min(times) >= offset)

    def test_utc_seven_minute_short_tail_only(self):
        # Last full bucket opens 23:48; midnight is its legitimate neighbor.
        day = 86_400_000
        data = [Candle(day-720_000, 100, 101, 99, 100),
                Candle(day, 100, 101, 99, 100)]
        self.assertEqual(analyze(data, 420_000, "utc_day")["summary"]["segments"], 1)
        self.assertEqual(analyze(data, 420_000, "epoch")["summary"]["segments"], 2)
        wrong = [replace(data[0], t=data[0].t-420_000), data[1]]
        self.assertEqual(analyze(wrong, 420_000, "utc_day")["summary"]["segments"], 2)

    def test_fvg_and_true_gap_separate_and_fill_irreversible(self):
        data = [Candle(0, 10, 11, 9, 10), Candle(STEP, 12, 13, 12, 12.5),
                Candle(2*STEP, 14, 15, 14, 14.5)]
        initial = analyze(data, STEP)
        self.assertEqual({z["type"] for z in initial["zones"]}, {"fvg", "price_gap"})
        fvg = next(z for z in initial["zones"] if z["type"] == "fvg")
        self.assertEqual((fvg["low"], fvg["high"]), (11, 14))
        self.assertEqual(fvg["status"], "open")
        self.assertEqual(fvg["t"], 2*STEP)
        partial = Candle(3*STEP, 14, 14.5, 12.5, 14)
        mid = next(z for z in analyze(data+[partial], STEP)["zones"] if z["id"] == fvg["id"])
        self.assertEqual(mid["status"], "partial")
        self.assertEqual(mid["filled_fraction"], .5)
        self.assertEqual((mid["remaining_low"], mid["remaining_high"]), (11, 12.5))
        full = Candle(4*STEP, 13, 14, 10, 13)
        recovery = Candle(5*STEP, 16, 17, 15, 16)
        end = next(z for z in analyze(data+[partial, full, recovery], STEP)["zones"] if z["id"] == fvg["id"])
        self.assertEqual(end["status"], "filled")
        self.assertEqual(end["filled_at"], 5*STEP)
        self.assertEqual(end["filled_fraction"], 1)
        self.assertEqual(end["remaining_low"], end["remaining_high"])
        # Symmetric bearish fill.
        bear = analyze(mirror(data+[partial, full]), STEP)
        z = next(z for z in bear["zones"] if z["type"] == "fvg" and z["bar_time"] == 2*STEP)
        self.assertEqual(z["direction"], "down")
        self.assertEqual(z["status"], "filled")
        self.assertEqual(z["remaining_low"], z["remaining_high"])

    def test_zone_not_filled_across_time_gap(self):
        data = bars([10, 12, 15], radius=.2)
        before = analyze(data, STEP)
        old = next(z for z in before["zones"] if z["type"] == "fvg")
        result = analyze(data+bars([5], start=6*STEP), STEP)
        z = next(z for z in result["zones"] if z["id"] == old["id"])
        self.assertEqual(z["status"], "disconnected")
        self.assertIsNone(z["filled_at"])
        self.assertEqual(z["disconnected_at"], 7*STEP)
        self.assertFalse(any(z["bar_time"] == 6*STEP for z in result["zones"]))

    def test_sweep_requires_prior_confirmation_and_close_back(self):
        # High 12 is confirmed at close of bar 3, swept on bar 4.
        base = bars([10, 12, 11, 10], radius=.1)
        swept = Candle(4*STEP, 11, 13, 10.5, 11)
        result = analyze(base+[swept], STEP)
        sweep = next(p for p in result["patterns"] if p["type"] == "sweep"
                     and p["points"][0]["t"] == STEP)
        self.assertEqual(sweep["direction"], "down")
        self.assertEqual(sweep["status"], "observed")
        self.assertLess(sweep["evidence"]["extreme_confirmed_at"], sweep["confirmed_at"])
        self.assertEqual(sweep["confirmed_at"], 5*STEP)
        # Breakout first: a subsequent reclaim is NOT a first-touch sweep.
        breakout = replace(swept, c=12.5)
        reclaim = Candle(5*STEP, 12, 13.2, 10.5, 11)
        result = analyze(base+[breakout, reclaim], STEP)
        self.assertFalse(any(p["type"] == "sweep" and p["points"][0]["t"] == STEP
                             for p in result["patterns"]))
        # Unconfirmed previous-bar high cannot become an earlier sweep reference.
        result = analyze(bars([10, 12])+[Candle(2*STEP, 11, 13, 10, 11)], STEP)
        self.assertFalse(any(p["type"] == "sweep" for p in result["patterns"]))
        result = analyze(mirror(base+[swept]), STEP)
        self.assertTrue(any(p["type"] == "sweep" and p["direction"] == "up" for p in result["patterns"]))

    def test_input_unchanged_deterministic_finite_and_caps(self):
        rng = random.Random(42)
        values = [100.0]
        for _ in range(699):
            values.append(values[-1]+rng.uniform(-4, 4))
        data = bars(values)
        saved = copy.deepcopy(data)
        a, b = analyze(data, STEP), analyze(data, STEP)
        self.assertEqual(data, saved)
        self.assertEqual(a, b)
        self.assertEqual(a["summary"]["bars_analyzed"], 500)
        self.assertEqual(a["summary"]["as_of"], data[-1].t+STEP)
        self.assertLessEqual(len(a["patterns"]), 60)
        self.assertLessEqual(len(a["levels"]), 180)
        self.assertLessEqual(len(a["zones"]), 50)
        self.assertEqual(len({p["id"] for p in a["patterns"]}), len(a["patterns"]))
        ids = {p["id"] for p in a["patterns"]}
        self.assertTrue(all(level["pattern_id"] in ids for level in a["levels"]))
        json.dumps(a, allow_nan=False)
        main = a["summary"]["main_candidate_id"]
        eligible = [p for p in a["patterns"] if p["status"] in ("candidate", "structural_only")]
        if eligible:
            selected = next(p for p in eligible if p["id"] == main)
            self.assertEqual(main, a['ranking']['ordered_ids'][0])
            self.assertEqual(selected['context_policy']['rank'], 1)
        else:
            self.assertIsNone(main)

    def test_invalid_inputs(self):
        for step in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                analyze([], step)
        for bad in (math.nan, math.inf, -math.inf, 1e200):
            with self.assertRaises(ValueError):
                analyze([Candle(0, 1, bad, 0, 1)], STEP)
        for data in ([Candle(0, 1, .5, 0, 1)], bars([1, 2])[::-1],
                     [bars([1])[0]]*2, [Candle(.5, 1, 2, 0, 1)]):
            with self.assertRaises(ValueError):
                analyze(data, STEP)
        with self.assertRaises(ValueError):
            analyze([], STEP, "local_day")
        class Live:
            t, o, h, l, c, closed = 0, 1, 2, 0, 1, False
        with self.assertRaises(ValueError):
            analyze([Live()], STEP)

    def test_extreme_supported_prices_are_json_finite(self):
        data = bars([1e99, 2e99, 1.5e99, 3e99, 2e99, 4e99, 3e99], radius=1e95)
        json.dumps(analyze(data, STEP), allow_nan=False)


if __name__ == "__main__":
    unittest.main()
