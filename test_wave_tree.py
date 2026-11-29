"""Offline tests of sampled recursive models, not trading performance."""
import copy
import json
import unittest

from wave_analysis import _model_tree, _pattern, _subwaves, MAX_TREE_NODES
from test_wave_analysis import points, STEP


def between(a, b, values, confirmed=100, segment=0):
    sign = 1 if b['p'] > a['p'] else -1
    count = len(values)-1
    return [{"i": a['i']+(b['i']-a['i'])*k/count,
             "t": a['t']+(b['t']-a['t'])*k/count,
             "p": value, "kind": ('L' if sign > 0 else 'H') if k % 2 == 0
             else ('H' if sign > 0 else 'L'),
             "confirmed_at": confirmed, "segment": segment}
            for k, value in enumerate(values)]


def fixture(sign=1):
    parent = points([sign*p for p in [100, 120, 110, 130]], spacing=60)
    values = [[100, 106, 103, 113, 108, 120], [120, 114, 117, 110],
              [110, 116, 113, 123, 118, 130]]
    chains = [between(a, b, [sign*x for x in v])
              for a, b, v in zip(parent, parent[1:], values)]
    lower = chains[0]+chains[1][1:]+chains[2][1:]
    return parent, lower, chains


class RecursiveModelTests(unittest.TestCase):
    def test_same_counts_distinguish_valid_and_invalid_inner_five(self):
        for sign in (1, -1):
            parent, lower, chains = fixture(sign)
            good = _model_tree('zigzag', parent, 4, {2: lower}, 100, 0)
            self.assertTrue(good['direct_legs_supported'])
            self.assertEqual([x['models'][0]['type'] for x in good['legs']],
                             ['impulse', 'zigzag', 'impulse'])
            bad_first = between(parent[0], parent[1],
                                [sign*x for x in [100, 110, 105, 112, 111, 120]])
            bad_lower = bad_first+chains[1][1:]+chains[2][1:]
            self.assertTrue(all(x['count_verified'] for x in
                                _subwaves(parent, bad_lower, (5, 3, 5), 100)))
            bad = _model_tree('zigzag', parent, 4, {2: bad_lower}, 100, 0)
            self.assertEqual(bad['status'], 'not_supported')
            self.assertEqual(bad['legs'][0]['reason'], 'no_supported_sampled_model')

    def test_pattern_candidate_uses_models_not_just_counts(self):
        parent, lower, chains = fixture()
        good = _pattern('zigzag', 'ABC', (5, 3, 5), False, parent, 4,
                        lower, 100, 0, {2: lower})
        self.assertEqual(good['status'], 'candidate')
        bad_lower = between(parent[0], parent[1], [100, 110, 105, 112, 111, 120])
        bad_lower += chains[1][1:]+chains[2][1:]
        bad = _pattern('zigzag', 'ABC', (5, 3, 5), False, parent, 4,
                       bad_lower, 100, 0, {2: bad_lower})
        self.assertTrue(bad['evidence']['count_verified'])
        self.assertEqual(bad['status'], 'structural_only')
        self.assertFalse(bad['evidence']['elliott_fully_validated'])

    def test_real_recursion_direction_degrees_and_unresolved_leaves(self):
        parent, lower, chains = fixture()
        smallest = []
        for j, (a, b) in enumerate(zip(chains[0], chains[0][1:])):
            profile = [0, .3, .15, .65, .4, 1] if j % 2 == 0 else [0, .6, .3, 1]
            values = [a['p']+(b['p']-a['p'])*x for x in profile]
            seq = between(a, b, values)
            smallest += seq if not smallest else seq[1:]
        tree = _model_tree('zigzag', parent, 4, {2: lower, 1: smallest}, 100, 0)
        child = tree['legs'][0]['models'][0]
        self.assertEqual(child['degree'], 'wing_2')
        self.assertTrue(child['direct_legs_supported'])
        self.assertEqual([x['direction'] for x in child['legs']],
                         ['up', 'down', 'up', 'down', 'up'])
        leaf = child['legs'][0]['models'][0]
        self.assertEqual(leaf['degree'], 'wing_1')
        self.assertEqual(leaf['reason'], 'no_finer_pivot_scale')
        self.assertFalse(leaf['fully_validated'])
        self.assertFalse(tree['fully_validated'])

    def test_future_pivots_and_other_segments_are_excluded(self):
        parent, lower, _ = fixture()
        self.assertTrue(_model_tree('zigzag', parent, 4, {2: lower}, 100, 0)
                        ['direct_legs_supported'])
        self.assertFalse(_model_tree('zigzag', parent, 4, {2: lower}, 99, 0)
                         ['direct_legs_supported'])
        other = [dict(p, segment=1) for p in lower]
        tree = _model_tree('zigzag', parent, 4, {2: other}, 100, 0)
        self.assertTrue(all(x['reason'] == 'exact_endpoints_unavailable' for x in tree['legs']))

    def test_missing_or_different_endpoint_is_not_invented(self):
        parent, lower, _ = fixture()
        for edited in (lower[1:], [dict(lower[0], p=99)]+lower[1:]):
            tree = _model_tree('zigzag', parent, 4, {2: edited}, 100, 0)
            self.assertFalse(tree['legs'][0]['endpoints_measured'])
            self.assertEqual(tree['legs'][0]['status'], 'unresolved')

    def test_triangle_context_is_not_just_five_swings(self):
        parent = points([100, 120, 110, 150, 130, 170], spacing=60)
        for j, allowed in ((1, False), (3, True)):
            a, b = parent[j:j+2]
            profile = [0, 40/26, 10/26, 32/26, 18/26, 1]
            chain = between(a, b, [a['p']+(b['p']-a['p'])*x for x in profile])
            tree = _model_tree('impulse', parent, 4, {2: chain}, 100, 0)
            leg = tree['legs'][j]
            self.assertEqual(bool(leg['models']), allowed)
            if allowed:
                self.assertEqual(leg['models'][0]['type'], 'triangle')
                self.assertEqual(leg['status'], 'supported_partial')
            else:
                self.assertEqual(leg['status'], 'unresolved')
                self.assertEqual(leg['reason'], 'constituent_detail_unresolved')
                self.assertNotIn('triangle', leg['allowed_types'])

    def test_geometry_does_not_become_validated_diagonal(self):
        parent = points([100, 120, 110, 128, 118, 134])
        tree = _model_tree('diagonal', parent, 4, {}, 100, 0)
        self.assertEqual(tree['status'], 'unresolved')
        self.assertEqual(tree['reason'], 'geometry_only_model_not_implemented')

    def test_no_mutation_determinism_and_json(self):
        parent, lower, _ = fixture()
        saved = copy.deepcopy((parent, lower))
        first = _model_tree('zigzag', parent, 4, {2: lower}, 100, 0)
        self.assertEqual(first, _model_tree('zigzag', parent, 4, {2: lower}, 100, 0))
        self.assertEqual((parent, lower), saved)
        json.dumps(first, allow_nan=False)

    def test_budget_is_explicit_not_success(self):
        parent, lower, _ = fixture()
        tree = _model_tree('zigzag', parent, 4, {2: lower}, 100, 0, [1])
        self.assertEqual(tree['status'], 'unresolved')
        self.assertEqual(tree['reason'], 'tree_node_budget')
        self.assertFalse(tree['fully_validated'])
        self.assertGreater(MAX_TREE_NODES, 1)

    def test_two_zigzags_in_impulse_are_not_globally_forbidden(self):
        parent = points([100, 120, 110, 150, 130, 170], spacing=60)
        lower = []
        for j, (a, b) in enumerate(zip(parent, parent[1:])):
            profile = [0, .3, .15, .65, .4, 1] if j % 2 == 0 else [0, .6, .3, 1]
            seq = between(a, b, [a['p']+(b['p']-a['p'])*x for x in profile])
            lower += seq if not lower else seq[1:]
        tree = _model_tree('impulse', parent, 4, {2: lower}, 100, 0)
        self.assertTrue(tree['direct_legs_supported'])
        self.assertEqual(tree['legs'][1]['models'][0]['type'], 'zigzag')
        self.assertEqual(tree['legs'][3]['models'][0]['type'], 'zigzag')

    def test_flat_subtypes_have_corrective_a_b_and_motive_c(self):
        cases = [('flat', [100, 120, 101, 122]),
                 ('expanded_flat', [100, 120, 96, 125]),
                 ('running_flat', [100, 120, 96, 115])]
        for kind, values in cases:
            for sign in (1, -1):
                parent = points([sign*x for x in values], spacing=60)
                lower = []
                for j, (a, b) in enumerate(zip(parent, parent[1:])):
                    profile = [0, .3, .15, .65, .4, 1] if j == 2 else [0, .6, .3, 1]
                    seq = between(a, b, [a['p']+(b['p']-a['p'])*x for x in profile])
                    lower += seq if not lower else seq[1:]
                tree = _model_tree(kind, parent, 4, {2: lower}, 100, 0)
                self.assertTrue(tree['direct_legs_supported'], (kind, sign))
                self.assertEqual([x['models'][0]['type'] for x in tree['legs']],
                                 ['zigzag', 'zigzag', 'impulse'])
                self.assertFalse(tree['fully_validated'])

    def test_deeper_unsupported_model_propagates_to_parent(self):
        parent, lower, chains = fixture()
        a, b = chains[0][:2]
        # Five lower swings, but third strictly shorter than first and fifth.
        profile = [0, .5, .25, .6, .55, 1]
        smallest = between(a, b, [a['p']+(b['p']-a['p'])*x for x in profile])
        tree = _model_tree('zigzag', parent, 4, {2: lower, 1: smallest}, 100, 0)
        self.assertEqual(tree['legs'][0]['models'][0]['status'], 'not_supported')
        self.assertEqual(tree['legs'][0]['reason'], 'descendant_not_supported')
        self.assertEqual(tree['status'], 'not_supported')
        self.assertFalse(tree['direct_legs_supported'])


if __name__ == '__main__':
    unittest.main()
