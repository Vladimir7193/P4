"""Conservative ending-diagonal internals and terminal context; no trade rules."""
import copy
import unittest

from engine import Candle
from wave_analysis import (_ending_shapes, _internal_types, _model_tree,
                           _pattern, _levels, analyze, MAX_TREE_NODES)
from test_wave_analysis import points, STEP
from test_wave_tree import between


def fixture(sign=1):
    parent = points([sign*x for x in [100,130,115,140,128,145]], spacing=60)
    lower=[]
    for a,b in zip(parent,parent[1:]):
        chain=between(a,b,[a['p']+(b['p']-a['p'])*r for r in [0,.6,.3,1]])
        lower += chain if not lower else chain[1:]
    return parent,lower


def candle_fixture(sign=1):
    _,lower=fixture()
    values=[110-10*i/6 for i in range(6)]
    vertices=[p['p'] for p in lower]
    for a,b in zip(vertices,vertices[1:]):
        values += [a,(a+b)/2]
    values += [vertices[-1]]+[vertices[-1]-i for i in range(1,9)]
    return [Candle(i*STEP,sign*p,sign*p+.01,sign*p-.01,sign*p) for i,p in enumerate(values)]


class EndingDiagonalTests(unittest.TestCase):
    def test_contracting_outline_both_directions(self):
        for sign in (1,-1):
            p,_=fixture(sign)
            self.assertEqual(_ending_shapes(p)[0][0],'ending_diagonal')
        # Equal reactionary lengths and lack of overlap remain outside the
        # strict subset; expansion/truncation now have separate qualified tests.
        for values in ([100,130,115,140,125,145],
                       [100,130,115,140,132,145]):
            self.assertFalse(_ending_shapes(points(values)))
        for values, convention in (([100,120,110,140,115,150], 'expanding_ending_disputed_research_only'),
                                   ([100,130,115,140,128,139], 'truncation_extent_unspecified_research_only')):
            p = points(values)
            self.assertEqual(_ending_shapes(p)[0][0], 'ending_diagonal')
            tree = _model_tree('ending_diagonal', p, 4, {}, 100, 0)
            self.assertEqual(tree['source_convention'], convention)
            self.assertFalse(tree['direct_legs_supported'])
            self.assertFalse(tree['fully_validated'])

    def test_five_zigzags_required_not_silhouette_or_swing_count(self):
        for sign in (1,-1):
            parent,lower=fixture(sign)
            good=_model_tree('ending_diagonal',parent,4,{2:lower},100,0,
                             parent_type='impulse',parent_leg_index=4)
            self.assertTrue(good['direct_legs_supported'])
            self.assertTrue(good['parent_context']['position_supported'])
            self.assertEqual([x['models'][0]['type'] for x in good['legs']],['zigzag']*5)
            a,b=parent[:2]
            flat=between(a,b,[a['p']+(b['p']-a['p'])*r for r in [0,1/1.1,.05/1.1,1]])
            bad=_model_tree('ending_diagonal',parent,4,{2:flat+lower[4:]},100,0,
                            parent_type='impulse',parent_leg_index=4)
            self.assertEqual(bad['legs'][0]['observed_count'],3)
            self.assertEqual(bad['legs'][0]['status'],'not_supported')
            self.assertFalse(bad['direct_legs_supported'])

    def test_position_only_terminal_fifth_or_c(self):
        parent,lower=fixture()
        for kind,size in (('impulse',5),('zigzag',3),('flat',3),('expanded_flat',3),('running_flat',3)):
            for j in range(size):
                expected=j==size-1
                self.assertEqual('ending_diagonal' in _internal_types(kind,j),expected)
                tree=_model_tree('ending_diagonal',parent,4,{2:lower},100,0,
                                 parent_type=kind,parent_leg_index=j)
                self.assertEqual(tree['parent_context']['position_supported'],expected)
                if not expected:
                    self.assertEqual(tree['reason'],'ending_position_not_allowed')

    def test_no_root_parent_is_invented_and_no_full_validation(self):
        parent,lower=fixture()
        p=_pattern('ending_diagonal','ending',(3,)*5,False,parent,4,lower,100,0,{2:lower})
        self.assertTrue(p['evidence']['internal_models_supported'])
        self.assertEqual(p['status'],'structural_only')
        self.assertFalse(p['evidence']['parent_context_verified'])
        self.assertFalse(p['evidence']['elliott_fully_validated'])
        self.assertFalse(p['model_tree']['parent_context']['position_supported'])

    def test_nonterminal_complex_ancestor_blocks_local_c(self):
        parent,lower=fixture()
        tree=_model_tree('ending_diagonal',parent,4,{2:lower},100,0,
                         parent_type='zigzag',parent_leg_index=2,terminal_scope=False)
        self.assertEqual(tree['reason'],'ending_position_not_allowed')
        self.assertFalse(tree['parent_context']['terminal_ancestor_scope'])

    def test_nested_parent_c_links_actual_ending_model_not_geometry(self):
        diag,lower=fixture()
        # Embed the same contour in C; A/B are deliberately unresolved here.
        parent=points([70,110,100,145],spacing=300)
        a,b=parent[2:]
        child=between(a,b,[p['p'] for p in diag])
        finer=[]
        for x,y in zip(child,child[1:]):
            seq=between(x,y,[x['p']+(y['p']-x['p'])*r for r in [0,.6,.3,1]])
            finer += seq if not finer else seq[1:]
        tree=_model_tree('zigzag',parent,8,{4:child,2:finer},100,0)
        leg=tree['legs'][2]
        self.assertEqual(leg['status'],'supported_partial')
        ending=next(m for m in leg['models'] if m['type']=='ending_diagonal')
        self.assertTrue(ending['parent_context']['position_supported'])
        self.assertEqual(ending['degree'],'wing_4')

    def test_insufficient_resolution_future_and_other_segment_not_evidence(self):
        parent,lower=fixture()
        for data,cutoff in ((lower,99),([dict(x,segment=1) for x in lower],100),(parent,100)):
            tree=_model_tree('ending_diagonal',parent,4,{2:data},cutoff,0)
            self.assertFalse(tree['direct_legs_supported'])
            self.assertTrue(all(x['status']=='unresolved' for x in tree['legs']))
        tree=_model_tree('ending_diagonal',parent,1,{},100,0)
        self.assertEqual(tree['reason'],'no_finer_pivot_scale')

    def test_real_candles_publish_only_structurally_supported_root(self):
        for sign in (1,-1):
            result=analyze(candle_fixture(sign),STEP)
            found=[p for p in result['patterns'] if p['type']=='ending_diagonal']
            self.assertTrue(found)
            for p in found:
                self.assertTrue(p['evidence']['internal_models_supported'])
                self.assertEqual(p['status'],'structural_only')
                self.assertFalse(p['evidence']['parent_context_verified'])
                levels=_levels(p)
                self.assertEqual([x['kind'] for x in levels],['invalidation','boundary','boundary'])
                self.assertTrue(all(x['source_points'] and x['formula'] for x in levels))

    def test_replay_publication_frozen_and_no_backdating(self):
        data=candle_fixture()
        result=analyze(data,STEP)
        p=next(x for x in result['patterns'] if x['type']=='ending_diagonal')
        n=p['confirmed_at']//STEP
        self.assertNotIn(p['id'],[x['id'] for x in analyze(data[:n-1],STEP)['patterns']])
        first=next(x for x in analyze(data[:n],STEP)['patterns'] if x['id']==p['id'])
        for key in ('points','evidence','model_tree','confirmed_at'):
            self.assertEqual(first[key],p[key])

    def test_no_mutation_tree_bound_and_geometry_stays_unresolved(self):
        parent,lower=fixture()
        before=copy.deepcopy((parent,lower))
        a=_model_tree('ending_diagonal',parent,4,{2:lower},100,0)
        self.assertEqual(a,_model_tree('ending_diagonal',parent,4,{2:lower},100,0))
        self.assertEqual((parent,lower),before)
        small=_model_tree('ending_diagonal',parent,4,{2:lower},100,0,budget=[1])
        self.assertEqual(small['reason'],'tree_node_budget')
        geometry=_model_tree('diagonal',parent,4,{2:lower},100,0)
        self.assertEqual(geometry['reason'],'geometry_only_model_not_implemented')


if __name__=='__main__':
    unittest.main()
