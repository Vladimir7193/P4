"""Offline native-timeframe regressions, no live Bybit/Telegram access."""
import copy
from dataclasses import replace
import json
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch

import server
from engine import DEFAULT_RULES, setup_7m
from manual_timeframes import (NATIVE_TIMEFRAMES, TF_LABELS, expected_last,
                               timeframe_setup, valid_native_bars, validate_timeframes)
from test_engine_release import positive_history, ACTUAL_SAVED_RULES


def native_fixture(tf, direction='long', oscillator=False):
    return [replace(c, t=i*tf*60000) for i,c in enumerate(
        positive_history(direction, oscillator=oscillator)[:110])]


class NativeEngineTests(unittest.TestCase):
    def test_actual_strategy_both_directions_and_modes_on_all_timeframes(self):
        for tf in NATIVE_TIMEFRAMES:
            for direction in ('long','short'):
                for rules in (DEFAULT_RULES, ACTUAL_SAVED_RULES):
                    with self.subTest(tf=tf,direction=direction,rules=rules):
                        bars=native_fixture(tf,direction,rules['divergence_mode']=='oscillator_pivots')
                        setup,reason=timeframe_setup(bars,rules,tf)
                        self.assertIsNotNone(setup,reason)
                        self.assertEqual(setup['direction'],direction)
                        self.assertTrue(setup['id'].startswith(str(tf)+'m:'))
                        self.assertEqual(setup['zone']['source'],f'historical_{tf}m_pivot')
                        self.assertEqual(setup['confirmed_at'],max(
                            setup['points'][-1]['confirmed_at']+tf*60000,
                            setup['divergence'].get('confirmed_at',0)))

    def test_actual_strategy_rejects_missing_history_all_timeframes(self):
        for tf in NATIVE_TIMEFRAMES:
            bars=native_fixture(tf)
            for missing in (79,85,100):
                with self.subTest(tf=tf,missing=missing):
                    self.assertIsNone(timeframe_setup(bars[:missing]+bars[missing+1:],DEFAULT_RULES,tf)[0])

    def test_age_geometry_and_insufficient_history_still_required(self):
        for tf in NATIVE_TIMEFRAMES:
            bars=native_fixture(tf)
            self.assertIsNone(timeframe_setup(bars, {**DEFAULT_RULES,'max_setup_bars':0},tf)[0])
            self.assertIsNone(timeframe_setup(bars[:59],DEFAULT_RULES,tf)[0])
            self.assertIn(TF_LABELS[tf],timeframe_setup([],DEFAULT_RULES,tf)[1])

    def test_7m_default_parameter_is_identical(self):
        for direction in ('long','short'):
            for rules in (DEFAULT_RULES, ACTUAL_SAVED_RULES):
                bars=positive_history(direction,oscillator=rules['divergence_mode']=='oscillator_pivots')
                self.assertEqual(setup_7m(bars,rules),setup_7m(bars,rules,timeframe=7))

    def test_boundary_grace_and_native_validation(self):
        for tf in NATIVE_TIMEFRAMES:
            step=tf*60000
            self.assertEqual(expected_last(20*step+2999,tf),18*step)
            self.assertEqual(expected_last(20*step+3000,tf),19*step)
            bars=native_fixture(tf)
            now=bars[-1].t+step+4000
            self.assertTrue(valid_native_bars(bars,tf,now))
            self.assertFalse(valid_native_bars(bars,tf,now-5000))
            for bad in (replace(bars[-1],t=bars[-1].t+1),replace(bars[-1],h=float('nan')),
                        replace(bars[-1],l=-1),replace(bars[-1],h=1)):
                self.assertFalse(valid_native_bars([bad],tf,now))

    def test_timeframe_config_validation(self):
        self.assertEqual(validate_timeframes([240,7,15]),[7,15,240])
        self.assertEqual(validate_timeframes([]),[])
        for value in ([True],[15,15],[30],None,'15',[15.0]):
            with self.assertRaises(ValueError):validate_timeframes(value)


class NativeScannerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.s=server.Scanner(self.temp.name)
        self.tf=15
        self.bars=native_fixture(self.tf)
        self.clock=self.bars[-1].t+self.tf*60000+4000
        self.s.now=lambda:self.clock
        self.s.offset=0
        self.s.last_sync=time.monotonic()
        self.s.symbols=['EULUSDT']
        self.s.ready.add('EULUSDT')
        self.s.config['telegram_enabled']=True
        self.s.fetch_klines=AsyncMock(return_value=self.bars)
        self.s.telegram=AsyncMock(return_value=('sent','Delivered',0))

    async def asyncTearDown(self):
        await self.s.close()
        self.temp.cleanup()

    def rows(self):
        return self.s.db.execute('SELECT payload,delivery FROM manual_candidates ORDER BY id').fetchall()

    async def send(self):
        with patch('manual_timeframes.asyncio.sleep',new=AsyncMock()):
            await self.s.notify_manual_candidate()

    async def test_native_candidate_uses_native_history_not_15s_or_minutes(self):
        await self.s.process_timeframe('EULUSDT',self.tf)
        self.s.fetch_klines.assert_awaited_once_with('EULUSDT',interval='15',limit=600)
        self.assertEqual(len(self.rows()),1)
        data=json.loads(self.rows()[0][0])
        self.assertFalse(data['entry_confirmed'])
        self.assertEqual(data['timeframe'],15)
        self.assertEqual(self.s.db.execute('SELECT COUNT(*) FROM signals').fetchone()[0],0)
        await self.send()
        self.assertEqual(self.rows()[0][1],'sent')
        text=self.s.telegram.call_args.args[0]
        self.assertIn('КАНДИДАТ 15м',text)
        self.assertIn('НЕ ПОДТВЕРЖДЁННЫЙ ВХОД',text)

    async def test_cache_avoids_repeat_fetch_and_candidate(self):
        await self.s.process_timeframe('EULUSDT',15)
        await self.s.process_timeframe('EULUSDT',15)
        self.assertEqual(self.s.fetch_klines.await_count,1)
        self.assertEqual(len(self.rows()),1)

    async def test_dedup_independent_across_tf_and_survives_restart(self):
        for tf in NATIVE_TIMEFRAMES:
            setup=timeframe_setup(native_fixture(tf),DEFAULT_RULES,tf)[0]
            self.s.record_manual_candidate('EULUSDT',setup,tf)
            self.s.record_manual_candidate('EULUSDT',setup,tf)
        self.assertEqual(len(self.rows()),4)
        reopened=server.Scanner(self.temp.name)
        try:
            for tf in NATIVE_TIMEFRAMES:
                setup=timeframe_setup(native_fixture(tf),DEFAULT_RULES,tf)[0]
                reopened.record_manual_candidate('EULUSDT',setup,tf)
            self.assertEqual(reopened.db.execute('SELECT COUNT(*) FROM manual_candidates').fetchone()[0],4)
        finally: await reopened.close()

    async def test_disabled_tf_leaves_no_candidate(self):
        self.s.config['manual_timeframes']=[7,60]
        await self.s.process_timeframe('EULUSDT',15)
        self.s.fetch_klines.assert_not_awaited()
        self.assertEqual(self.rows(),[])

    async def test_clock_and_history_guard(self):
        for mode in ('clock','repair','scan','master','universe'):
            self.s.last_sync=time.monotonic()-1000 if mode=='clock' else time.monotonic()
            self.s.history_pending={'EULUSDT':1} if mode=='repair' else {}
            self.s.config['scan_enabled']=mode!='scan'
            self.s.config['manual_candidates_enabled']=mode!='master'
            self.s.symbols=[] if mode=='universe' else ['EULUSDT']
            await self.s.process_timeframe('EULUSDT',15)
        self.assertEqual(self.rows(),[])

    async def test_stale_and_malformed_fetch_rejected(self):
        for bars in (self.bars[:-1],[],[replace(self.bars[-1],h=float('inf'))]):
            self.s.fetch_klines.return_value=bars
            with self.assertRaises(RuntimeError):
                await self.s.process_timeframe('EULUSDT',15)
            self.assertEqual(self.rows(),[])

    async def test_15s_hold_does_not_block_native_candidate(self):
        self.s.candle_pending['EULUSDT']={'since':1,'minutes':{1}}
        await self.s.process_timeframe('EULUSDT',15)
        self.assertEqual(len(self.rows()),1)

    async def test_native_delivery_revoked_for_each_invalidation(self):
        await self.s.process_timeframe('EULUSDT',15)
        data=json.loads(self.rows()[0][0])
        self.assertTrue(self.s.native_delivery_valid(data))
        original=copy.deepcopy(self.s.config)
        for mode in ('rules','disabled','telegram','expired','newbar','setup','error'):
            with self.subTest(mode=mode):
                self.s.config=copy.deepcopy(original)
                self.clock=self.bars[-1].t+15*60000+4000
                cached=self.s.mtf_cache[('EULUSDT',15)]
                if mode=='rules':self.s.config['rules']['cci_period']+=1
                if mode=='disabled':self.s.config['manual_timeframes']=[7]
                if mode=='telegram':self.s.config['telegram_enabled']=False
                if mode=='expired':self.clock+=300001
                if mode=='newbar':self.clock+=15*60000
                if mode=='setup':self.s.mtf_cache[('EULUSDT',15)]=(*cached[:2],None,cached[3])
                if mode=='error':self.s.mtf_errors[('EULUSDT',15)]='test'
                self.assertFalse(self.s.native_delivery_valid(data))
                self.s.mtf_cache[('EULUSDT',15)]=cached
                self.s.mtf_errors.clear()

    async def test_delivery_change_during_send_and_unknown_no_retry(self):
        await self.s.process_timeframe('EULUSDT',15)
        async def changed(text):
            self.s.config['manual_timeframes']=[7]
            return 'sent','Delivered',0
        self.s.telegram.side_effect=changed
        await self.send()
        self.assertEqual(self.rows()[0][1],'sent_revoked')
        await self.send()
        self.assertEqual(self.s.telegram.await_count,1)

    async def test_native_history_persists_and_incremental_fetch_overlaps(self):
        await self.s.process_timeframe('EULUSDT',15)
        self.assertEqual(self.s.db.execute('SELECT COUNT(*) FROM candles WHERE tf=900').fetchone()[0],len(self.bars))
        self.clock+=15*60000
        last=replace(self.bars[-1],t=self.bars[-1].t+15*60000)
        self.s.fetch_klines.return_value=self.bars[-8:]+[last]
        await self.s.process_timeframe('EULUSDT',15)
        self.s.fetch_klines.assert_awaited_with('EULUSDT',interval='15',limit=10)
        self.assertEqual(self.s.mtf_bars[('EULUSDT',15)][-1],last)

    async def test_status_reports_real_native_gap(self):
        await self.s.process_timeframe('EULUSDT',15)
        row=self.s.timeframe_status()[0]
        self.assertEqual((row['loaded'],row['gaps'],row['errors']),(1,0,0))
        self.s.mtf_bars[('EULUSDT',15)]=self.bars[:80]+self.bars[81:]
        self.assertEqual(self.s.timeframe_status()[0]['gaps'],1)


if __name__=='__main__':unittest.main()
