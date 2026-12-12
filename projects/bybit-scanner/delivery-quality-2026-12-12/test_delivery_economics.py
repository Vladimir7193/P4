"""Formula/control tests only; these do not estimate market quality."""
import unittest
from probe_delivery_economics import economics, path_after_trigger

class FormulaTests(unittest.TestCase):
    def event(self,direction='long'):
        return dict(time=60000,entry=100,stop=99.9 if direction=='long' else 100.1,
                    target=100.15 if direction=='long' else 99.85,direction=direction)

    def test_zero_cost_at_gross_threshold_both_directions(self):
        for d in ('long','short'):
            self.assertAlmostEqual(economics(self.event(d),100,0)['net_rr'],1.5)

    def test_cost_only_crosses_gross_threshold_without_price_move(self):
        for d in ('long','short'):
            r=economics(self.event(d),100,5)
            self.assertAlmostEqual(r['gross_rr'],1.5)
            self.assertLess(r['net_rr'],.26)
            self.assertGreater(r['net_rr'],.24)

    def test_costs_monotonically_reduce_rr(self):
        for d in ('long','short'):
            rs=[economics(self.event(d),100,b)['net_rr'] for b in (0,5,10)]
            self.assertTrue(rs[0]>rs[1]>rs[2])

    def test_adverse_price_move_reduces_rr_both_directions(self):
        self.assertLess(economics(self.event(),100.01,0)['net_rr'],1.5)
        self.assertLess(economics(self.event('short'),99.99,0)['net_rr'],1.5)

    def test_paths_are_complete_and_do_not_reach_boundaries(self):
        for d in ('long','short'):
            e=self.event(d)
            trigger=dict(t=45000,o=100,h=100,l=100,c=100)
            for delay in (15000,60000,90000,90001):
                rows,fill=path_after_trigger(e,trigger,delay,.75)
                self.assertEqual([r['t'] for r in rows],list(range(45000,60000+(delay//15000)*15000,15000)))
                self.assertEqual(rows[-1]['c'],fill)
                self.assertTrue(min(e['stop'],e['target'])<fill<max(e['stop'],e['target']))

if __name__=='__main__': unittest.main(verbosity=2)
