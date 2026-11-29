"""Typed level provenance and arithmetic: no trading/profitability claims."""
import copy
import json
import unittest

from wave_analysis import _levels, _pattern, analyze
from test_wave_analysis import points, path, STEP


def model(kind, values):
    return _pattern(kind, kind, (), kind in ('diagonal', 'flag'),
                    points(values), 2, [], 1000000, 0, {})


class TypedLevelTests(unittest.TestCase):
    fixtures = {
        'impulse': [100, 120, 110, 140, 125, 160],
        'zigzag': [100, 120, 110, 135],
        'flat': [100, 120, 101, 123],
        'expanded_flat': [100, 120, 97, 125],
        'running_flat': [100, 120, 97, 115],
        'triangle': [100, 130, 105, 125, 110, 120],
        'diagonal': [100, 120, 110, 130, 115, 135],
        'flag': [100, 140, 125, 135, 120, 130],
        'double_zigzag': [100, 120, 110, 135],
        'triple_zigzag': [100, 120, 110, 135, 120, 150],
    }

    def test_all_types_both_directions_have_frozen_sources_and_roles(self):
        for kind, values in self.fixtures.items():
            for sign in (1, -1):
                with self.subTest(kind=kind, sign=sign):
                    pattern = model(kind, [sign*x for x in values])
                    before = copy.deepcopy(pattern)
                    levels = _levels(pattern)
                    self.assertEqual(pattern, before)
                    self.assertTrue(levels)
                    for level in levels:
                        self.assertEqual(level['pattern_id'], pattern['id'])
                        self.assertEqual(level['parent_model_type'], kind)
                        self.assertEqual(level['degree'], 'wing_2')
                        self.assertEqual(level['available_at'], pattern['confirmed_at'])
                        self.assertIn(level['role'], ('reference', 'continuation_invalidation'))
                        self.assertTrue(level['not_a_trade_stop'])
                        self.assertTrue(level['formula'] and level['basis'])
                        for source in level['source_points']:
                            self.assertEqual(source['p'], pattern['points'][source['index']]['p'])
                            self.assertIsNot(source, pattern['points'][source['index']])
                    json.dumps(levels, allow_nan=False)

    def test_impulse_measures_fifth_from_four_not_from_two(self):
        for sign in (1, -1):
            p = model('impulse', [sign*x for x in self.fixtures['impulse']])
            eq = [x for x in _levels(p) if x['kind'] == 'equality']
            self.assertEqual([x['price'] for x in eq], [sign*145, sign*155])
            self.assertEqual([x['formula'] for x in eq], ['P4 + (P1 - P0)', 'P4 + (P3 - P2)'])

    def test_abc_equalities_are_not_impulse_fifth_levels(self):
        for kind in ('zigzag', 'flat', 'expanded_flat', 'running_flat'):
            for sign in (1, -1):
                values = [sign*x for x in self.fixtures[kind]]
                eq = next(x for x in _levels(model(kind, values)) if x['kind'] == 'equality')
                self.assertEqual(eq['price'], values[2]+values[1]-values[0])
                self.assertIn('C = A', eq['label'])
                self.assertEqual([x['index'] for x in eq['source_points']], [2, 1, 0])

    def test_flats_triangles_and_wedges_have_no_generic_fibonacci_targets(self):
        for kind in ('flat', 'expanded_flat', 'running_flat', 'triangle', 'diagonal', 'flag'):
            levels = _levels(model(kind, self.fixtures[kind]))
            self.assertFalse(any(x['kind'] in ('projection', 'retracement') for x in levels))
        for kind in ('triangle', 'diagonal'):
            levels = _levels(model(kind, self.fixtures[kind]))
            self.assertEqual([x['kind'] for x in levels], ['invalidation', 'boundary', 'boundary'])
            self.assertEqual([x['price'] for x in levels[1:]], self.fixtures[kind][3:5])

    def test_flag_measured_move_is_geometry_not_wave_equality(self):
        levels = _levels(model('flag', self.fixtures['flag']))
        move = next(x for x in levels if x['kind'] == 'measured_move')
        self.assertEqual(move['price'], 160)
        self.assertIn('geometry_only', move['basis'])
        self.assertFalse(any(x['kind'] == 'equality' for x in levels))

    def test_retained_ratios_are_explicit_assumptions_with_signed_arithmetic(self):
        for kind in ('impulse', 'zigzag'):
            for sign in (1, -1):
                p = model(kind, [sign*x for x in self.fixtures[kind]])
                raw = [x['p'] for x in p['points']]
                for level in _levels(p):
                    if 'coefficient' not in level:
                        continue
                    self.assertEqual(level['basis'], 'legacy_research_ratio')
                    self.assertIn('research assumption', level['label'])
                    r = level['coefficient']
                    expected = (raw[-1]-r*(raw[-1]-raw[0]) if level['kind']=='retracement'
                                else raw[-2]+r*(raw[1]-raw[0]))
                    self.assertAlmostEqual(level['price'], expected)

    def test_impulse_comparisons_do_not_require_third_longest_or_limit_fifth(self):
        p = model('impulse', [100, 120, 110, 130, 125, 185])
        m = p['evidence']['wave_measurements']
        self.assertEqual([x['value'] for x in m['lengths']], [20, 20, 60])
        self.assertEqual([x['value'] for x in m['ratios']], [1, 3, 3])
        self.assertIsNone(m['equality_tolerance'])
        self.assertTrue(m['not_a_validation_rule'])

    def test_abc_comparison_includes_running_flat_without_forcing_c_equal_a(self):
        p = model('running_flat', self.fixtures['running_flat'])
        m = p['evidence']['wave_measurements']
        self.assertEqual([x['value'] for x in m['lengths']], [20, 23, 18])
        self.assertEqual([x['comparison'] for x in m['ratios']], ['B/A', 'C/A'])
        self.assertAlmostEqual(m['ratios'][1]['value'], .9)
        self.assertFalse(p['evidence']['elliott_fully_validated'])

    def test_levels_are_not_rewritten_by_future_candles(self):
        data = path([110, 100, 120, 110, 140, 125, 160, 145], spacing=5)
        end = analyze(data, STEP)
        p = next(x for x in end['patterns'] if x['type'] == 'impulse')
        first = analyze(data[:p['confirmed_at']//STEP], STEP)
        a = [x for x in first['levels'] if x['pattern_id'] == p['id']]
        b = [x for x in end['levels'] if x['pattern_id'] == p['id']]
        self.assertTrue(a)
        self.assertEqual(a, b)
        self.assertTrue(all(s['t'] < x['available_at'] for x in b for s in x['source_points']))

    def test_unknown_or_price_event_has_no_invented_level_policy(self):
        self.assertEqual(_levels({'type': 'sweep'}), [])
        p = model('zigzag', self.fixtures['zigzag'])
        p['type'] = 'unknown_future_type'
        self.assertEqual(_levels(p), [])


if __name__ == '__main__':
    unittest.main()
