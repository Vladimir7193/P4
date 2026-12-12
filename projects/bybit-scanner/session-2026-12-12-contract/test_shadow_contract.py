import unittest
from shadow_contract import Revision as R,select,fingerprint,audit_dependency_horizon as audit

class ContractTests(unittest.TestCase):
    def row(self,tf=15,o=0,u=18,seq=1,h='old',g='g1',s='X'):
        return R(s,tf,o,u,seq,g,h)
    def pick(self,rows,t=15,d=18,g='g1'):
        return select(rows,symbol='X',generation=g,event_cutoff=t,knowledge_cutoff=d)
    def test_grace_is_not_lookahead(self):
        # Trigger closes at15; usable at18. Requiring usable<=15 loses it.
        self.assertEqual(self.pick([self.row()]),(self.row(),))
    def test_newer_setup_excluded_by_event_cutoff(self):
        a=self.row(); b=self.row(tf=60,o=0,u=61,seq=2)
        self.assertEqual(self.pick([a,b],d=61),(a,))
        self.assertEqual(self.pick([a,b],t=61,d=61),(a,b))
    def test_late_correction_does_not_rewrite_frozen_decision(self):
        a=self.row(); b=self.row(u=25,seq=2,h='corrected')
        frozen=self.pick([a,b]); self.assertEqual(frozen,(a,))
        self.assertEqual(self.pick([a,b],d=25),(b,)); self.assertEqual(frozen,(a,))
    def test_same_timestamp_revision_order(self):
        a=self.row(); b=self.row(seq=2,h='new')
        self.assertEqual(self.pick([b,a]),(b,))
    def test_cross_generation_and_symbol_isolation(self):
        a=self.row(); b=self.row(g='g2',h='other');c=self.row(s='Y')
        self.assertEqual(self.pick([b,c,a]),(a,))
    def test_missing_ledger_yields_no_coverage_claim(self):
        self.assertEqual(self.pick([]),())
        self.assertEqual(audit(trigger_close=15,decision_at=18,max_input_close=None,max_input_usable_at=None)['event_time_ok'],None)
    def test_conflicting_sequence_rejected(self):
        with self.assertRaises(ValueError): self.pick([self.row(),self.row(h='conflict')])
    def test_unclosed_input_rejected(self):
        with self.assertRaises(ValueError): self.pick([self.row(u=14)])
    def test_future_decision_rejected(self):
        with self.assertRaises(ValueError): self.pick([],t=20,d=18)
    def test_unknown_usable_at_not_inferred_from_close(self):
        self.assertIsNone(audit(trigger_close=15,decision_at=18,max_input_close=15,max_input_usable_at=None)['event_time_ok'])
    def test_mixed_boundary_witness(self):
        r=audit(trigger_close=45345000,decision_at=45360000,max_input_close=45360000,max_input_usable_at=45360000)
        self.assertFalse(r['event_time_ok']);self.assertTrue(r['decision_time_ok'])
    def test_future_usable_input_fails_both(self):
        r=audit(trigger_close=15,decision_at=18,max_input_close=15,max_input_usable_at=20)
        self.assertFalse(r['event_time_ok']);self.assertFalse(r['decision_time_ok'])
    def test_order_invariance_and_content_identity(self):
        a=self.row();b=self.row(o=-15,u=3,seq=0)
        self.assertEqual(fingerprint(self.pick([a,b])),fingerprint(self.pick([b,a])))
        self.assertNotEqual(fingerprint([a]),fingerprint([self.row(h='changed')]))
    def test_known_event_violation_survives_unknown_availability(self):
        r=audit(trigger_close=15,decision_at=30,max_input_close=30,max_input_usable_at=None)
        self.assertFalse(r['event_time_ok']);self.assertIsNone(r['decision_time_ok'])
    def test_all_exact_cutoff_boundaries_inclusive(self):
        self.assertEqual(self.pick([self.row(u=15)],d=15),(self.row(u=15),))

if __name__=='__main__': unittest.main(verbosity=2)
