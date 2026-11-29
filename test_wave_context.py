import copy
import json
import unittest

from wave_context import enrich_analysis, enrich_timeframes


def pattern(pid="a", times=(10, 20, 30), prices=(2, 8, 4), pub=40, **kw):
    p = {"id": pid, "type": "impulse", "status": "candidate", "direction": "up",
         "points": [{"t": t, "p": v, "label": str(i)} for i, (t, v) in enumerate(zip(times, prices))],
         "confirmed_at": pub, "invalidated_at": None, "disconnected_at": None,
         "degree": "wing_1", "evidence": {"segment_id": 0, "pivot_wing": 1,
         "internal_models_supported": True, "parent_context_verified": False}}
    p.update(kw)
    return p


def analysis(*pats, at=100):
    return {"patterns": list(pats), "summary": {"as_of": at}, "levels": [], "zones": []}


def context(low=None, high=None, at=100, steps=None):
    result = enrich_timeframes({"L": analysis(low or pattern(), at=at),
                               "H": analysis(high or pattern("h", (0, 25, 50), (0, 10, 1), 60), at=200)},
                              steps or {"L": 1, "H": 10})
    return result["L"]["patterns"][0]["higher_context"]


class ContextTests(unittest.TestCase):
    def test_deep_copy_no_status_promotion(self):
        raw = analysis(pattern(status="structural_only"))
        before = copy.deepcopy(raw)
        out = enrich_analysis(raw)
        self.assertEqual(raw, before)
        self.assertEqual(out["patterns"][0]["status"], "structural_only")
        out["patterns"][0]["context_policy"]["publication"]["points"][0]["p"] = 999
        self.assertEqual(out["patterns"][0]["points"][0]["p"], 2)

    def test_lexicographic_support_before_recency(self):
        old, new = pattern("old"), pattern("new", pub=90)
        new["evidence"]["internal_models_supported"] = False
        out = enrich_analysis(analysis(new, old))
        self.assertEqual(out["ranking"]["ordered_ids"], ["old", "new"])
        self.assertEqual(out["summary"]["main_candidate_id"], "old")

    def test_tie_determinism(self):
        a, b = pattern("a"), pattern("b")
        self.assertEqual(enrich_analysis(analysis(b, a)), enrich_analysis(analysis(a, b)))

    def test_alternative_family_is_explicit(self):
        a, b = pattern(), pattern("b", type="zigzag")
        out = enrich_analysis(analysis(a, b))
        self.assertEqual(out["patterns"][0]["context_policy"]["alternative_ids"], ["b"])
        self.assertEqual(out["evolution"]["links"], [])

    def test_replacement_does_not_cancel(self):
        old = pattern()
        new = pattern("b", (10, 20, 35), (2, 8, 5), 50)
        out = enrich_analysis(analysis(old, new))
        link = out["evolution"]["links"][0]
        self.assertEqual((link["from"], link["to"], link["cancels_old"]), ("a", "b", False))
        self.assertEqual(out["patterns"][0]["status"], "candidate")

    def test_invalidation_is_not_replacement(self):
        old = pattern(status="invalidated", invalidated_at=45)
        new = pattern("b", (10, 20, 35), (2, 8, 5), 50)
        out = enrich_analysis(analysis(old, new))
        self.assertEqual(out["evolution"]["links"], [])
        self.assertEqual(out["patterns"][0]["context_policy"]["lifecycle"], "cancelled_by_invalidation")
        self.assertIn("invalidation", [e["kind"] for e in out["evolution"]["events"]])

    def test_gap_is_not_cancellation_and_segments_separate(self):
        old = pattern(status="disconnected", disconnected_at=45)
        new = pattern("b", (10, 20, 35), (2, 8, 5), 50)
        new["evidence"]["segment_id"] = 1
        out = enrich_analysis(analysis(old, new))
        self.assertEqual(out["evolution"]["links"], [])
        self.assertEqual(out["patterns"][0]["context_policy"]["alternative_ids"], [])
        self.assertEqual(out["patterns"][0]["context_policy"]["lifecycle"], "gap_disconnected")

    def test_missing_detail_never_promoted(self):
        p = pattern(points=[])
        out = enrich_analysis(analysis(p))
        self.assertIsNone(out["summary"]["main_candidate_id"])
        self.assertFalse(out["patterns"][0]["context_policy"]["publication_known"])
        self.assertEqual(context(low=p)["state"], "unresolved")

    def test_future_publication_and_future_anchors(self):
        self.assertEqual(context(high=pattern("h", pub=101))["comparisons"], [])
        self.assertEqual(context(high=pattern("h", (0, 25, 110), pub=60))["comparisons"], [])
        out = enrich_analysis(analysis(pattern(pub=101)))
        self.assertEqual(out["evolution"]["events"], [])

    def test_positive_context_is_never_parent_proof(self):
        c = context()
        self.assertEqual(c["state"], "compatible")
        self.assertFalse(c["parent_proof"])
        item = c["comparisons"][0]
        self.assertEqual(item["published_at"], 60)
        self.assertEqual(len(item["anchors"]), 3)
        self.assertFalse(item["parent_proof"])

    def test_direction_conflict_is_not_elliott_validation(self):
        c = context(high=pattern("h", (0, 25, 50), (0, 10, 1), 60, direction="down"))
        self.assertEqual(c["state"], "conflict")
        self.assertIn("direction_differs_not_elliott_contradiction", c["comparisons"][0]["reasons"])

    def test_noncontainment_and_missing_direction_unresolved(self):
        self.assertEqual(context(high=pattern("h", (15, 25, 50), (0, 10, 1), 60))["state"], "unresolved")
        self.assertEqual(context(high=pattern("h", (0, 25, 50), (3, 7, 4), 60))["state"], "unresolved")
        self.assertEqual(context(low=pattern(direction=None))["state"], "unresolved")

    def test_sampled_degree_conflict_and_missing_wing(self):
        low = pattern()
        low["evidence"]["pivot_wing"] = 20
        c = context(low=low)
        self.assertEqual(c["state"], "unresolved")
        self.assertEqual(c["comparisons"][0]["sampled_degree_state"], "conflict")
        low["evidence"].pop("pivot_wing")
        self.assertEqual(context(low=low)["state"], "unresolved")

    def test_invalidated_and_disconnected_higher_excluded(self):
        for status, field in (("invalidated", "invalidated_at"), ("disconnected", "disconnected_at")):
            high = pattern("h", (0, 25, 50), (0, 10, 1), 60, status=status, **{field: 100})
            self.assertEqual(context(high=high)["comparisons"], [])
            high[field] = None
            self.assertEqual(context(high=high)["comparisons"], [])

    def test_historical_higher_lifecycle_no_future_leak(self):
        for status, field in (("invalidated", "invalidated_at"), ("disconnected", "disconnected_at")):
            high = pattern("h", (0, 25, 50), (0, 10, 1), 60, status=status, **{field: 150})
            c = context(high=high)
            self.assertEqual(c["state"], "compatible")
            self.assertNotIn(field, json.dumps(c))
            self.assertNotIn("150", json.dumps(c))

    def test_retention_and_missing_history_not_cancellation(self):
        pats = [pattern(str(i), pub=40+i) for i in range(75)]
        out = enrich_analysis(analysis(*pats, at=200))
        self.assertEqual(len(out["patterns"]), 60)
        self.assertEqual(out["evolution"]["dropped_by_enrichment"], 15)
        self.assertTrue(out["evolution"]["absence_is_not_cancellation"])
        self.assertEqual(len(out["evolution"]["events"]), 60)

    def test_finite_json_and_empty_missing_asof(self):
        out = enrich_analysis(analysis(pattern(points=[{"t": 1, "p": float("nan")}, {"t": 2, "p": 2}])))
        json.dumps(out, allow_nan=False)
        self.assertIsNone(out["summary"]["main_candidate_id"])
        self.assertEqual(enrich_analysis({})["ranking"]["ordered_ids"], [])
        self.assertEqual(enrich_timeframes({}, {}), {})

    def test_timeframe_steps_strict_and_bounded(self):
        self.assertEqual(context(steps={"L": 10, "H": 10})["comparisons"], [])
        self.assertEqual(context(steps={"L": 1})["comparisons"], [])
        high = [pattern(str(i), (0, 25, 50), (0, 10, 1), 60+i) for i in range(20)]
        data = {"L": analysis(pattern())}
        steps = {"L": 1}
        for i in range(10):
            data[str(i)] = analysis(*high)
            steps[str(i)] = i+2
        out = enrich_timeframes(data, steps)
        self.assertEqual(len(out["L"]["patterns"][0]["higher_context"]["comparisons"]), 48)

    def test_timeframes_no_mutation_and_determinism(self):
        raw = {"L": analysis(pattern()), "H": analysis(pattern("h"))}
        before = copy.deepcopy(raw)
        a = enrich_timeframes(raw, {"L": 1, "H": 2})
        b = enrich_timeframes(dict(reversed(list(raw.items()))), {"H": 2, "L": 1})
        self.assertEqual(a, b)
        self.assertEqual(raw, before)

    def test_observed_and_unknown_terminal_excluded(self):
        for status in ("observed", "unknown", "invalidated", "disconnected"):
            out = enrich_analysis(analysis(pattern(status=status)))
            self.assertEqual(out["ranking"]["ordered_ids"], [])
            self.assertEqual(out["patterns"][0]["status"], status)


if __name__ == "__main__":
    unittest.main()
