"""Limited leading-diagonal grammar: research subset, not video-method proof."""
import copy
import json
import unittest

from wave_analysis import (_leading_shapes, _internal_types, _model_tree,
                           _pattern, _levels, analyze)
from test_wave_analysis import points, STEP
from test_wave_tree import between
from test_wave_ending import fixture, candle_fixture


class LeadingDiagonalTests(unittest.TestCase):
    def test_contracting_outline_both_directions_and_excluded_variants(self):
        for sign in (1, -1):
            parent, _ = fixture(sign)
            self.assertEqual(_leading_shapes(parent)[0][0], 'leading_diagonal')
            for values in ([100, 130, 115, 140, 125, 145],
                           [100, 120, 110, 140, 115, 140],
                           [100, 130, 115, 140, 132, 145],
                           [100, 130, 115, 140, 128, 139]):
                self.assertFalse(_leading_shapes(points([sign*x for x in values])))
            bad_times = copy.deepcopy(parent)
            bad_times[3]['i'] = bad_times[2]['i']
            self.assertFalse(_leading_shapes(bad_times))

    def test_five_actual_zigzags_not_just_three_swings_or_wedge(self):
        for sign in (1, -1):
            parent, lower = fixture(sign)
            good = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0,
                               parent_type='impulse', parent_leg_index=0)
            self.assertTrue(good['direct_legs_supported'])
            self.assertEqual([x['models'][0]['type'] for x in good['legs']], ['zigzag']*5)
            a, b = parent[:2]
            flat = between(a, b, [a['p']+(b['p']-a['p'])*r for r in [0, 1/1.1, .05/1.1, 1]])
            bad = _model_tree('leading_diagonal', parent, 4, {2: flat+lower[4:]}, 100, 0,
                              parent_type='impulse', parent_leg_index=0)
            self.assertEqual(bad['legs'][0]['observed_count'], 3)
            self.assertEqual(bad['legs'][0]['status'], 'not_supported')
            self.assertFalse(bad['direct_legs_supported'])

    def test_position_only_impulse_one_or_zigzag_a(self):
        parent, lower = fixture()
        for kind, size in (('impulse', 5), ('zigzag', 3), ('flat', 3),
                           ('expanded_flat', 3), ('running_flat', 3),
                           ('triangle', 5), ('double_zigzag', 3),
                           ('triple_zigzag', 5), ('ending_diagonal', 5),
                           ('leading_diagonal', 5)):
            for j in range(size):
                expected = kind in ('impulse', 'zigzag') and j == 0
                self.assertEqual('leading_diagonal' in _internal_types(kind, j), expected)
                tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0,
                                   parent_type=kind, parent_leg_index=j)
                self.assertEqual(tree['parent_context']['position_supported'], expected)
                if not expected:
                    self.assertEqual(tree['reason'], 'leading_position_not_allowed')

    def test_initial_position_not_blocked_by_ending_terminal_ancestor_policy(self):
        parent, lower = fixture()
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0,
                           parent_type='zigzag', parent_leg_index=0, terminal_scope=False)
        self.assertTrue(tree['direct_legs_supported'])
        self.assertTrue(tree['parent_context']['position_supported'])

    def test_root_has_no_invented_parent_and_never_full_validation(self):
        parent, lower = fixture()
        p = _pattern('leading_diagonal', 'leading', (3,)*5, False, parent, 4,
                     lower, 100, 0, {2: lower})
        self.assertEqual(p['status'], 'structural_only')
        self.assertTrue(p['evidence']['internal_models_supported'])
        self.assertFalse(p['evidence']['parent_context_verified'])
        self.assertFalse(p['model_tree']['parent_context']['position_supported'])
        self.assertFalse(p['model_tree']['fully_validated'])
        self.assertFalse(p['evidence']['elliott_fully_validated'])
        self.assertFalse(p['evidence']['alternative_53535_not_implemented'])

    def test_nested_initial_leg_links_model_not_geometrical_outline(self):
        for kind, values in (('impulse', [100, 145, 120, 180, 150, 190]),
                             ('zigzag', [100, 145, 120, 170])):
            for sign in (1, -1):
                parent = points([sign*x for x in values], spacing=300)
                diag, _ = fixture(sign)
                child = between(parent[0], parent[1], [p['p'] for p in diag])
                finer = []
                for a, b in zip(child, child[1:]):
                    seq = between(a, b, [a['p']+(b['p']-a['p'])*r for r in [0, .6, .3, 1]])
                    finer += seq if not finer else seq[1:]
                tree = _model_tree(kind, parent, 8, {4: child, 2: finer}, 100, 0)
                leg = tree['legs'][0]
                leading = next(m for m in leg['models'] if m['type'] == 'leading_diagonal')
                self.assertEqual(leg['status'], 'supported_partial')
                self.assertTrue(leading['parent_context']['position_supported'])
                self.assertEqual(leading['parent_context']['parent_type'], kind)
                self.assertEqual(leading['degree'], 'wing_4')
                # Same exterior without measured zigzag constituents is not enough.
                unresolved = _model_tree(kind, parent, 8, {4: child}, 100, 0)
                self.assertFalse(any(m['type'] == 'leading_diagonal'
                                     for m in unresolved['legs'][0]['models']))

    def test_lack_of_detail_future_or_other_segment_not_evidence(self):
        parent, lower = fixture()
        for data, cutoff in ((lower, 99), ([dict(x, segment=1) for x in lower], 100),
                             (parent, 100)):
            tree = _model_tree('leading_diagonal', parent, 4, {2: data}, cutoff, 0)
            self.assertFalse(tree['direct_legs_supported'])
            self.assertTrue(all(x['status'] == 'unresolved' for x in tree['legs']))
        self.assertEqual(_model_tree('leading_diagonal', parent, 1, {}, 100, 0)['reason'],
                         'no_finer_pivot_scale')

    def test_unsupported_outline_rejected_and_budget_remains_explicit(self):
        parent, lower = fixture()
        invalid = points([100, 120, 110, 140, 115, 140])
        self.assertEqual(_model_tree('leading_diagonal', invalid, 4, {}, 100, 0)['reason'],
                         'leading_outline_not_supported')
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0, budget=[1])
        self.assertEqual(tree['reason'], 'tree_node_budget')
        self.assertFalse(tree['fully_validated'])

    def test_real_candles_publish_ambiguous_roots_without_claimed_context(self):
        for sign in (1, -1):
            result = analyze(candle_fixture(sign), STEP)
            found = [p for p in result['patterns'] if p['type'] == 'leading_diagonal']
            self.assertTrue(found)
            self.assertTrue(any(p['type'] == 'ending_diagonal' for p in result['patterns']))
            for p in found:
                self.assertEqual(p['status'], 'structural_only')
                self.assertTrue(p['evidence']['internal_models_supported'])
                self.assertFalse(p['evidence']['parent_context_verified'])

    def test_levels_are_only_measured_points_not_new_targets_or_stops(self):
        for sign in (1, -1):
            result = analyze(candle_fixture(sign), STEP)
            p = next(p for p in result['patterns'] if p['type'] == 'leading_diagonal')
            levels = _levels(p)
            self.assertEqual([x['kind'] for x in levels], ['invalidation', 'boundary', 'boundary'])
            self.assertEqual([x['formula'] for x in levels], ['P0', 'P3', 'P4'])
            self.assertEqual([x['price'] for x in levels], [p['points'][j]['p'] for j in (0, 3, 4)])
            self.assertTrue(all(x['source_points'] and x['not_a_trade_stop'] for x in levels))
            self.assertTrue(all(x['available_at'] == p['confirmed_at'] for x in levels))

    def test_publication_frozen_and_not_backdated(self):
        data = candle_fixture()
        p = next(x for x in analyze(data, STEP)['patterns'] if x['type'] == 'leading_diagonal')
        n = p['confirmed_at']//STEP
        self.assertNotIn(p['id'], [x['id'] for x in analyze(data[:n-1], STEP)['patterns']])
        first = next(x for x in analyze(data[:n], STEP)['patterns'] if x['id'] == p['id'])
        for key in ('points', 'evidence', 'model_tree', 'confirmed_at'):
            self.assertEqual(first[key], p[key])

    def test_no_input_mutation_determinism_and_finite_json(self):
        parent, lower = fixture()
        before = copy.deepcopy((parent, lower))
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0)
        self.assertEqual(tree, _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0))
        self.assertEqual((parent, lower), before)
        json.dumps(tree, allow_nan=False)

    def test_deeper_failure_is_not_hidden_by_supported_outer_zigzags(self):
        parent, lower = fixture()
        a, b = lower[:2]
        bad_inner = between(a, b, [a['p']+(b['p']-a['p'])*r
                                   for r in [0, .5, .25, .6, .55, 1]])
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower, 1: bad_inner}, 100, 0)
        self.assertFalse(tree['direct_legs_supported'])
        self.assertEqual(tree['legs'][0]['reason'], 'descendant_not_supported')
        self.assertEqual(tree['status'], 'not_supported')

    def test_alternative_53535_is_supported_as_separate_whole_scheme(self):
        parent, _ = fixture()
        lower = []
        for j, (a, b) in enumerate(zip(parent, parent[1:])):
            profile = [0, .3, .15, .65, .4, 1] if j % 2 == 0 else [0, .6, .3, 1]
            seq = between(a, b, [a['p']+(b['p']-a['p'])*r for r in profile])
            lower += seq if not lower else seq[1:]
        tree = _model_tree('leading_diagonal', parent, 4, {2: lower}, 100, 0)
        self.assertTrue(tree['direct_legs_supported'])
        self.assertEqual(tree['diagonal_subdivision'], '5-3-5-3-5')
        self.assertFalse(tree['fully_validated'])


if __name__ == '__main__':
    unittest.main()
