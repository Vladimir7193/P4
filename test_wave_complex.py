"""Double/triple zigzags: constituent models, not silhouettes or swing counts."""
import copy
import json
import unittest
from dataclasses import replace

from engine import Candle
from wave_analysis import analyze, _complex_shapes, _model_tree, _pattern, _levels
from test_wave_analysis import points, STEP
from test_wave_tree import between


def fixture(triple=False, sign=1):
    values = [100, 120, 110, 135, 120, 150] if triple else [100, 120, 110, 130]
    parent = points([sign*x for x in values], spacing=60)
    lower = []
    for a, b in zip(parent, parent[1:]):
        chain = between(a, b, [a['p']+(b['p']-a['p'])*r for r in [0, .6, .3, 1]])
        lower += chain if not lower else chain[1:]
    return parent, lower


def pattern(parent, lower, triple=False, events=None):
    kind = 'triple_zigzag' if triple else 'double_zigzag'
    return _pattern(kind, kind, (3,)*(len(parent)-1), False, parent, 4,
                    lower, 100, 0, {2: lower} if events is None else events)


def candle_fixture(triple=False, sign=1):
    parent, lower = fixture(triple)
    # Smaller alternating turns every two bars: wing 2 measures constituent
    # ABCs; wing 4 suppresses their inner turns and retains W/X/Y(/X/Z).
    values = [110-10*i/6 for i in range(6)]
    vertices = [p['p'] for p in lower]
    for a, b in zip(vertices, vertices[1:]):
        values += [a, (a+b)/2]
    values += [vertices[-1]]
    values += [vertices[-1]-i for i in range(1, 9)]
    return [Candle(i*STEP, sign*p, sign*p+.01, sign*p-.01, sign*p)
            for i, p in enumerate(values)]


class ComplexCorrectionTests(unittest.TestCase):
    def test_outlines_are_only_progressing_subset_both_directions(self):
        for triple in (False, True):
            for sign in (1, -1):
                parent, _ = fixture(triple, sign)
                shapes = _complex_shapes(parent)
                self.assertEqual(shapes[0][0], 'triple_zigzag' if triple else 'double_zigzag')
        for values in ([100, 120, 99, 130], [100, 120, 110, 119],
                       [100, 120, 100, 130], [100, 120, 110, 130, 109, 140]):
            self.assertFalse(_complex_shapes(points(values)))

    def test_w_y_z_are_whole_zigzags_and_x_is_corrective(self):
        for triple in (False, True):
            for sign in (1, -1):
                parent, lower = fixture(triple, sign)
                p = pattern(parent, lower, triple)
                self.assertEqual(p['status'], 'candidate')
                tree = p['model_tree']
                self.assertTrue(tree['direct_legs_supported'])
                self.assertTrue(all(x['models'][0]['type'] == 'zigzag' for x in tree['legs']))
                labels = ['0','W','X1','Y','X2','Z'] if triple else ['0','W','X','Y']
                self.assertEqual([x['label'] for x in p['points']], labels)
                self.assertEqual([x['label'] for x in tree['legs']], labels[1:])
                self.assertTrue(all(x['models'][0]['degree'] == 'wing_2' for x in tree['legs']))
                self.assertFalse(tree['fully_validated'])
                self.assertFalse(p['evidence']['elliott_fully_validated'])

    def test_five_three_five_is_not_three_corrective_models(self):
        from test_wave_tree import fixture as abc_fixture
        parent, lower, _ = abc_fixture()
        self.assertEqual(pattern(parent, lower)['status'], 'structural_only')
        self.assertFalse(pattern(parent, lower)['evidence']['internal_models_supported'])

    def test_flat_w_is_not_mislabelled_double_zigzag(self):
        parent, lower = fixture()
        a, b = parent[:2]
        flat = between(a, b, [a['p']+(b['p']-a['p'])*r
                              for r in [0, 1/1.1, .05/1.1, 1]])
        replaced = flat + [p for p in lower if p['i'] > b['i']]
        p = pattern(parent, replaced)
        self.assertTrue(p['evidence']['count_verified'])
        self.assertFalse(p['evidence']['internal_models_supported'])
        self.assertEqual(p['model_tree']['legs'][0]['status'], 'not_supported')

    def test_impulse_x_cannot_connect_two_zigzags(self):
        parent, lower = fixture()
        a, b = parent[1:3]
        imp = between(a, b, [a['p']+(b['p']-a['p'])*r for r in [0,.3,.15,.65,.4,1]])
        replaced = [p for p in lower if p['i'] < a['i']] + imp
        replaced += [p for p in lower if p['i'] > b['i']]
        tree = pattern(parent, replaced)['model_tree']
        # An impulse is not corrective X. Its silhouette also permits a
        # triple-three hypothesis whose constituents are unavailable: unknown,
        # not a validated connector and not a universal corrective violation.
        self.assertEqual(tree['legs'][1]['status'], 'unresolved')
        self.assertEqual(tree['legs'][1]['reason'], 'constituent_detail_unresolved')
        self.assertFalse(tree['direct_legs_supported'])

    def test_x_may_be_a_supported_flat_not_only_a_zigzag(self):
        parent, lower = fixture()
        a, b = parent[1:3]
        flat = between(a,b,[a['p']+(b['p']-a['p'])*r for r in [0,1/1.1,.05/1.1,1]])
        data = [p for p in lower if p['i']<a['i']] + flat
        data += [p for p in lower if p['i']>b['i']]
        p = pattern(parent,data)
        self.assertEqual(p['status'],'candidate')
        self.assertEqual(p['model_tree']['legs'][1]['models'][0]['type'],'flat')

    def test_triple_requires_z_not_just_valid_w_and_y(self):
        parent, lower = fixture(True)
        a,b = parent[-2:]
        flat = between(a,b,[a['p']+(b['p']-a['p'])*r for r in [0,1/1.1,.05/1.1,1]])
        data = [p for p in lower if p['i']<a['i']] + flat
        p = pattern(parent,data,True)
        self.assertTrue(p['evidence']['count_verified'])
        self.assertEqual(p['status'],'structural_only')
        self.assertEqual(p['model_tree']['legs'][-1]['status'],'not_supported')

    def test_deep_failure_in_w_is_not_hidden_by_complex_alternative(self):
        parent, lower = fixture()
        a, b = lower[:2]
        invalid_five = between(a, b, [a['p']+(b['p']-a['p'])*r
                                     for r in [0,.5,.25,.6,.55,1]])
        p = pattern(parent, lower, events={2:lower,1:invalid_five})
        self.assertEqual(p['model_tree']['status'], 'not_supported')
        self.assertEqual(p['status'], 'structural_only')

    def test_missing_delayed_or_wrong_segment_constituents_are_not_evidence(self):
        parent, lower = fixture()
        for data in ([], lower[1:], [dict(x, confirmed_at=101) for x in lower],
                     [dict(x, segment=1) for x in lower]):
            p = pattern(parent, data)
            self.assertFalse(p['evidence']['internal_models_supported'])

    def test_nested_complex_correction_requires_its_own_constituents(self):
        parent = points([100, 120, 110, 150, 130, 170], spacing=120)
        a, b = parent[1:3]
        # An impulse's second wave can itself be a double zigzag.
        four = between(a, b, [120, 112, 116, 110])
        finer = []
        for start, end in zip(four, four[1:]):
            seq = between(start, end, [start['p']+(end['p']-start['p'])*r for r in [0,.6,.3,1]])
            finer += seq if not finer else seq[1:]
        good = _model_tree('impulse', parent, 8, {4:four,2:finer}, 100, 0)
        self.assertIn('double_zigzag', [m['type'] for m in good['legs'][1]['models']])
        missing = _model_tree('impulse', parent, 8, {4:four}, 100, 0)
        self.assertNotIn('double_zigzag', [m['type'] for m in missing['legs'][1]['models']])

    def test_levels_have_signed_component_equalities_and_provenance(self):
        for triple in (False, True):
            for sign in (1, -1):
                parent, lower = fixture(triple, sign)
                p = pattern(parent, lower, triple)
                levels = _levels(p)
                eq = [x for x in levels if x['kind']=='equality']
                self.assertEqual(len(eq), 2 if triple else 1)
                base = parent[-2]['p']
                expected = [base+parent[1]['p']-parent[0]['p']]
                if triple: expected += [base+parent[3]['p']-parent[2]['p']]
                self.assertEqual([x['price'] for x in eq], expected)
                self.assertTrue(all(x['role']=='reference' for x in eq))
                self.assertTrue(all(x['pattern_id']==p['id'] and x['degree']==p['degree']
                                    and x['source_points'] and x['formula'] for x in levels))
                self.assertFalse(any(x['kind']=='projection' for x in levels))

    def test_real_closed_bars_publish_double_and_triple_not_just_helper_trees(self):
        for triple in (False, True):
            for sign in (1, -1):
                kind = 'triple_zigzag' if triple else 'double_zigzag'
                data = candle_fixture(triple, sign)
                result = analyze(data, STEP)
                found = [p for p in result['patterns'] if p['type']==kind]
                self.assertTrue(found, (kind,sign))
                self.assertTrue(all(p['evidence']['internal_models_supported'] for p in found))
                self.assertTrue(all(p['status']=='candidate' for p in found))
                self.assertTrue(all(p['direction']==('up' if sign>0 else 'down') for p in found))

    def test_publication_is_not_backdated_and_tree_is_frozen(self):
        for triple in (False,True):
            for sign in (1,-1):
                data = candle_fixture(triple,sign)
                end = analyze(data, STEP)
                kind = 'triple_zigzag' if triple else 'double_zigzag'
                p = next(x for x in end['patterns'] if x['type']==kind)
                n = p['confirmed_at']//STEP
                self.assertNotIn(p['id'], {x['id'] for x in analyze(data[:n-1],STEP)['patterns']})
                first = next(x for x in analyze(data[:n],STEP)['patterns'] if x['id']==p['id'])
                for key in ('points','model_tree','evidence','confirmed_at'):
                    self.assertEqual(first[key],p[key])

    def test_silhouette_and_unconfirmed_constituents_do_not_publish_wxy(self):
        from test_wave_analysis import path
        data = path([110,100,120,110,130,120], spacing=5)
        self.assertFalse(any(x['type'] in ('double_zigzag','triple_zigzag')
                             for x in analyze(data,STEP)['patterns']))

    def test_gap_disconnects_and_does_not_stitch_constituents(self):
        data = candle_fixture()
        split = 15
        gapped = data[:split] + [replace(x,t=x.t+3*STEP) for x in data[split:]]
        self.assertFalse(any(x['type']=='double_zigzag' for x in analyze(gapped,STEP)['patterns']))
        p = next(x for x in analyze(data,STEP)['patterns'] if x['type']=='double_zigzag')
        extra = Candle(data[-1].t+3*STEP,120,121,119,120)
        old = next(x for x in analyze(data+[extra],STEP)['patterns'] if x['id']==p['id'])
        self.assertEqual(old['status'],'disconnected')

    def test_no_mutation_determinism_and_finite_json(self):
        data = candle_fixture(True)
        saved = copy.deepcopy(data)
        a = analyze(data,STEP)
        self.assertEqual(a,analyze(data,STEP))
        self.assertEqual(data,saved)
        json.dumps(a,allow_nan=False)

    def test_single_swing_is_unresolved_not_failed_internal_model(self):
        parent, lower = fixture()
        tree = _model_tree('double_zigzag',parent,4,{2:lower,1:lower},100,0)
        self.assertEqual(tree['status'],'partial')
        child = tree['legs'][0]['models'][0]
        self.assertTrue(all(x['status']=='unresolved' and
                            x['reason']=='insufficient_internal_resolution'
                            for x in child['legs']))
        self.assertFalse(child['fully_validated'])


if __name__=='__main__':
    unittest.main()
