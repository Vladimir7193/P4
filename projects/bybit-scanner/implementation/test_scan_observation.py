"""Pure offline observational contracts; no server/network/process startup."""
import unittest
from types import SimpleNamespace as Bar
from scan_observation import ScanObservation

class ObservationTests(unittest.TestCase):
    def setUp(self): self.o=ScanObservation(capacity=3,attempt_capacity=2)
    def reg(self,t,rule=1):
        return self.o.register('X',[Bar(t=x) for x in range(0,t+1,15000)],{'r':rule},0,'run',t+18000)
    def test_duplicate_scope_and_attempts_are_not_expected_duplicates(self):
        k=self.reg(0); self.o.mark(k,'started',18000); self.o.mark(k,'computed',18000,positive=True)
        self.reg(0); self.o.mark(k,'started',18000)
        self.assertEqual(self.o.totals['expected_observed'],1)
        self.assertEqual(self.o.rows[k]['attempts'],2)
    def test_supersession_and_bounded_retention(self):
        self.reg(0); self.reg(60000)
        self.assertEqual(len(self.o.rows),3)
        self.assertEqual(self.o.totals['evicted_records'],1)
        self.assertEqual(self.o.totals['unretained_new_prefixes'],1)
    def test_first_observation_never_invents_historical_expected(self):
        self.reg(90000); self.assertEqual(len(self.o.rows),1)
    def test_reset_and_rule_hash_separate_identity(self):
        a=self.reg(0); self.o.reset('X'); b=self.reg(0); c=self.reg(0,2)
        self.assertNotEqual(a,b); self.assertNotEqual(b,c)
        self.assertEqual(self.o.rows[a]['outcome'],'generation_ended')
    def test_error_cancelled_outcomes_and_unmatched_eviction(self):
        k=self.reg(0); self.o.mark(k,'error',18000); self.assertEqual(self.o.rows[k]['outcome'],'error')
        self.o.mark(k,'cancelled',18000); self.assertEqual(self.o.rows[k]['outcome'],'cancelled')
        self.o.mark(('unknown',),'computed',18000); self.assertEqual(self.o.totals['unmatched_updates'],1)
    def test_actionability_uses_closed_posttrigger_bars_and_null_unknown(self):
        d=dict(symbol='X',setup_id='a',time=15000,direction='long',stop=90,target=110)
        bars=[Bar(t=0,c=100,l=80,h=120),Bar(t=15000,c=95,l=89,h=101),Bar(t=30000,c=100,l=80,h=120)]
        self.o.actionability(d,bars,31000); a=self.o.attempts[-1]
        self.assertTrue(a['stop_traversed_in_observed_closed_bars'])
        self.assertIsNone(a['target_traversed_in_observed_closed_bars'])
        self.assertEqual(a['observed_post_trigger_bars'],1)
        self.assertEqual(a['latest_closed_reference'],95)
        self.assertEqual(a['trigger_age_ms'],16000)
    def test_short_and_attempt_retention(self):
        d=dict(symbol='X',setup_id='a',time=0,direction='short',stop=110,target=90)
        for _ in range(3): self.o.actionability(d,[Bar(t=0,c=100,l=89,h=111)],18000)
        self.assertEqual(len(self.o.attempts),2);self.assertEqual(self.o.totals['actionability_evictions'],1)
        self.assertTrue(self.o.attempts[-1]['target_traversed_in_observed_closed_bars'])
    def test_snapshot_detached_serializable(self):
        import json
        self.reg(0); report=self.o.snapshot(); json.dumps(report)
        self.assertNotIn('scheduled_monotonic',report['rows'][0])

if __name__=='__main__': unittest.main()
