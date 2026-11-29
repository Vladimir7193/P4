"""Whole-scheme 53535 alternatives: not per-leg permissive unions."""
import copy
import json
import unittest

from engine import Candle
from wave_analysis import (_internal_types, _model_tree, _pattern, analyze, MAX_TREE_NODES)
from test_wave_analysis import points, STEP
from test_wave_tree import between
from test_wave_ending import fixture as contracting_fixture
from test_wave_expanding_leading import fixture as expanding_fixture


def fixture(sign=1, expanding=False, scheme=(5, 3, 5, 3, 5)):
    parent, _ = (expanding_fixture if expanding else contracting_fixture)(sign)
    lower = []
    for count, (a, b) in zip(scheme, zip(parent, parent[1:])):
        profile = [0, .3, .15, .65, .4, 1] if count == 5 else [0, .6, .3, 1]
        seq = between(a, b, [a['p']+(b['p']-a['p'])*r for r in profile])
        lower += seq if not lower else seq[1:]
    return parent, lower


def candle_fixture(sign=1, expanding=False):
    _, lower = fixture(expanding=expanding)
    vertices = [p['p'] for p in lower]
    values = [110-10*i/6 for i in range(6)]
    for a, b in zip(vertices, vertices[1:]):
        values += [a, (a+b)/2]
    values += [vertices[-1]] + [vertices[-1]-i for i in range(1, 9)]
    return [Candle(i*STEP, sign*p, sign*p+.01, sign*p-.01, sign*p)
            for i, p in enumerate(values)]


class Leading53535Tests(unittest.TestCase):
    def test_both_forms_and_both_directions_resolve_whole_53535_scheme(self):
        for expanding in (False, True):
            for sign in (1, -1):
                parent, lower = fixture(sign, expanding)
                tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0,
                                   parent_type='zigzag', parent_leg_index=0)
                self.assertTrue(tree['direct_legs_supported'])
                self.assertEqual(tree['diagonal_subdivision'], '5-3-5-3-5')
                self.assertEqual(tree['diagonal_form'], 'expanding' if expanding else 'contracting')
                self.assertEqual([l['models'][0]['type'] for l in tree['legs']],
                                 ['impulse', 'zigzag', 'impulse', 'zigzag', 'impulse'])
                self.assertIn('unsettled', tree['subdivision_basis'])
                self.assertFalse(tree['fully_validated'])

    def test_whole_33333_scheme_preserved(self):
        parent, lower = contracting_fixture()
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0)
        self.assertTrue(tree['direct_legs_supported'])
        self.assertEqual(tree['diagonal_subdivision'], '3-3-3-3-3')
        self.assertEqual(len(tree['subdivision_trials']), 1)

    def test_mixed_motive_subdivisions_not_silently_accepted(self):
        for scheme in ((5, 3, 3, 3, 3), (3, 3, 5, 3, 3), (3, 3, 3, 3, 5),
                       (5, 3, 5, 3, 3), (3, 3, 5, 3, 5), (5, 3, 3, 3, 5)):
            for expanding in (False, True):
                parent, lower = fixture(expanding=expanding, scheme=scheme)
                tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0)
                self.assertFalse(tree['direct_legs_supported'])
                self.assertEqual(tree['status'], 'not_supported')
                self.assertEqual(len(tree['subdivision_trials']), 2)

    def test_allowed_internal_types_depend_on_whole_scheme(self):
        for j in range(5):
            self.assertEqual(_internal_types('leading_diagonal', j, '3-3-3-3-3'), ('zigzag',))
            self.assertEqual(_internal_types('leading_diagonal', j, '5-3-5-3-5'),
                             ('impulse',) if j % 2 == 0 else ('zigzag',))
            self.assertEqual(_internal_types('ending_diagonal', j, '5-3-5-3-5'), ('zigzag',))

    def test_five_swings_are_not_an_impulse_if_wave_four_overlaps_one(self):
        parent, lower = fixture()
        a, b = parent[:2]
        bad = between(a, b, [a['p']+(b['p']-a['p'])*r
                             for r in [0, .3, .15, .65, .2, 1]])
        tree = _model_tree('leading_diagonal', parent, 4, {2: bad+lower[6:]}, 100, 0)
        self.assertFalse(tree['direct_legs_supported'])
        # This overlapping five can be a geometric diagonal whose internals
        # are not resolved here. Do not turn that uncertainty into a violation.
        self.assertEqual(tree['status'], 'partial')
        self.assertEqual(tree['legs'][0]['status'], 'unresolved')

    def test_reactionary_flat_not_accepted_as_zigzag_in_53535(self):
        parent, lower = fixture()
        a, b = parent[1:3]
        bad = between(a, b, [a['p']+(b['p']-a['p'])*r
                             for r in [0, 1/1.1, .05/1.1, 1]])
        # First impulse uses indices 0..5; the first zigzag uses 5..8.
        events = lower[:5] + bad + lower[9:]
        tree = _model_tree('leading_diagonal', parent, 4, {2: events}, 100, 0)
        self.assertFalse(tree['direct_legs_supported'])
        self.assertEqual(tree['status'], 'not_supported')

    def test_known_deeper_failure_is_not_hidden_by_alternative_selection(self):
        parent, lower = fixture()
        a, b = lower[:2]
        bad = between(a, b, [a['p']+(b['p']-a['p'])*r for r in [0, .5, .25, .6, .55, 1]])
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower, 1: bad}, 100, 0)
        self.assertFalse(tree['direct_legs_supported'])
        self.assertEqual(tree['status'], 'not_supported')

    def test_insufficient_resolution_and_future_stay_unresolved(self):
        parent, lower = fixture()
        for data, cutoff in (([], 100), (parent, 100), (lower, 99),
                             ([dict(p, segment=1) for p in lower], 100)):
            tree = _model_tree('leading_diagonal', parent, 4, {2: data}, cutoff, 0)
            self.assertFalse(tree['direct_legs_supported'])
            self.assertEqual(tree['status'], 'partial')
            self.assertTrue(all(l['status'] == 'unresolved' for l in tree['legs']))

    def test_explicit_trial_with_missing_detail_is_not_a_full_validation(self):
        parent, lower = fixture()
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower[:9]}, 100, 0)
        self.assertEqual(tree['diagonal_subdivision'], '5-3-5-3-5')
        self.assertEqual(tree['status'], 'partial')
        self.assertFalse(tree['direct_legs_supported'])
        self.assertFalse(tree['fully_validated'])

    def test_budget_is_shared_between_trials_and_does_not_reset(self):
        parent, lower = fixture()
        for limit in (1, 2, 5, 10, 20, MAX_TREE_NODES):
            budget = [limit]
            tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0, budget)
            self.assertGreaterEqual(budget[0], 0)
            self.assertLess(budget[0], limit)
            self.assertFalse(tree['fully_validated'])
            if limit <= 5:
                self.assertFalse(tree.get('direct_legs_supported', False))

    def test_invalid_subdivision_is_not_a_permissive_fallback(self):
        parent, lower = fixture()
        with self.assertRaises(ValueError):
            _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0,
                        leading_subdivision='3-3-5-3-3')

    def test_parent_positions_unchanged_for_53535(self):
        parent, lower = fixture()
        for kind, j, allowed in (('impulse', 0, True), ('zigzag', 0, True),
                                  ('impulse', 4, False), ('zigzag', 2, False),
                                  ('flat', 0, False), ('triangle', 0, False)):
            tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0,
                               parent_type=kind, parent_leg_index=j)
            self.assertEqual(tree['parent_context']['position_supported'], allowed)

    def test_ending_diagonal_does_not_gain_53535_internals(self):
        parent, lower = fixture()
        tree = _model_tree('ending_diagonal', parent, 4, {2: lower}, 100, 0,
                           parent_type='impulse', parent_leg_index=4)
        self.assertFalse(tree['direct_legs_supported'])

    def test_nested_leading_53535_in_actual_parent_tree(self):
        for expanding in (False, True):
            diag, _ = fixture(expanding=expanding)
            parent = points([100, diag[-1]['p'], 120, 190], spacing=300)
            child = between(parent[0], parent[1], [p['p'] for p in diag])
            lower = []
            for j, (a, b) in enumerate(zip(child, child[1:])):
                profile = [0, .3, .15, .65, .4, 1] if j % 2 == 0 else [0, .6, .3, 1]
                seq = between(a, b, [a['p']+(b['p']-a['p'])*r for r in profile])
                lower += seq if not lower else seq[1:]
            tree = _model_tree('zigzag', parent, 8, {4: child, 2: lower}, 100, 0)
            model = next(m for m in tree['legs'][0]['models'] if m['type'] == 'leading_diagonal')
            self.assertEqual(model['diagonal_subdivision'], '5-3-5-3-5')
            self.assertTrue(model['parent_context']['position_supported'])

    def test_pattern_diagnostic_counts_match_selected_scheme(self):
        for expanding in (False, True):
            parent, lower = fixture(expanding=expanding)
            p = _pattern('leading_diagonal', 'leading', (3,)*5, False,
                         parent, 4, lower, 100, 0, {2: lower})
            self.assertEqual(p['evidence']['expected_counts'], [5, 3, 5, 3, 5])
            self.assertEqual([l['expected_count'] for l in p['subwaves']], [5, 3, 5, 3, 5])
            self.assertTrue(p['evidence']['count_verified'])
            self.assertTrue(p['evidence']['internal_models_supported'])
            self.assertFalse(p['evidence']['alternative_53535_not_implemented'])
            self.assertEqual(p['status'], 'structural_only')
            self.assertFalse(p['evidence']['parent_context_verified'])
            self.assertFalse(p['evidence']['elliott_fully_validated'])

    def test_real_candles_publish_selected_53535_scheme(self):
        for expanding in (False, True):
            for sign in (1, -1):
                result = analyze(candle_fixture(sign, expanding), STEP)
                found = [p for p in result['patterns'] if p['type'] == 'leading_diagonal'
                         and p['evidence']['diagonal_subdivision'] == '5-3-5-3-5']
                self.assertTrue(found, (expanding, sign))
                for p in found:
                    self.assertEqual(p['status'], 'structural_only')
                    self.assertTrue(p['evidence']['count_verified'])

    def test_no_future_backdating_or_rewriting_of_selected_scheme(self):
        for expanding in (False, True):
            data = candle_fixture(expanding=expanding)
            p = next(p for p in analyze(data, STEP)['patterns'] if p['type'] == 'leading_diagonal'
                     and p['evidence']['diagonal_subdivision'] == '5-3-5-3-5')
            n = p['confirmed_at']//STEP
            self.assertNotIn(p['id'], [x['id'] for x in analyze(data[:n-1], STEP)['patterns']])
            first = next(x for x in analyze(data[:n], STEP)['patterns'] if x['id'] == p['id'])
            for key in ('points', 'evidence', 'model_tree', 'subwaves', 'confirmed_at'):
                self.assertEqual(first[key], p[key])

    def test_determinism_no_mutation_and_json(self):
        parent, lower = fixture()
        before = copy.deepcopy((parent, lower))
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0)
        self.assertEqual(tree, _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0))
        self.assertEqual((parent, lower), before)
        json.dumps(tree, allow_nan=False)


if __name__ == '__main__':
    unittest.main()
