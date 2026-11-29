"""P2 production boundaries: analyzer -> snapshot -> context, all offline."""
import copy
import json
import unittest
from unittest.mock import patch

from server import analyze_chart_snapshot
from wave_analysis import analyze
from wave_context import enrich_analysis, enrich_timeframes
from test_wave_context import analysis, pattern
from test_wave_complex import candle_fixture, STEP


class P2IntegrationTests(unittest.TestCase):
    def test_real_analyzer_exposes_ranking_and_frozen_publications(self):
        result = analyze(candle_fixture(False), STEP)
        self.assertIn("ranking", result)
        self.assertTrue(result["ranking"]["ordered_ids"])
        self.assertEqual(result["summary"]["main_candidate_id"], result["ranking"]["ordered_ids"][0])
        by_id = {p["id"]: p for p in result["patterns"]}
        for pid in result["ranking"]["ordered_ids"]:
            p = by_id[pid]
            self.assertFalse(p["evidence"]["elliott_fully_validated"])
            self.assertEqual(p["points"], p["context_policy"]["publication"]["points"])
        self.assertTrue(any(l["pattern_id"] == result["summary"]["main_candidate_id"] for l in result["levels"]))

    def test_real_snapshot_all_five_timeframes_and_no_input_mutation(self):
        bars = candle_fixture(False)
        series = {tf: bars for tf in ("120", "7", "1", "15s", "30s")}
        before = copy.deepcopy(series)
        result = analyze_chart_snapshot(series, "epoch")
        self.assertEqual(set(result), set(series))
        self.assertEqual(series, before)
        json.dumps(result, allow_nan=False)
        for tf, row in result.items():
            self.assertIn("analogs", row)
            self.assertIn("ranking", row)
            for p in row["patterns"]:
                self.assertIn("higher_context", p)
                self.assertFalse(p["higher_context"]["parent_proof"])
                if tf == "120":
                    self.assertEqual(p["higher_context"]["comparisons"], [])

    def test_server_calls_context_with_actual_millisecond_steps(self):
        low = analysis(pattern("low"))
        high = analysis(pattern("high", (0, 25, 50), (0, 10, 1), 60))
        with patch("server.analyze_waves", side_effect=[low, high]), patch("server.analogs", return_value=[]):
            result = analyze_chart_snapshot({"15s": [], "30s": []}, "utc_day")
        c = result["15s"]["patterns"][0]["higher_context"]
        self.assertEqual(c["state"], "compatible")
        self.assertEqual(c["comparisons"][0]["higher_timeframe"], "30s")
        self.assertEqual(result["30s"]["patterns"][0]["higher_context"]["state"], "unresolved")
        self.assertNotIn("higher_context", low["patterns"][0])

    def test_server_future_higher_publication_never_becomes_context(self):
        with patch("server.analyze_waves", side_effect=[analysis(pattern(), at=100),
                   analysis(pattern("future", pub=101), at=200)]), patch("server.analogs", return_value=[]):
            result = analyze_chart_snapshot({"1": [], "7": []}, "epoch")
        self.assertEqual(result["1"]["patterns"][0]["higher_context"]["comparisons"], [])

    def test_context_enrichment_is_repeatable_for_bounded_publications(self):
        raw = analysis(pattern("old"), pattern("new", (10, 20, 35), (2, 8, 5), 50))
        once = enrich_analysis(raw)
        self.assertEqual(enrich_analysis(once), once)
        results = {"1": once, "7": enrich_analysis(analysis(pattern("high")))}
        one = enrich_timeframes(results, {"1": 60000, "7": 420000})
        self.assertEqual(one, enrich_timeframes(one, {"1": 60000, "7": 420000}))

    def test_cross_timeframe_annotations_do_not_rewrite_levels_or_rank(self):
        row = analyze(candle_fixture(True), STEP)
        result = enrich_timeframes({"1": row, "7": row}, {"1": 60000, "7": 420000})
        for tf in result:
            self.assertEqual(row["levels"], result[tf]["levels"])
            self.assertEqual(row["ranking"], result[tf]["ranking"])
            self.assertEqual([p["status"] for p in row["patterns"]],
                             [p["status"] for p in result[tf]["patterns"]])

    def test_empty_snapshot_remains_honestly_unresolved(self):
        result = analyze_chart_snapshot({"1": [], "7": []}, "epoch")
        for row in result.values():
            self.assertIsNone(row["summary"]["main_candidate_id"])
            self.assertEqual(row["patterns"], [])
            self.assertEqual(row["ranking"]["ordered_ids"], [])


if __name__ == "__main__":
    unittest.main()
