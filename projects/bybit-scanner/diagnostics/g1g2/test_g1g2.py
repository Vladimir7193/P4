import asyncio
import copy
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import unittest
from engine import Candle, aggregate, DEFAULT_RULES
from event_contract import digest as event_digest
from mtf_liquidity import analyze_liquidity
from test_mtf_liquidity import fixture, history
from harness import load_harness
from mtf_replay import capture, replay, canonical

ROOT = Path(os.environ['SCANNER_ISOLATED_ROOT'])
ALG = hashlib.sha256((ROOT/'mtf_liquidity.py').read_bytes()).hexdigest()
MIN = 60000
SYMBOL = 'TESTUSDT'

def candidate(clock=320*3600000+3000, count=14, anchor='utc_day', tf=7):
    h, _ = load_harness(ROOT)
    h.clock = clock
    h.config = {'manual_candidates_enabled': True, 'manual_timeframes': [7,15,60,120,240],
                'telegram_enabled': False, 'rules': dict(DEFAULT_RULES, anchor_7m=anchor)}
    # Align a self-contained range to a UTC day for deterministic aggregation.
    start = (clock // MIN - count)*MIN
    h.minutes[SYMBOL] = [Candle(start+i*MIN,100,111,89,90 if i == count-1 else 100) for i in range(count)]
    h.record_manual_candidate(SYMBOL, {'id': 'synthetic:7m', 'direction': 'long'}, tf)
    row = h.db.execute('SELECT id,payload,delivery FROM manual_candidates').fetchone()
    p = json.loads(row[1]); prefix = json.loads(h.db.execute('SELECT prefix FROM observation_inputs').fetchone()[0])
    return h, p, prefix, row[0]

class G1Tests(unittest.TestCase):
    def test_actual_producer_freeze_distinct_last1m_and_last7m(self):
        h,p,prefix,_ = candidate(clock=13*86400000+15*MIN+3000,count=15)
        try:
            m=h.minutes[SYMBOL]; seven=aggregate(m,7,'utc_day')
            self.assertEqual(p['mtf_reference_price'],m[-1].c)
            self.assertNotEqual(p['mtf_reference_price'],seven[-1].c)
            self.assertEqual(p['observed_times']['bar_close_at'],seven[-1].t+7*MIN)
            self.assertEqual(m[-1].t+MIN-p['observed_times']['bar_close_at'],MIN)
            self.assertEqual(p['provenance']['input_prefix_hash'],event_digest(prefix))
            self.assertNotIn('mtf_reference_bar_close_at',p)
            self.assertFalse(p['entry_confirmed']); self.assertNotIn('entry',p)
        finally: h.db.close()

    def test_native_timeframe_reference_has_same_bar_close(self):
        for tf in (15,60,120,240):
            h,_ = load_harness(ROOT)
            try:
                h.clock=1000000000; h.config={'manual_candidates_enabled':True,'manual_timeframes':[tf],
                    'telegram_enabled':False,'rules':dict(DEFAULT_RULES)}
                b=Candle(0,100,101,89,90); h.mtf_bars[(SYMBOL,tf)]=[b]
                h.record_manual_candidate(SYMBOL,{'id':'native','direction':'long'},tf)
                p=json.loads(h.db.execute('SELECT payload FROM manual_candidates').fetchone()[0])
                self.assertEqual(p['mtf_reference_price'],b.c)
                self.assertEqual(p['observed_times']['bar_close_at'],b.t+tf*MIN)
            finally:h.db.close()

    def test_midnight_utc_day_discards_short_bucket(self):
        # Prior day's last full bucket closes 23:55; six new-day minutes have
        # closed at 00:06, but no new complete 7m candle exists until 00:07.
        m=[Candle(i*MIN,100,101,99,100+i/10000) for i in range(1440+6)]
        seven=aggregate(m,7,'utc_day')
        self.assertEqual(seven[-1].t+7*MIN,1435*MIN)
        self.assertEqual(m[-1].t+MIN-(seven[-1].t+7*MIN),11*MIN)
        self.assertEqual(aggregate(m+[Candle(1446*MIN,100,101,99,100)],7,'utc_day')[-1].t+7*MIN,1447*MIN)

    def test_epoch_has_no_short_daily_bucket(self):
        m=[Candle(i*MIN,100,101,99,100) for i in range(1440+6)]
        seven=aggregate(m,7,'epoch')
        self.assertEqual(m[-1].t+MIN-(seven[-1].t+7*MIN),4*MIN)

    def test_empty_aggregate_remains_unknown_not_minute_close(self):
        h,p,_,_=candidate(count=6)
        try:self.assertIsNone(p['observed_times']['bar_close_at']);self.assertEqual(p['mtf_reference_price'],90)
        finally:h.db.close()

class G2Tests(unittest.IsolatedAsyncioTestCase):
    async def make(self, recent=(), histories=None, remove=False):
        histories,now=fixture() if histories is None else histories
        h,p,prefix,ident=candidate(clock=now)
        # Fresh minute suffix ends before as_of; frozen reference price is 90.
        # Both counterfactual worlds have the same 1m/7m input and reference.
        if not remove:h.liquidity_history={(SYMBOL,tf): bars for tf,bars in histories.items()}
        h.seconds[SYMBOL]=list(recent)
        calls=[]
        def spy(histories, price, direction, as_of, recent):
            s=capture(histories,price,direction,as_of,recent,ALG)
            result=analyze_liquidity(histories,price,direction,as_of,recent)
            calls.append((s,result))
            return result
        h.namespace['analyze_liquidity']=spy
        await h._enrich_notification_liquidity(p,'manual_candidates',ident)
        h.db.close()
        return p,prefix,calls

    async def test_identical_frozen_prefix_missing_15s_changes_result(self):
        _,now=fixture()
        a,pa,ca=await self.make()
        b,pb,cb=await self.make([Candle(now-18000,100,102,80,100)])
        self.assertEqual(pa,pb);self.assertEqual(a['provenance']['input_prefix_hash'],b['provenance']['input_prefix_hash'])
        self.assertEqual(pa['bars15'],[])
        self.assertEqual((a['mtf_liquidity']['status'],b['mtf_liquidity']['status']),('in_zone','outside'))
        self.assertNotEqual(ca[0][0]['snapshot_sha256'],cb[0][0]['snapshot_sha256'])
        for s,r in ca+cb:self.assertEqual(replay(s,ALG),r)

    async def test_identical_prefix_missing_native_histories_changes_result(self):
        a,pa,_=await self.make()
        histories,now=fixture();histories[60]=history(60)
        b,pb,_=await self.make(histories=(histories,now))
        self.assertEqual(pa,pb)
        self.assertEqual((a['mtf_liquidity']['status'],b['mtf_liquidity']['status']),('in_zone','outside'))

    async def test_no_session_missing_history_is_unavailable_not_outside(self):
        p,_,calls=await self.make(remove=True)
        self.assertEqual(p['mtf_liquidity']['status'],'unavailable')
        self.assertEqual(replay(calls[0][0],ALG),p['mtf_liquidity'])

    async def test_actual_caller_excludes_open_recent_candle(self):
        _,now=fixture()
        base,_,_=await self.make()
        future,_,calls=await self.make([Candle(now-14000,100,102,80,100),Candle(now,100,102,80,100)])
        self.assertEqual(base['mtf_liquidity'],future['mtf_liquidity'])
        self.assertEqual(calls[0][0]['inputs']['recent_bars'][-1]['t']+60000 <= now,True)
        self.assertFalse(any(b['l']==80 for b in calls[0][0]['inputs']['recent_bars']))

    async def test_future_native_bars_preserve_assessment(self):
        histories,now=fixture()
        for tf,bars in histories.items():bars.append(replace(bars[-1],t=bars[-1].t+tf*MIN,l=-999,h=float('nan')))
        p,_,calls=await self.make(histories=(histories,now))
        self.assertEqual(p['mtf_liquidity']['status'],'in_zone')
        self.assertEqual(replay(calls[0][0],ALG),p['mtf_liquidity'])

    async def test_idempotent_enrichment_does_not_recompute(self):
        h,p,_,ident=candidate()
        try:
            p['mtf_liquidity']={'status':'outside','matches':[]}
            def forbidden(*a):raise AssertionError('should not recompute')
            h.namespace['analyze_liquidity']=forbidden
            before=copy.deepcopy(p)
            await h._enrich_notification_liquidity(p,'manual_candidates',ident)
            self.assertEqual(p,before)
        finally:h.db.close()

class ReplayTests(unittest.TestCase):
    def snap(self, histories=None, recent=(), price=90, direction='long', now=None):
        hs,ts=fixture()
        return capture(hs if histories is None else histories,price,direction,ts if now is None else now,recent,ALG)
    def test_json_round_trip_exact_match(self):
        hs,now=fixture();s=self.snap()
        self.assertEqual(replay(json.loads(canonical(s)),ALG),analyze_liquidity(hs,90,'long',now))
    def test_snapshot_immutable_after_original_mutation(self):
        hs,now=fixture();s=self.snap(histories=hs);old=replay(s,ALG)
        hs[60].clear();self.assertEqual(replay(s,ALG),old)
    def test_tampered_input_rejected(self):
        s=self.snap();s['inputs']['price']=91
        with self.assertRaisesRegex(ValueError,'integrity'):replay(s,ALG)
    def test_wrong_algorithm_rejected(self):
        with self.assertRaisesRegex(ValueError,'algorithm'):replay(self.snap(),'0'*64)
    def test_wrong_schema_rejected(self):
        s=self.snap();s['schema']='future'
        with self.assertRaisesRegex(ValueError,'schema'):replay(s,ALG)
    def test_native_order_preserved_fail_closed(self):
        hs,now=fixture();hs[60].reverse();s=self.snap(histories=hs)
        self.assertEqual(replay(s,ALG),analyze_liquidity(hs,90,'long',now))
        self.assertEqual(replay(s,ALG)['status'],'unavailable')
    def test_duplicate_preserved_fail_closed(self):
        hs,now=fixture();hs[60].insert(5,hs[60][5]);s=self.snap(histories=hs)
        self.assertEqual(replay(s,ALG)['status'],'unavailable')
    def test_missing_tf_preserved_unavailable(self):
        hs,now=fixture();del hs[240]
        self.assertEqual(replay(self.snap(histories=hs),ALG)['status'],'unavailable')
    def test_invalid_recent_nonfinite_json_and_replay(self):
        hs,now=fixture();recent=[Candle(now-60000,100,102,float('nan'),100)]
        s=json.loads(canonical(self.snap(recent=recent)))
        self.assertEqual(replay(s,ALG),analyze_liquidity(hs,90,'long',now,recent))
        self.assertEqual(replay(s,ALG)['status'],'unavailable')
    def test_grace_boundary_replays_exactly(self):
        hs,now=fixture()
        for delta in (-1,0,1,3600000):
            self.assertEqual(replay(self.snap(now=now+delta),ALG),analyze_liquidity(hs,90,'long',now+delta))
    def test_both_directions_and_prices(self):
        hs,now=fixture()
        for direction,price in (('long',90),('short',110),('long',110),('short',90)):
            self.assertEqual(replay(self.snap(price=price,direction=direction),ALG),analyze_liquidity(hs,price,direction,now))
    def test_reference_metadata_is_integrity_bound(self):
        s=self.snap();s['reference']={'timeframe_m':7}
        with self.assertRaisesRegex(ValueError,'integrity'):replay(s,ALG)

    def test_matching_forged_algorithm_labels_rejected(self):
        s=self.snap();s['algorithm_sha256']='forged'
        with self.assertRaisesRegex(ValueError,'algorithm'):replay(s,'forged')
    def test_noninteger_history_keys_rejected_without_coercion(self):
        hs,now=fixture()
        with self.assertRaisesRegex(ValueError,'integer'):capture({str(k):v for k,v in hs.items()},90,'long',now,[],ALG)
