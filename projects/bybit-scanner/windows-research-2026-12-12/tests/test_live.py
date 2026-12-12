import asyncio
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import AsyncMock
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'core'),str(ROOT/'research')]
from engine import Candle
from live_bridge import Bridge,Ledger,LiveScanner,PublicClient,bootstrap,valid_symbol
from research_pipeline import deny_network
from synthetic_market import complete_market

class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.ledger=Ledger(self.root/'inputs')
        self.s=LiveScanner(self.root/'state',self.root/'audit.jsonl',symbol='BTCUSDT');self.s.ledger=self.ledger
        self.s.offset=0;self.s.last_sync=time.monotonic()
        self.b=Bridge(self.s,self.ledger,'BTCUSDT');self.b.transport=1;self.b.reset('stream_connect')
        self.b.active=True;self.s.shards[0].update(connected=True,last=time.monotonic())
    async def asyncTearDown(self):
        await self.s.close();self.ledger.close();self.tmp.cleanup()
    def clock(self,at):self.s.offset=at-time.time()*1000;self.s.last_sync=time.monotonic()
    def quote(self,u=2,seq=2,kind='snapshot',bid='100',ask='101'):
        return dict(topic='orderbook.1.BTCUSDT',type=kind,ts=self.s.now(),data=dict(s='BTCUSDT',u=u,seq=seq,b=[[bid,'1']],a=[[ask,'1']]))
    def native_market(self):
        m,f=complete_market();shift=10*86400000
        m=[replace(c,t=c.t+shift) for c in m];f=[replace(c,t=c.t+shift) for c in f]
        first=m[0];n=4500-len(m)
        return [Candle(first.t-(n-i)*60000,110,110.1,109.9,110,4) for i in range(n)]+m,f
    def audit(self,kind):
        return [r for r in map(json.loads,(self.root/'audit.jsonl').read_text().splitlines()) if r['kind']==kind]
    async def test_live_clock_is_not_virtual(self):
        self.assertLess(abs(self.s.now()-time.time()*1000),100)
        with self.assertRaises(RuntimeError):self.s.set_clock(1)
    async def test_endpoint_whitelist(self):
        c=PublicClient(None,self.s,self.ledger)
        for path in ('/v5/order/create','/v5/account/wallet-balance','https://evil.invalid'):
            with self.assertRaises(RuntimeError):await c.get(path)
    async def test_pre_ack_data_not_ingested(self):
        self.b.active=False;self.b.accept(self.quote());self.assertIsNone(self.s.quote)
    async def test_quote_snapshot_delta_regression_reset(self):
        self.b.accept(self.quote());self.assertIsNotNone(self.s.quote)
        self.b.accept(self.quote(u=1,seq=1));self.assertIsNotNone(self.s.quote)
        self.b.accept(self.quote(u=5,seq=5));self.b.accept(self.quote(u=4,seq=6));self.assertIsNone(self.s.quote)
        self.b.accept(self.quote(u=6,seq=6,kind='delta'));self.assertIsNone(self.s.quote)
        self.b.accept(self.quote(u=7,seq=7,bid='102'));self.assertIsNone(self.s.quote)
    async def test_native_internal_reset_also_invalidates_quote(self):
        self.b.accept(self.quote());self.s.invalidate_streams(cause='process_pause');self.assertIsNone(self.s.quote)
    async def test_trade_dedup_and_topic_symbol_rejection(self):
        at=self.s.now()//15000*15000+15000;self.clock(at+1000);self.s.allowed_from['BTCUSDT']=at
        t=dict(s='BTCUSDT',T=at+500,i='a',p='100',v='1')
        p=dict(topic='publicTrade.BTCUSDT',data=[t,t]);self.b.accept(p)
        self.assertEqual(self.s.builders['BTCUSDT'][at]['v'],1)
        self.b.accept(dict(topic='publicTrade.ETHUSDT',data=[t]));self.assertEqual(self.s.builders['BTCUSDT'][at]['v'],1)
    async def test_invalid_trade_fails_closed_to_transport_caller(self):
        with self.assertRaises(ValueError):self.b.accept(dict(topic='publicTrade.BTCUSDT',data=[dict(s='BTCUSDT',T=1,i='x',p='nan',v='1')]))
    async def test_future_or_open_minute_not_materialized(self):
        start=self.s.now()//60000*60000
        k=dict(start=start,confirm=True,open='100',high='101',low='99',close='100',volume='1')
        with self.assertRaises(ValueError):self.b.accept(dict(topic='kline.1.BTCUSDT',data=[k]))
        k['confirm']=False;self.b.accept(dict(topic='kline.1.BTCUSDT',data=[k]));self.assertFalse(self.s.minutes)
    async def test_restart_disconnect_clears_ready_quote_and_fine_boundary(self):
        self.s.ready.add('BTCUSDT');self.b.accept(self.quote());self.b.reset('stream_disconnect')
        self.assertIsNone(self.s.quote);self.assertNotIn('BTCUSDT',self.s.ready)
        self.assertIn('BTCUSDT',self.s.history_pending);self.assertFalse(self.b.active)
        self.assertGreater(self.s.allowed_from['BTCUSDT'],self.s.now())
    async def test_bootstrap4500_closed_pages_and_no_lookahead(self):
        cutoff=self.s.now()-3000;last=int((cutoff-60000)//60000*60000)
        candles=[Candle(last-i*60000,100,101,99,100,4) for i in range(5000)]
        async def get(path,**params):
            batch=[c for c in candles if c.t<=params['end']][:params['limit']]
            return dict(result=dict(list=[[c.t,c.o,c.h,c.l,c.c,c.v] for c in batch]))
        c=type('Fake',(),dict(s=self.s,ledger=self.ledger))();c.get=AsyncMock(side_effect=get)
        with deny_network():await bootstrap(c,'BTCUSDT')
        self.assertEqual(len(self.s.minutes['BTCUSDT']),4500)
        self.assertLessEqual(self.s.minutes['BTCUSDT'][-1].t+60000,cutoff)
        self.assertEqual(c.get.await_count,5);self.assertIn('BTCUSDT',self.s.ready)
        self.assertNotIn('BTCUSDT',self.s.history_pending)
        self.assertFalse(self.s.seconds) # REST must never invent fine warmup.
    async def test_bootstrap_missing_history_blocked(self):
        c=type('Fake',(),dict(s=self.s,ledger=self.ledger))();c.get=AsyncMock(return_value=dict(result=dict(list=[])))
        with self.assertRaises(ValueError):await bootstrap(c,'BTCUSDT')
        self.assertNotIn('BTCUSDT',self.s.ready)
    async def test_positive_live_bridge_to_native_finalizer_worker_shadow(self):
        m,f=self.native_market();T=f[-1].t+15000
        self.s.allowed_from['BTCUSDT']=0;self.clock(T-60000)
        self.s.put('BTCUSDT',60,m);self.s.put('BTCUSDT',15,f[-1200:-4])
        self.s.ready.add('BTCUSDT');self.s.history_pending.clear()
        for c in f[-4:]:
            self.clock(c.t+14000)
            trades=[dict(s='BTCUSDT',T=c.t+i*1000,i=str(c.t)+'-'+str(i),p=str(p),v='.25') for i,p in enumerate((c.o,c.h,c.l,c.c))]
            self.b.accept(dict(topic='publicTrade.BTCUSDT',data=trades))
        self.clock(T+3000)
        q=self.quote(bid=str(f[-1].c-.0001),ask=str(f[-1].c+.0001));self.b.accept(q)
        with deny_network():
            await self.s.start_core()
            for _ in range(50):
                if self.audit('shadow_pair'):break
                await asyncio.sleep(.05)
        pairs=self.audit('shadow_pair');self.assertEqual(len(pairs),1,self.audit('terminal'))
        self.assertTrue(pairs[0]['baseline_eligible']);self.assertEqual(pairs[0]['economics'][0]['result']['state'],'pass')
        self.assertEqual(self.s.db.execute('SELECT delivery FROM signals').fetchone()[0],'off')
        self.assertIsNone(pairs[0]['send_ns']);self.assertIsNone(pairs[0]['mtf_start_ns'])
        self.assertEqual(self.s.seconds['BTCUSDT'][-1],f[-1])
    async def test_positive_bridge_quote_rr_can_reject_without_changing_signal(self):
        m,f=self.native_market();T=f[-1].t+15000;self.clock(T+3000);self.s.allowed_from['BTCUSDT']=0
        self.s.put('BTCUSDT',60,m);self.s.put('BTCUSDT',15,f[-1200:]);self.s.ready.add('BTCUSDT');self.s.history_pending.clear()
        _,a=self.s.calculate_snapshot(m,f,self.s.config['rules'],None);e=a[2];self.assertIsNotNone(e,a[3])
        q=e['target']-(e['target']-e['stop'])*.15;self.b.accept(self.quote(bid=str(q-.0001),ask=str(q)))
        self.s.queue_symbol('BTCUSDT');task=asyncio.create_task(self.s.scan_worker())
        try:
            with deny_network():await asyncio.wait_for(self.s.scan_queue.join(),10)
        finally:task.cancel();await asyncio.gather(task,return_exceptions=True)
        p=self.audit('shadow_pair')[0];self.assertTrue(p['baseline_eligible'])
        self.assertEqual(p['economics'][0]['result']['state'],'rejected')
    async def test_unsafe_native_start_and_notifier_forbidden(self):
        for coro in (self.s.start(),self.s.telegram('x'),self.s.notifier(),self.s.get('/v5/order/create')):
            with self.assertRaises(RuntimeError):await coro
    async def test_symbol_validation(self):
        self.assertTrue(valid_symbol('BTCUSDT'))
        for x in ('../BTCUSDT','BTCUSDT?x','BTC/USD',''):self.assertFalse(valid_symbol(x))
    async def test_ledger_rotation_manifest(self):
        other=Ledger(self.root/'other',rotate=100)
        other.append('control',{'x':'a'*300});other.close()
        manifest=json.loads((self.root/'other'/'manifest.json').read_text())
        self.assertEqual(manifest['events'],1);self.assertEqual(len(manifest['files']),2)

if __name__=='__main__':unittest.main()
