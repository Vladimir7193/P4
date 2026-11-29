"""Step 6: strict expanding leading 33333, not universal diagonal grammar."""
import copy
import json
import unittest

from engine import Candle
from wave_analysis import (_expanding_diagonal_outline, _leading_shapes,
                           _ending_shapes, _model_tree, _pattern, _levels,
                           _shapes, analyze)
from test_wave_analysis import points, STEP
from test_wave_tree import between
from test_wave_ending import fixture as contracting_fixture


def fixture(sign=1):
    parent = points([sign*x for x in [100, 120, 110, 140, 115, 155]], spacing=60)
    lower = []
    for a, b in zip(parent, parent[1:]):
        seq = between(a, b, [a['p']+(b['p']-a['p'])*r for r in [0, .6, .3, 1]])
        lower += seq if not lower else seq[1:]
    return parent, lower


def candle_fixture(sign=1):
    _, lower = fixture()
    values = [110-10*i/6 for i in range(6)]
    vertices = [p['p'] for p in lower]
    for a, b in zip(vertices, vertices[1:]):
        values += [a, (a+b)/2]
    values += [vertices[-1]] + [vertices[-1]-i for i in range(1, 9)]
    return [Candle(i*STEP, sign*p, sign*p+.01, sign*p-.01, sign*p)
            for i, p in enumerate(values)]


class ExpandingLeadingTests(unittest.TestCase):
    def test_outline_in_both_directions_with_existing_public_type(self):
        for sign in (1, -1):
            parent, _ = fixture(sign)
            self.assertTrue(_expanding_diagonal_outline(parent))
            shape, = _leading_shapes(parent)
            self.assertEqual(shape[0], 'leading_diagonal')
            self.assertIn('Expanding', shape[1])
            self.assertEqual(shape[2:], ((3,)*5, False))

    def test_equal_actionary_or_reactionary_boundaries_outside_subset(self):
        # 1=3; 3=5; 2=4. Strict inequalities are subset restrictions.
        for values in ([100, 120, 110, 130, 115, 150],
                       [100, 120, 110, 140, 115, 145],
                       [100, 120, 110, 140, 130, 170]):
            for sign in (1, -1):
                self.assertFalse(_expanding_diagonal_outline(points([sign*x for x in values])))

    def test_shortest_third_not_accepted_as_expanding(self):
        for sign in (1, -1):
            parent = points([sign*x for x in [100, 130, 120, 140, 125, 160]])
            self.assertFalse(_expanding_diagonal_outline(parent))

    def test_no_overlap_full_retrace_or_truncation_not_accepted(self):
        for values in ([100, 120, 110, 140, 125, 170],
                       [100, 120, 100, 140, 110, 160],
                       [100, 120, 110, 140, 109, 160],
                       [100, 120, 110, 140, 115, 140],
                       [100, 120, 110, 140, 120, 160]):
            for sign in (1, -1):
                self.assertFalse(_expanding_diagonal_outline(points([sign*x for x in values])))

    def test_price_lengths_alone_not_enough_when_lines_converge(self):
        parent, _ = fixture()
        # Same valid lengths, but the 2-4 line is steeper than 1-3.
        for p, i in zip(parent, [0, 1, 100, 101, 102, 103]):
            p['i'] = i
        self.assertFalse(_expanding_diagonal_outline(parent))

    def test_ordered_times_and_exact_six_points_required(self):
        parent, _ = fixture()
        for size in (0, 4, 5):
            self.assertFalse(_expanding_diagonal_outline(parent[:size]))
        for bad_i in (parent[2]['i'], parent[2]['i']-1):
            bad = copy.deepcopy(parent)
            bad[3]['i'] = bad_i
            self.assertFalse(_expanding_diagonal_outline(bad))

    def test_five_supported_zigzags_required(self):
        for sign in (1, -1):
            parent, lower = fixture(sign)
            tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0,
                               parent_type='impulse', parent_leg_index=0)
            self.assertTrue(tree['direct_legs_supported'])
            self.assertEqual(tree['diagonal_form'], 'expanding')
            self.assertEqual(tree['diagonal_subdivision'], '3-3-3-3-3')
            self.assertEqual([leg['models'][0]['type'] for leg in tree['legs']], ['zigzag']*5)
            self.assertTrue(tree['parent_context']['position_supported'])
            self.assertFalse(tree['fully_validated'])

    def test_three_swings_that_form_flat_do_not_prove_zigzag(self):
        parent, lower = fixture()
        a, b = parent[:2]
        flat = between(a, b, [a['p']+(b['p']-a['p'])*r
                              for r in [0, 1/1.1, .05/1.1, 1]])
        tree = _model_tree('leading_diagonal', parent, 4, {2: flat+lower[4:]}, 100, 0)
        self.assertEqual(tree['legs'][0]['observed_count'], 3)
        self.assertEqual(tree['legs'][0]['status'], 'not_supported')
        self.assertFalse(tree['direct_legs_supported'])

    def test_missing_finer_data_is_unresolved_not_rule_violation(self):
        parent, lower = fixture()
        for data, cutoff in (([], 100), (parent, 100), (lower, 99),
                             ([dict(p, segment=1) for p in lower], 100)):
            tree = _model_tree('leading_diagonal', parent, 4, {2: data}, cutoff, 0)
            self.assertEqual(tree['status'], 'partial')
            self.assertTrue(all(leg['status'] == 'unresolved' for leg in tree['legs']))
            self.assertFalse(tree['direct_legs_supported'])

    def test_unmeasured_endpoints_do_not_become_supported(self):
        parent, lower = fixture()
        lower = copy.deepcopy(lower)
        lower[0]['p'] += .001
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0)
        self.assertEqual(tree['legs'][0]['reason'], 'exact_endpoints_unavailable')
        self.assertFalse(tree['direct_legs_supported'])

    def test_only_initial_parent_positions_are_allowed(self):
        parent, lower = fixture()
        for kind, size in (('impulse', 5), ('zigzag', 3), ('flat', 3),
                           ('expanded_flat', 3), ('running_flat', 3),
                           ('triangle', 5), ('double_zigzag', 3),
                           ('triple_zigzag', 5), ('ending_diagonal', 5),
                           ('leading_diagonal', 5)):
            for j in range(size):
                tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0,
                                   parent_type=kind, parent_leg_index=j)
                expected = kind in ('impulse', 'zigzag') and j == 0
                self.assertEqual(tree['parent_context']['position_supported'], expected)
                if not expected:
                    self.assertEqual(tree['reason'], 'leading_position_not_allowed')

    def test_supported_nested_initial_model_not_just_outline(self):
        for sign in (1, -1):
            diag, _ = fixture(sign)
            for kind, values in (('impulse', [100, 155, 125, 200, 160, 220]),
                                 ('zigzag', [100, 155, 125, 190])):
                parent = points([sign*x for x in values], spacing=300)
                child = between(parent[0], parent[1], [p['p'] for p in diag])
                finer = []
                for a, b in zip(child, child[1:]):
                    seq = between(a, b, [a['p']+(b['p']-a['p'])*r for r in [0, .6, .3, 1]])
                    finer += seq if not finer else seq[1:]
                tree = _model_tree(kind, parent, 8, {4: child, 2: finer}, 100, 0)
                model = next(m for m in tree['legs'][0]['models'] if m['type'] == 'leading_diagonal')
                self.assertEqual(model['diagonal_form'], 'expanding')
                self.assertTrue(model['parent_context']['position_supported'])
                unresolved = _model_tree(kind, parent, 8, {4: child}, 100, 0)
                self.assertFalse(any(m['type'] == 'leading_diagonal'
                                     for m in unresolved['legs'][0]['models']))

    def test_expanding_ending_is_qualified_research_at_terminal_position(self):
        parent, lower = fixture()
        self.assertEqual(_ending_shapes(parent)[0][0], 'ending_diagonal')
        tree = _model_tree('ending_diagonal', parent, 4, {2: lower}, 100, 0,
                           parent_type='impulse', parent_leg_index=4)
        self.assertTrue(tree['direct_legs_supported'])
        self.assertEqual(tree['source_convention'], 'expanding_ending_disputed_research_only')
        self.assertTrue(tree['parent_context']['position_supported'])
        self.assertFalse(tree['fully_validated'])
        bad = _model_tree('ending_diagonal', parent, 4, {2: lower}, 100, 0,
                          parent_type='impulse', parent_leg_index=0)
        self.assertEqual(bad['reason'], 'ending_position_not_allowed')

    def test_root_evidence_names_form_without_inventing_parent(self):
        for make, form in ((fixture, 'expanding'), (contracting_fixture, 'contracting')):
            parent, lower = make()
            p = _pattern('leading_diagonal', 'leading', (3,)*5, False,
                         parent, 4, lower, 100, 0, {2: lower})
            self.assertEqual(p['evidence']['diagonal_form'], form)
            self.assertEqual(p['evidence']['leading_diagonal_subset'], form+'_overlapping_zigzags')
            self.assertEqual(p['status'], 'structural_only')
            self.assertTrue(p['evidence']['internal_models_supported'])
            self.assertFalse(p['evidence']['parent_context_verified'])
            self.assertFalse(p['evidence']['elliott_fully_validated'])
            self.assertFalse(p['model_tree']['parent_context']['position_supported'])

    def test_geometry_only_wedge_is_still_not_wave_proof(self):
        parent, lower = fixture()
        self.assertIn('diagonal', [s[0] for s in _shapes(parent)])
        tree = _model_tree('diagonal', parent, 4, {2: lower}, 100, 0)
        self.assertEqual(tree['reason'], 'geometry_only_model_not_implemented')
        self.assertFalse(tree['fully_validated'])

    def test_bounded_tree_and_finest_scale_stay_unresolved(self):
        parent, lower = fixture()
        for wing, budget, reason in ((1, [128], 'no_finer_pivot_scale'),
                                    (4, [1], 'tree_node_budget')):
            tree = _model_tree('leading_diagonal', parent, wing, {2: lower}, 100, 0, budget)
            self.assertEqual(tree['reason'], reason)
            self.assertFalse(tree['fully_validated'])

    def test_deeper_failure_not_hidden(self):
        parent, lower = fixture()
        a, b = lower[:2]
        bad = between(a, b, [a['p']+(b['p']-a['p'])*r for r in [0, .5, .25, .6, .55, 1]])
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower, 1: bad}, 100, 0)
        self.assertEqual(tree['status'], 'not_supported')
        self.assertFalse(tree['direct_legs_supported'])

    def test_53535_is_a_separate_supported_scheme(self):
        parent, _ = fixture()
        lower = []
        for j, (a, b) in enumerate(zip(parent, parent[1:])):
            profile = [0, .3, .15, .65, .4, 1] if j % 2 == 0 else [0, .6, .3, 1]
            seq = between(a, b, [a['p']+(b['p']-a['p'])*r for r in profile])
            lower += seq if not lower else seq[1:]
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0)
        self.assertTrue(tree['direct_legs_supported'])
        self.assertEqual(tree['diagonal_subdivision'], '5-3-5-3-5')

    def test_real_closed_candles_publish_expanding_both_directions(self):
        for sign in (1, -1):
            result = analyze(candle_fixture(sign), STEP)
            found = [p for p in result['patterns'] if p['type'] == 'leading_diagonal'
                     and p['evidence']['diagonal_form'] == 'expanding']
            self.assertTrue(found)
            for p in found:
                self.assertEqual(p['direction'], 'up' if sign == 1 else 'down')
                self.assertEqual(p['status'], 'structural_only')
                self.assertTrue(p['evidence']['internal_models_supported'])
                self.assertEqual(p['evidence']['expected_counts'], [3]*5)

    def test_publication_is_frozen_and_not_backdated(self):
        for sign in (1, -1):
            data = candle_fixture(sign)
            p = next(p for p in analyze(data, STEP)['patterns'] if p['type'] == 'leading_diagonal'
                     and p['evidence']['diagonal_form'] == 'expanding')
            n = p['confirmed_at']//STEP
            self.assertNotIn(p['id'], [x['id'] for x in analyze(data[:n-1], STEP)['patterns']])
            first = next(x for x in analyze(data[:n], STEP)['patterns'] if x['id'] == p['id'])
            for key in ('points', 'evidence', 'model_tree', 'confirmed_at'):
                self.assertEqual(first[key], p[key])

    def test_levels_remain_measured_references_not_forecasts(self):
        parent, lower = fixture()
        p = _pattern('leading_diagonal', 'leading', (3,)*5, False,
                     parent, 4, lower, 100, 0, {2: lower})
        levels = _levels(p)
        self.assertEqual([l['formula'] for l in levels], ['P0', 'P3', 'P4'])
        self.assertEqual([l['kind'] for l in levels], ['invalidation', 'boundary', 'boundary'])
        self.assertTrue(all(l['available_at'] == 100 and l['not_a_trade_stop'] for l in levels))

    def test_no_mutation_determinism_finite_json(self):
        parent, lower = fixture()
        before = copy.deepcopy((parent, lower))
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0)
        self.assertEqual(tree, _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0))
        self.assertEqual((parent, lower), before)
        json.dumps(tree, allow_nan=False)
        data = candle_fixture()
        before_data = copy.deepcopy(data)
        result = analyze(data, STEP)
        self.assertEqual(result, analyze(data, STEP))
        self.assertEqual(data, before_data)
        json.dumps(result, allow_nan=False)


if __name__ == '__main__':
    unittest.main()
