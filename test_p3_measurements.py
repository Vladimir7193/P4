"""P3 step 1: measured references, explicit unknowns and publication-time data."""
import copy
import json
import unittest

from wave_analysis import _levels, _pattern, analyze
import test_wave_levels as typed
from test_wave_analysis import STEP, points
from test_p2_grammar import candle_fixture


def model(kind, values):
    anchors = points(values)
    return _pattern(kind, kind, (), kind in ('diagonal', 'flag'), anchors,
                    2, [], max(p['confirmed_at'] for p in anchors), 0, {})


class P3Measurements(unittest.TestCase):
    fixtures = {
        'leading_diagonal': [100, 120, 110, 126, 114, 129],
        'ending_diagonal': [100, 120, 110, 126, 114, 129],
        'triangle': [100, 130, 105, 125, 110, 120],
        'barrier_triangle': [100, 130, 105, 130, 110, 120],
        'expanding_triangle': [100, 120, 95, 125, 90, 130],
        'double_three': [100, 120, 105, 125],
        'triple_three': [100, 120, 105, 125, 110, 130],
        'double_zigzag': [100, 120, 105, 125],
        'triple_zigzag': [100, 120, 105, 125, 110, 130],
    }

    def test_new_families_lengths_and_ratios_are_arithmetic_both_directions(self):
        for kind, values in self.fixtures.items():
            for sign in (1, -1):
                with self.subTest(kind=kind, sign=sign):
                    p = model(kind, [sign*x for x in values])
                    m = p['evidence']['wave_measurements']
                    self.assertEqual([x['value'] for x in m['lengths']],
                                     [abs(b-a) for a, b in zip(values, values[1:])])
                    lengths = {x['wave']: x['value'] for x in m['lengths']}
                    for r in m['ratios']:
                        a, b = r['comparison'].split('/')
                        self.assertEqual(r['value'], lengths[a]/lengths[b])
                    self.assertFalse(m['author_verified'])
                    self.assertTrue(m['not_a_validation_rule'])
                    self.assertIsNone(m['equality_tolerance'])

    def test_measurement_sources_labels_and_availability(self):
        for kind, values in self.fixtures.items():
            p = model(kind, values)
            m = p['evidence']['wave_measurements']
            for row in m['lengths']:
                self.assertEqual(row['available_at'], p['confirmed_at'])
                for source in row['source_points']:
                    self.assertEqual(source['label'], p['points'][source['index']]['label'])
                    self.assertEqual(source['p'], p['points'][source['index']]['p'])
                    self.assertLessEqual(source['confirmed_at'], p['confirmed_at'])

    def test_zero_denominator_is_null_not_infinity(self):
        m = model('double_three', [100, 100, 95, 110])['evidence']['wave_measurements']
        self.assertIsNone(m['ratios'][0]['value'])
        json.dumps(m, allow_nan=False)

    def test_all_levels_have_explicit_origin_status(self):
        for kind, values in dict(typed.TypedLevelTests.fixtures, **self.fixtures).items():
            for l in _levels(model(kind, values)):
                self.assertIn(l['basis_status'], ('measured_reference', 'research_assumption', 'engineering_policy'))
                self.assertFalse(l['author_verified'])
                if l['kind'] == 'equality':
                    self.assertEqual(l['basis_status'], 'research_assumption')
                if l['kind'] == 'invalidation':
                    self.assertEqual(l['basis_status'], 'engineering_policy')
                if l['kind'] == 'boundary':
                    self.assertEqual(l['basis_status'], 'measured_reference')

    def test_conditions_never_invent_confirmation_or_sloping_trigger(self):
        for kind, values in dict(typed.TypedLevelTests.fixtures, **self.fixtures).items():
            for sign in (1, -1):
                p = model(kind, [sign*x for x in values])
                c = p['evidence']['condition_policy']
                self.assertFalse(c['author_verified'])
                self.assertTrue(c['recognition']['not_trade_confirmation'])
                for key in ('trade_confirmation', 'sloping_boundary_trigger'):
                    self.assertEqual(c[key]['status'], 'unresolved')
                    self.assertIsNone(c[key]['condition'])
                self.assertFalse(any(l['role'] == 'confirmation' for l in _levels(p)))

    def test_cancellation_is_explicit_mirrored_engineering_policy(self):
        for sign in (1, -1):
            p = model('impulse', [sign*x for x in typed.TypedLevelTests.fixtures['impulse']])
            c = p['evidence']['condition_policy']['continuation_cancellation']
            self.assertEqual(c['price'], sign*100)
            self.assertEqual(c['operator'], 'low < P0' if sign == 1 else 'high > P0')
            self.assertTrue(c['does_not_erase_historical_shape'])
            self.assertTrue(c['not_a_trade_stop'])

    def test_family_policies_are_not_universal_trade_rules(self):
        expected = {'leading_diagonal': 'diagonal', 'ending_diagonal': 'diagonal',
                    'triangle': 'triangle', 'barrier_triangle': 'triangle',
                    'expanding_triangle': 'triangle', 'double_three': 'combination',
                    'triple_three': 'combination', 'double_zigzag': 'multiple_zigzag',
                    'triple_zigzag': 'multiple_zigzag'}
        for kind, family in expected.items():
            p = model(kind, self.fixtures[kind])
            self.assertEqual(p['evidence']['condition_policy']['model_family'], family)

    def test_geometry_does_not_gain_wave_measurements(self):
        for kind in ('flag', 'diagonal'):
            p = model(kind, typed.TypedLevelTests.fixtures[kind])
            self.assertNotIn('wave_measurements', p['evidence'])
            self.assertEqual(p['evidence']['condition_policy']['model_family'], 'geometry')

    def test_measurements_do_not_mutate_models(self):
        p = model('triple_three', self.fixtures['triple_three'])
        before = copy.deepcopy(p)
        ls = _levels(p)
        self.assertEqual(p, before)
        ls[0]['source_points'][0]['p'] = 999
        self.assertEqual(p, before)

    def test_p2_real_publications_freeze_p3_on_prefix_both_directions(self):
        for kind in ('double_three', 'triple_three', 'barrier_triangle', 'expanding_triangle',
                     'expanding_ending', 'truncated_ending'):
            for sign in (1, -1):
                data = candle_fixture(kind, sign)
                end = analyze(data, STEP)
                target_type = 'ending_diagonal' if 'ending' in kind else kind
                p = next(p for p in end['patterns'] if p['type'] == target_type)
                prefix = analyze(data[:p['confirmed_at']//STEP], STEP)
                first = next(x for x in prefix['patterns'] if x['id'] == p['id'])
                self.assertEqual(first['evidence'], p['evidence'])
                self.assertEqual(_levels(first), _levels(p))
                self.assertEqual(p['evidence']['wave_measurements']['available_at'], p['confirmed_at'])
                for row in p['evidence']['wave_measurements']['lengths']:
                    self.assertTrue(all(s['confirmed_at'] <= row['available_at'] for s in row['source_points']))


if __name__ == '__main__':
    unittest.main()
