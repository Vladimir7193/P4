"""P2 finite supported grammar: sources, counterexamples and publication cutoff."""
import copy
import json
import unittest
from unittest.mock import patch

from engine import Candle
from wave_analysis import (_ending_shapes, _internal_types, _levels, _model_tree,
                           _pattern, _shapes, analyze, MAX_LEVELS)
from wave_grammar import (COMBINATIONS, TRIANGLES, combination_shapes,
                          constituent_assignment, diagonal_boundary, triangle_shapes)
from test_wave_analysis import points, STEP
from test_wave_tree import between


PROFILES = {
    'zigzag': [0, .6, .3, 1],
    'flat': [0, 1/1.1, .05/1.1, 1],
    'impulse': [0, .3, .15, .65, .4, 1],
    'double_zigzag': [0, .25, .10, 1],
    'triangle': [0, 40/26, 10/26, 32/26, 18/26, 1],
}


def sampled(parent, types):
    out = []
    for a, b, kind in zip(parent, parent[1:], types):
        seq = between(a, b, [a['p']+(b['p']-a['p'])*r for r in PROFILES[kind]])
        out += seq if not out else seq[1:]
    return out


def fake_legs(options):
    return [{'status': 'supported_partial',
             'models': [{'type': t, 'status': 'partial'} for t in opts]}
            for opts in options]


def tree(kind, parent, lower, **kwargs):
    return _model_tree(kind, parent, 4, {2: lower}, 100, 0, **kwargs)


def candle_fixture(kind='double_three', sign=1):
    """Reusable closed-candle UI fixture, real analyze() without mocked evidence.

    New family names: double_three, triple_three, barrier_triangle,
    expanding_triangle. Also triangle, running_triangle, expanding_ending,
    truncated_ending. Root diagonals/triangles deliberately stay structural_only.
    """
    cases = {
        'double_three': ([100,120,101,122], ['flat','zigzag','zigzag']),
        'triple_three': ([100,120,101,122,104,125], ['flat','zigzag','flat','zigzag','zigzag']),
        'triangle': ([100,140,110,132,118,126], ['zigzag']*5),
        'running_triangle': ([100,140,95,132,110,126], ['zigzag']*5),
        'barrier_triangle': ([100,140,110,140,118,126], ['zigzag']*5),
        'expanding_triangle': ([100,120,90,130,80,140], ['zigzag']*5),
        'expanding_ending': ([100,120,110,140,115,155], ['zigzag']*5),
        'truncated_ending': ([100,130,115,140,128,139], ['zigzag']*5),
    }
    vertices, types = cases[kind]
    lower = sampled(points(vertices,spacing=60),types)
    values = [110-10*i/6 for i in range(6)]
    for a,b in zip(lower,lower[1:]):
        values += [a['p'],(a['p']+b['p'])/2]
    values += [lower[-1]['p']]+[lower[-1]['p']-i for i in range(1,9)]
    return [Candle(i*STEP,sign*v,sign*v+.01,sign*v-.01,sign*v)
            for i,v in enumerate(values)]


class CombinationGrammarTests(unittest.TestCase):
    def test_double_and_triple_assign_whole_components_both_directions(self):
        for kind, values, types in (
                ('double_three', [100,120,101,122], ['flat','zigzag','zigzag']),
                ('triple_three', [100,120,101,122,104,125],
                 ['flat','zigzag','flat','zigzag','zigzag'])):
            for sign in (1, -1):
                parent = points([sign*x for x in values], spacing=60)
                lower = sampled(parent, types)
                result = tree(kind, parent, lower)
                self.assertTrue(result['direct_legs_supported'])
                self.assertEqual(result['constituent_assignment']['selected_types'], types)
                self.assertFalse(result['fully_validated'])
                self.assertEqual(combination_shapes(parent)[0][0], kind)
                p = _pattern(kind, kind, (), False, parent, 4, lower, 100, 0, {2:lower})
                self.assertEqual(p['status'], 'candidate')
                self.assertTrue(p['evidence']['count_verified'])
                self.assertFalse(p['evidence']['elliott_fully_validated'])
                self.assertEqual(len(p['points']), len(values))

    def test_repeated_actionary_zigzags_are_not_a_sideways_combination(self):
        parent = points([100,120,110,140], spacing=60)
        result = tree('double_three', parent, sampled(parent, ['zigzag']*3))
        self.assertEqual(result['status'], 'not_supported')
        self.assertEqual(result['reason'], 'whole_constituent_constraint')
        self.assertFalse(result['direct_legs_supported'])
        # The same measured constituents do support a different family.
        self.assertTrue(tree('double_zigzag', parent, sampled(parent, ['zigzag']*3))['direct_legs_supported'])

    def test_search_selects_viable_whole_assignment_not_first_local_option(self):
        result = constituent_assignment('double_three', fake_legs([
            ['zigzag','flat'], ['zigzag'], ['zigzag']]))
        self.assertEqual(result['selected_types'], ['flat','zigzag','zigzag'])
        bad = constituent_assignment('double_three', fake_legs([
            ['zigzag'], ['impulse'], ['flat']]))
        self.assertEqual(bad['status'], 'not_supported')

    def test_only_final_actionary_component_may_be_triangle(self):
        for kind, size in (('double_three',3), ('triple_three',5)):
            for j in range(0,size,2):
                self.assertEqual(bool(set(_internal_types(kind,j)) & set(TRIANGLES)), j==size-1)
                opts = [['flat'] if k%2==0 else ['zigzag'] for k in range(size)]
                opts[j] = ['triangle']
                result = constituent_assignment(kind, fake_legs(opts))
                self.assertEqual(result['status']=='supported_partial', j==size-1)

    def test_final_actionary_triangle_is_supported_recursive_component(self):
        for kind,values,types in (
                ('double_three',[100,120,101,125],['flat','zigzag','triangle']),
                ('triple_three',[100,120,101,125,105,130],
                 ['flat','zigzag','flat','zigzag','triangle'])):
            parent = points(values,spacing=600)
            lower = sampled(parent,types)
            last = [p for p in lower if p['i']>=parent[-2]['i']]
            finer = sampled(last,['zigzag']*5)
            result = _model_tree(kind,parent,8,{4:lower,2:finer},100,0)
            self.assertTrue(result['direct_legs_supported'])
            self.assertEqual(result['constituent_assignment']['selected_types'][-1],'triangle')
            model = next(m for m in result['legs'][-1]['models'] if m['type']=='triangle')
            self.assertTrue(model['parent_context']['position_supported'])
            self.assertTrue(model['direct_legs_supported'])

    def test_assignment_budget_unknown_is_not_constraint_failure(self):
        # Deliberately nonviable choices exhaust a finite cross-product. No
        # unvisited assignment may be asserted to have failed the constraint.
        options = [[f'unimplemented_{i}' for i in range(4)] for _ in range(5)]
        result = constituent_assignment('triple_three',fake_legs(options))
        self.assertEqual(result['status'],'unresolved')
        self.assertEqual(result['reason'],'constituent_assignment_budget')

    def test_insufficient_unconfirmed_other_segment_and_budget_are_unresolved(self):
        parent = points([100,120,101,122], spacing=60)
        lower = sampled(parent, ['flat','zigzag','zigzag'])
        for bad in ([], lower[1:], [dict(p,confirmed_at=101) for p in lower],
                    [dict(p,segment=1) for p in lower]):
            result = tree('double_three', parent, bad)
            self.assertFalse(result['direct_legs_supported'])
            self.assertNotEqual(result['status'], 'not_supported')
        result = tree('double_three',parent,lower,budget=[1])
        self.assertEqual(result['reason'],'tree_node_budget')
        legs = fake_legs([['flat'],['zigzag'],['zigzag']])
        legs[0]['status'] = 'not_supported'
        legs[1]['status'] = 'unresolved'
        self.assertEqual(constituent_assignment('double_three', legs)['status'], 'not_supported')

    def test_combination_can_be_wave_two_without_authorizing_whole_triangle(self):
        self.assertIn('double_three', _internal_types('impulse',1))
        self.assertNotIn('triangle', _internal_types('impulse',1))
        parent = points([100,150,125,190,155,210], spacing=600)
        a,b = parent[1:3]
        macro = between(a,b,[a['p']+(b['p']-a['p'])*r/1.1 for r in [0,1,.05,1.1]])
        lower = sampled(macro,['flat','zigzag','zigzag'])
        result = _model_tree('impulse',parent,8,{4:macro,2:lower},100,0)
        model = next(m for m in result['legs'][1]['models'] if m['type']=='double_three')
        self.assertTrue(model['direct_legs_supported'])


class TriangleGrammarTests(unittest.TestCase):
    cases = {
        'triangle': [100,140,110,132,118,126],
        'running': [100,140,95,132,110,126],
        'barrier_triangle': [100,140,110,140,118,126],
        'lower_barrier': [100,140,110,132,110,126],
        'expanding_triangle': [100,120,90,130,80,140],
    }

    def test_all_outline_variants_supported_zigzags_and_unknown_root_position(self):
        for name, values in self.cases.items():
            kind = 'triangle' if name in ('triangle','running') else 'barrier_triangle' if name=='lower_barrier' else name
            for sign in (1,-1):
                parent = points([sign*x for x in values],spacing=60)
                self.assertEqual(triangle_shapes(parent)[0][0],kind)
                lower = sampled(parent,['zigzag']*5)
                result = tree(kind,parent,lower,parent_type='impulse',parent_leg_index=3)
                self.assertTrue(result['direct_legs_supported'])
                self.assertTrue(result['parent_context']['position_supported'])
                root = _pattern(kind,name,(3,)*5,False,parent,4,lower,100,0,{2:lower})
                self.assertEqual(root['status'],'structural_only')
                self.assertFalse(root['model_tree']['parent_context']['position_supported'])
                self.assertEqual(root['evidence']['running_beyond_origin'],name=='running' or name=='expanding_triangle')

    def test_similar_contours_are_not_triangle_proof(self):
        for values in ([100,140,110,145,118,126], [100,140,110,132,108,126],
                       [100,120,90,130,95,140], [100,140,70,90,80,85]):
            self.assertFalse(triangle_shapes(points(values)))
        parent = points(self.cases['triangle'],spacing=60)
        lower = sampled(parent,['impulse']*5)
        result = tree('triangle',parent,lower)
        self.assertFalse(result['direct_legs_supported'])
        self.assertEqual(result['status'],'partial')
        self.assertTrue(all('impulse' not in leg['allowed_types'] for leg in result['legs']))

    def test_triangle_position_matrix_includes_final_x_only(self):
        parent = points(self.cases['triangle'],spacing=60)
        lower = sampled(parent,['zigzag']*5)
        for parent_kind,size,allowed in (
                ('impulse',5,{3}), ('zigzag',3,{1}), ('flat',3,{1}),
                ('double_zigzag',3,{1}), ('triple_zigzag',5,{3}),
                ('double_three',3,{1,2}), ('triple_three',5,{3,4}), ('triangle',5,{4})):
            for j in range(size):
                result = tree('triangle',parent,lower,parent_type=parent_kind,parent_leg_index=j)
                self.assertEqual(result['parent_context']['position_supported'],j in allowed)
                self.assertEqual('triangle' in _internal_types(parent_kind,j),j in allowed)
                if j not in allowed:
                    self.assertEqual(result['reason'],'triangle_position_not_allowed')

    def test_final_x_triangle_is_actual_recursive_model_not_only_type_table(self):
        for kind, values, xindex in (
                ('double_zigzag',[100,130,110,160],1),
                ('triple_zigzag',[100,130,110,160,135,190],3),
                ('double_three',[100,130,101,135],1)):
            parent = points(values,spacing=600)
            types = ['zigzag']*(len(values)-1)
            if kind=='double_three': types[0]='flat'
            types[xindex]='triangle'
            lower = sampled(parent,types)
            a,b = parent[xindex:xindex+2]
            tri = [p for p in lower if a['i']<=p['i']<=b['i']]
            finer = sampled(tri,['zigzag']*5)
            result = _model_tree(kind,parent,8,{4:lower,2:finer},100,0)
            model = next(m for m in result['legs'][xindex]['models'] if m['type']=='triangle')
            self.assertTrue(model['direct_legs_supported'])
            self.assertTrue(result['direct_legs_supported'])
        parent = points([100,130,110,160,135,190],spacing=600)
        lower = sampled(parent,['zigzag','triangle','zigzag','zigzag','zigzag'])
        result = _model_tree('triple_zigzag',parent,8,{4:lower},100,0)
        self.assertNotIn('triangle',[m['type'] for m in result['legs'][1]['models']])
        self.assertFalse(result['direct_legs_supported'])

    def test_one_multiple_zigzag_leg_not_restricted_to_usual_c(self):
        parent = points(self.cases['triangle'],spacing=600)
        for j in (0,1,2,3,4):
            types = ['zigzag']*5
            types[j]='double_zigzag'
            lower = sampled(parent,types)
            a,b = parent[j:j+2]
            complex_leg = [p for p in lower if a['i']<=p['i']<=b['i']]
            finer = sampled(complex_leg,['zigzag']*3)
            result = _model_tree('triangle',parent,8,{4:lower,2:finer},100,0)
            self.assertTrue(result['direct_legs_supported'])
            self.assertEqual(result['constituent_assignment']['selected_types'][j],'double_zigzag')
            unknown = _model_tree('triangle',parent,8,{4:lower},100,0)
            self.assertFalse(unknown['direct_legs_supported'])
            self.assertNotEqual(unknown['status'],'not_supported')

    def test_nested_e_triangle_and_conservative_one_complex_leg_cap(self):
        parent = points(self.cases['triangle'],spacing=600)
        lower = sampled(parent,['zigzag']*4+['triangle'])
        tri = [p for p in lower if p['i']>=parent[4]['i']]
        result = _model_tree('triangle',parent,8,{4:lower,2:sampled(tri,['zigzag']*5)},100,0)
        self.assertTrue(result['direct_legs_supported'])
        self.assertEqual(result['constituent_assignment']['selected_types'][-1],'triangle')
        for choices in ([['double_zigzag'],['zigzag'],['triple_zigzag'],['zigzag'],['zigzag']],
                        [['triangle']]+[['zigzag']]*4):
            self.assertEqual(constituent_assignment('triangle',fake_legs(choices))['status'],'not_supported')

    def test_missing_future_wrong_segment_detail_stays_unresolved(self):
        for kind in TRIANGLES:
            parent = points(self.cases[kind],spacing=60)
            lower = sampled(parent,['zigzag']*5)
            for bad in ([],lower[1:],[dict(p,confirmed_at=101) for p in lower],
                        [dict(p,segment=1) for p in lower]):
                result = tree(kind,parent,bad)
                self.assertFalse(result['direct_legs_supported'])
                self.assertNotEqual(result['status'],'not_supported')


class DiagonalBoundariesTests(unittest.TestCase):
    def test_unvisited_leading_scheme_is_unknown_not_failed(self):
        from test_wave_leading_53535 import fixture
        parent,lower = fixture()
        result = _model_tree('leading_diagonal',parent,4,{2:lower},100,0,budget=[4])
        self.assertEqual(result['status'],'unresolved')
        self.assertEqual(result['reason'],'tree_node_budget')
        self.assertEqual([x['status'] for x in result['subdivision_trials']],
                         ['not_supported','unresolved'])
        self.assertEqual(result['subdivision_trials'][1]['subdivision'],'5-3-5-3-5')
        full = _model_tree('leading_diagonal',parent,4,{2:lower},100,0)
        self.assertTrue(full['direct_legs_supported'])
        self.assertEqual(full['diagonal_subdivision'],'5-3-5-3-5')

    def test_unvisited_child_shape_is_unknown_despite_failed_tried_model(self):
        parent = points([100,150,125,190,155,210],spacing=600)
        correction = sampled(parent[1:3],['zigzag'])
        a,b = correction[:2]
        bad_a = between(a,b,[a['p']+(b['p']-a['p'])*r for r in [0,.5,.25,.6,.55,1]])
        reaction = sampled(correction[1:3],['zigzag'])
        events = {4:correction,2:bad_a+reaction[1:]}
        result = _model_tree('impulse',parent,8,events,100,0,budget=[3])
        leg = result['legs'][1]
        self.assertTrue(leg['models'])
        self.assertEqual(leg['models'][0]['type'],'zigzag')
        self.assertEqual(leg['models'][0]['status'],'not_supported')
        self.assertEqual(leg['status'],'unresolved')
        self.assertEqual(leg['reason'],'tree_node_budget')
        self.assertFalse(result['direct_legs_supported'])

    def test_expanding_ending_supported_internals_negative_and_position(self):
        for sign in (1,-1):
            parent = points([sign*x for x in [100,120,110,140,115,155]],spacing=60)
            lower = sampled(parent,['zigzag']*5)
            result = tree('ending_diagonal',parent,lower,parent_type='zigzag',parent_leg_index=2)
            self.assertTrue(result['direct_legs_supported'])
            self.assertEqual(result['source_convention'],'expanding_ending_disputed_research_only')
            self.assertFalse(result['fully_validated'])
            wrong = tree('ending_diagonal',parent,lower,parent_type='zigzag',parent_leg_index=0)
            self.assertEqual(wrong['reason'],'ending_position_not_allowed')
            no_detail = tree('ending_diagonal',parent,[])
            self.assertFalse(no_detail['direct_legs_supported'])
            flat = sampled(parent,['flat']+['zigzag']*4)
            self.assertFalse(tree('ending_diagonal',parent,flat)['direct_legs_supported'])
        self.assertFalse(_ending_shapes(points([100,130,120,140,125,160])))  # third strictly shortest

    def test_truncation_and_equal_terminal_are_measured_not_slimness_claims(self):
        for end in (139,140):
            for sign in (1,-1):
                parent = points([sign*x for x in [100,130,115,140,128,end]],spacing=60)
                lower = sampled(parent,['zigzag']*5)
                result = tree('ending_diagonal',parent,lower,parent_type='impulse',parent_leg_index=4)
                self.assertTrue(result['direct_legs_supported'])
                self.assertTrue(result['diagonal_boundary']['truncated_fifth'])
                self.assertEqual(result['qualification_status'],'unresolved')
                self.assertEqual(result['qualification_reason'],'source_truncation_slimness_has_no_numeric_limit')
                self.assertFalse(result['fully_validated'])
                self.assertFalse(tree('ending_diagonal',parent,[])['direct_legs_supported'])
        # Full retrace and nonoverlap still fail, regardless of ending label.
        for values in ([100,130,100,140,128,139],[100,130,115,140,132,139]):
            self.assertFalse(_ending_shapes(points(values)))

    def test_truncated_ending_c_does_not_resolve_unknown_source_qualification(self):
        parent = points([70,110,100,139],spacing=600)
        child = between(parent[2],parent[3],[100,130,115,140,128,139])
        lower = sampled(child,['zigzag']*5)
        result = _model_tree('zigzag',parent,8,{4:child,2:lower},100,0)
        self.assertFalse(any(m['type']=='ending_diagonal' for m in result['legs'][2]['models']))
        self.assertEqual(result['legs'][2]['status'],'unresolved')

    def test_line13_endpoint_is_not_brief_throwover_or_reversal_confirmation(self):
        for end,relation in ((145,'short_of'),(150,'touch'),(151,'beyond')):
            for sign in (1,-1):
                parent = points([sign*x for x in [100,130,115,140,128,end]],spacing=60)
                boundary = diagonal_boundary(parent)
                self.assertTrue(_ending_shapes(parent))
                self.assertEqual(boundary['endpoint_vs_line13'],relation)
                self.assertTrue(boundary['not_reversal_confirmation'])
                self.assertFalse(boundary['throwover_confirmation'])
                self.assertFalse(boundary['truncated_fifth'])
        self.assertIsNone(diagonal_boundary([]))

    def test_impulse_third_tie_is_allowed_strict_shortest_is_not(self):
        for sign in (1,-1):
            for values in ([100,120,110,130,125,155],  # 1=3<5
                           [100,130,110,135,132,157]): # 3=5<1
                self.assertIn('impulse',[x[0] for x in _shapes(points([sign*v for v in values]))])
            self.assertNotIn('impulse',[x[0] for x in _shapes(points([sign*v for v in [100,130,110,135,132,160]]))])
        # This tie policy does not relax strict diagonal subset geometry.
        self.assertFalse(_ending_shapes(points([100,120,110,130,115,150])))


class PublicationAndRankingTests(unittest.TestCase):
    def test_new_triangle_variants_real_candles_prefix_and_frozen_evidence(self):
        from test_wave_analysis import path
        for kind, values in (('barrier_triangle',[100,140,110,140,118,126]),
                             ('expanding_triangle',[100,120,90,130,80,140]),
                             ('triangle',[100,140,95,132,110,126])):
            data = path([110]+values+[values[-1]-5],spacing=5)
            result = analyze(data,STEP)
            found = [p for p in result['patterns'] if p['type']==kind]
            self.assertTrue(found,kind)
            p = found[0]
            n = p['confirmed_at']//STEP
            self.assertNotIn(p['id'],[q['id'] for q in analyze(data[:n-1],STEP)['patterns']])
            first = next(q for q in analyze(data[:n],STEP)['patterns'] if q['id']==p['id'])
            for key in ('model_tree','evidence','points','confirmed_at'):
                self.assertEqual(first[key],p[key])

    def test_ranking_precedes_level_cap_and_keeps_older_supported_main(self):
        from test_wave_complex import candle_fixture
        data = candle_fixture(True)
        # A genuinely supported old correction plus newer unsupported outlines.
        # Use a two-level test cap to exercise the production cap algorithm;
        # run real replay, ranking and levels, mock only publication support.
        import wave_analysis
        original = wave_analysis._pattern
        first_supported = []
        def constructor(*args,**kwargs):
            p = original(*args,**kwargs)
            if p['evidence']['internal_models_supported'] and not first_supported:
                first_supported.append(p['id'])
            if first_supported and p['id']!=first_supported[0]:
                p['evidence']['internal_models_supported']=False
                p['status']='structural_only'
            return p
        with patch('wave_analysis._pattern',side_effect=constructor), patch('wave_analysis.MAX_LEVELS',2):
            result = analyze(data,STEP)
        main = result['summary']['main_candidate_id']
        self.assertEqual(main,result['ranking']['ordered_ids'][0])
        self.assertEqual(main,first_supported[0])
        self.assertTrue(result['levels'])
        self.assertTrue(all(level['pattern_id']==main for level in result['levels']))
        self.assertEqual(len(result['levels']),2)

    def test_new_family_candle_fixtures_publish_supported_constituents_before_cutoff(self):
        for fixture_kind, published_kind in (
                ('double_three','double_three'), ('triple_three','triple_three'),
                ('barrier_triangle','barrier_triangle'), ('expanding_triangle','expanding_triangle'),
                ('running_triangle','triangle'), ('expanding_ending','ending_diagonal'),
                ('truncated_ending','ending_diagonal')):
            for sign in (1,-1):
                data = candle_fixture(fixture_kind,sign)
                found = [p for p in analyze(data,STEP)['patterns'] if p['type']==published_kind
                         and p['evidence']['internal_models_supported']]
                self.assertTrue(found,(fixture_kind,sign))
                p = found[-1]
                n = p['confirmed_at']//STEP
                self.assertNotIn(p['id'],[q['id'] for q in analyze(data[:n-1],STEP)['patterns']])
                first = next(q for q in analyze(data[:n],STEP)['patterns'] if q['id']==p['id'])
                self.assertEqual(first['model_tree'],p['model_tree'])
                self.assertEqual(first['evidence'],p['evidence'])

    def test_no_mutation_determinism_finite_json(self):
        from test_wave_complex import candle_fixture
        data = candle_fixture(True)
        saved = copy.deepcopy(data)
        result = analyze(data,STEP)
        self.assertEqual(result,analyze(data,STEP))
        self.assertEqual(data,saved)
        self.assertLessEqual(len(result['levels']),MAX_LEVELS)
        json.dumps(result,allow_nan=False)


if __name__=='__main__':
    unittest.main()
