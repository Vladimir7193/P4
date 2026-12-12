"""Synthetic unit/conformance controls. No market/profit claims."""
import copy,hashlib,json,math,tempfile,unittest
from pathlib import Path
from capture_public import Ledger
from replay_public import BBO,canonical,digest,executable_rr,load,reference_inputs

class EconomicsTests(unittest.TestCase):
    def event(self,d='long'):return dict(direction=d,entry=100,stop=99 if d=='long' else 101,target=102 if d=='long' else 98)
    def test_zero_cost_long_ask(self):
        x=executable_rr(self.event(),99.9,100);self.assertEqual(x['side'],'ask');self.assertEqual(x['net_rr'],2)
    def test_zero_cost_short_bid(self):
        x=executable_rr(self.event('short'),100,100.1);self.assertEqual(x['side'],'bid');self.assertEqual(x['net_rr'],2)
    def test_spread_not_midprice_both_sides(self):
        for d,b,a in [('long',100,100.2),('short',99.8,100)]:self.assertLess(executable_rr(self.event(d),b,a)['net_rr'],2)
    def test_independent_fee_notional_arithmetic(self):
        x=executable_rr(self.event(),99.9,100,entry_fee_bps=2,exit_fee_bps=5)
        self.assertAlmostEqual(x['net_risk'],1+.02+.0495);self.assertAlmostEqual(x['net_reward'],2-.02-.051)
    def test_short_fee_notional_arithmetic(self):
        x=executable_rr(self.event('short'),100,100.1,entry_fee_bps=2,exit_fee_bps=5)
        self.assertAlmostEqual(x['net_risk'],1+.02+.0505);self.assertAlmostEqual(x['net_reward'],2-.02-.049)
    def test_adverse_slippage_each_leg(self):
        for d in ('long','short'):
            x=executable_rr(self.event(d),100,100,slippage_bps=2)
            self.assertLess(x['net_rr'],2)
            self.assertAlmostEqual(x['fill'],100.02 if d=='long' else 99.98)
            self.assertAlmostEqual(x['target_exit'],102*.9998 if d=='long' else 98*1.0002)
    def test_near_threshold_cost_veto(self):
        e=dict(direction='long',stop=99.9,target=100.15)
        self.assertEqual(executable_rr(e,100,100,entry_fee_bps=5,exit_fee_bps=5)['state'],'rejected')
    def test_invalid_nonfinite_and_missing(self):
        for val in (None,float('inf'),float('nan'),-1,0):self.assertEqual(executable_rr(self.event(),val,100)['state'],'unknown')
        self.assertEqual(executable_rr({'direction':'long'},100,100)['state'],'unknown')
    def test_crossed_rejected_locked_allowed(self):
        self.assertEqual(executable_rr(self.event(),101,100)['reason'],'crossed_quote')
        self.assertEqual(executable_rr(self.event(),100,100)['state'],'pass')
    def test_outside_levels_both_directions(self):
        for d in ('long','short'):
            for px in (98,99,101,102):
                if not (99<px<102 if d=='long' else 98<px<101):self.assertEqual(executable_rr(self.event(d),px,px)['state'],'rejected')
    def test_invalid_cost_direction(self):
        self.assertEqual(executable_rr(self.event(),100,100,slippage_bps=-1)['state'],'unknown')
        self.assertEqual(executable_rr(self.event(),100,100,slippage_bps=10000)['state'],'unknown')
        self.assertEqual(executable_rr({'direction':'x','stop':99,'target':102},100,100)['state'],'unknown')
    def test_input_not_mutated(self):
        e=self.event();before=copy.deepcopy(e);executable_rr(e,100,100,entry_fee_bps=5,slippage_bps=2);self.assertEqual(e,before)

class QuoteTests(unittest.TestCase):
    def row(self,u=2,seq=10,mono=1000000000,transport='ws-1',kind='snapshot'):
        return dict(seq=1,receive_mono_ns=mono,transport_session=transport,payload=dict(type=kind,ts=1000,data=dict(u=u,seq=seq,b=[['100','1']],a=[['100.1','2']])))
    def test_snapshot_and_freshness(self):
        b=BBO();b.apply(self.row());self.assertIsNotNone(b.at(3000000000)[0]);self.assertIsNone(b.at(3000000001)[0]);self.assertIsNone(b.at(999999999)[0])
    def test_no_initial_quote_and_reset(self):
        b=BBO();self.assertIsNone(b.at(0)[0]);b.apply(self.row());b.invalidate();self.assertIsNone(b.at(1000000000)[0])
    def test_repeat_id_is_not_automatic_gap(self):
        b=BBO();b.apply(self.row());b.apply(self.row(mono=2000000000));self.assertIsNotNone(b.at(2000000000)[0])
    def test_regression_invalidates(self):
        b=BBO();b.apply(self.row(u=10));b.apply(self.row(u=9));self.assertIsNone(b.at(1000000000)[0]);self.assertEqual(b.anomalies['update_id_regression'],1)
    def test_u1_restart_snapshot(self):
        b=BBO();b.apply(self.row(u=10));b.apply(self.row(u=1,seq=1));self.assertIsNotNone(b.at(1000000000)[0]);self.assertEqual(b.anomalies['exchange_reset_u1'],1)
    def test_cross_sequence_regression_invalidates(self):
        b=BBO();b.apply(self.row(seq=20));b.apply(self.row(seq=19));self.assertIsNone(b.at(1000000000)[0])
    def test_missing_crossed_and_zero_size(self):
        for field,value in [('a',[]),('a',[['99','1']]),('b',[['100','0']])]:
            b=BBO();r=self.row();r['payload']['data'][field]=value;b.apply(r);self.assertIsNone(b.at(1000000000)[0])
    def test_unsupported_delta_unknown(self):
        b=BBO();b.apply(self.row());b.apply(self.row(kind='delta'));self.assertIsNone(b.at(1000000000)[0])

class LedgerTests(unittest.TestCase):
    def fixture(self,root):
        l=Ledger(root,'s1');l.append('test',{'x':1});l.append('test',{'x':2});l.close()
        f=root/'ledger-001.jsonl';raw=f.read_bytes();m={'recording_id':'s1','events':2,'files':{f.name:{'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}}};(root/'manifest.json').write_text(json.dumps(m));return f,m
    def rewrite(self,root,f,m,rows):
        raw=('\n'.join(canonical(r) for r in rows)+'\n').encode();f.write_bytes(raw);m['files'][f.name]={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()};(root/'manifest.json').write_text(json.dumps(m))
    def test_integrity_and_repeat(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);self.fixture(root);self.assertEqual(load(root),load(root))
    def test_chunk_tamper(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);f,m=self.fixture(root);f.write_bytes(f.read_bytes()+b' ')
            with self.assertRaises(ValueError):load(root)
    def test_sequence_gap_even_with_new_chunk_hash(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);f,m=self.fixture(root);rows=[json.loads(x) for x in f.read_text().splitlines()];rows[1]['seq']=3;self.rewrite(root,f,m,rows)
            with self.assertRaises(ValueError):load(root)
    def test_payload_tamper_even_with_new_chunk_hash(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);f,m=self.fixture(root);rows=[json.loads(x) for x in f.read_text().splitlines()];rows[1]['payload']['x']=999;self.rewrite(root,f,m,rows)
            with self.assertRaises(ValueError):load(root)
    def test_session_mismatch(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);f,m=self.fixture(root);rows=[json.loads(x) for x in f.read_text().splitlines()];rows[1]['session_id']='s2';self.rewrite(root,f,m,rows)
            with self.assertRaises(ValueError):load(root)
    def test_usable_before_receive(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);f,m=self.fixture(root);rows=[json.loads(x) for x in f.read_text().splitlines()];rows[1]['recorder_usable_mono_ns']=0;self.rewrite(root,f,m,rows)
            with self.assertRaises(ValueError):load(root)
    def test_monotonic_regression(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);f,m=self.fixture(root);rows=[json.loads(x) for x in f.read_text().splitlines()];rows[1]['receive_mono_ns']=0;self.rewrite(root,f,m,rows)
            with self.assertRaises(ValueError):load(root)
    def test_no_historical_fine_fabrication(self):
        self.assertEqual(reference_inputs([]),([] ,{}))

class ReferenceCoverageTests(unittest.TestCase):
    def rows(self):
        out=[]
        def row(kind,payload,mono,transport='ws-1'):
            out.append(dict(kind=kind,payload=payload,receive_mono_ns=mono,seq=len(out)+1,transport_session=transport))
        row('window_start',dict(evaluation_start_mono_ns=0,end_mono_ns=1000000000000),0)
        row('stream_reset',{},1)
        row('ws_message',dict(op='subscribe',success=True),2)
        row('ws_message',dict(topic='orderbook.1.BTCUSDT',ts=60001,data={}),3)
        for t in range(120000,180000,15000):
            row('ws_message',dict(topic='publicTrade.BTCUSDT',ts=t,data=[dict(i=str(t),s='BTCUSDT',T=t,p='100',v='1')]),t*1000)
        row('ws_message',dict(topic='kline.1.BTCUSDT',ts=180010,data=[dict(start=120000,open='100',high='100',low='100',close='100',volume='4',confirm=True)]),900000000000)
        return out
    def test_proved_reference_not_native(self):
        inputs,stats=reference_inputs(self.rows());self.assertEqual(len(inputs),4)
        self.assertTrue(all('not_proven' in x['native_lookback_coverage'] for x in inputs))
    def test_outside_window_censored(self):
        rows=self.rows();rows[-1]['receive_mono_ns']=1000000000000
        inputs,stats=reference_inputs(rows);self.assertEqual(inputs,[]);self.assertEqual(stats['outside_fixed_receive_window_messages'],1)
    def test_failed_ack_censored(self):
        rows=self.rows();rows[2]['payload']['success']=False
        inputs,stats=reference_inputs(rows);self.assertEqual(inputs,[]);self.assertGreater(stats['unacknowledged_topic_messages'],0)
    def test_missing_ack_censored(self):
        rows=self.rows();del rows[2];self.assertEqual(reference_inputs(rows)[0],[])
    def test_recording_gap_clears_proof(self):
        rows=self.rows();rows.insert(-1,dict(kind='recording_gap',payload={},receive_mono_ns=500000000000,seq=99,transport_session=None))
        self.assertEqual(reference_inputs(rows)[0],[])
    def test_stream_error_and_end_clear_proof(self):
        for kind in ('stream_error','stream_end'):
            rows=self.rows();rows.insert(-1,dict(kind=kind,payload={},receive_mono_ns=500000000000,seq=99,transport_session='ws-1'))
            self.assertEqual(reference_inputs(rows)[0],[])
    def test_future_append_does_not_mutate_frozen_inputs(self):
        rows=self.rows();before=reference_inputs(rows)[0];rows.append(dict(kind='ws_message',payload=dict(topic='publicTrade.BTCUSDT',ts=200000,data=[]),receive_mono_ns=950000000000,seq=100,transport_session='ws-1'))
        self.assertEqual(reference_inputs(rows)[0],before)
    def test_missing_trade_slot_not_fabricated(self):
        rows=self.rows();del rows[5];inputs,stats=reference_inputs(rows);self.assertEqual(inputs,[]);self.assertEqual(stats['minute_missing_trade_slot'],1)

if __name__=='__main__':unittest.main(verbosity=2)
