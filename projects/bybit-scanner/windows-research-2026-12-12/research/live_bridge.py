"""Public Bybit transport + isolated native core. No auth, orders or notifications."""
import asyncio
from collections import deque
import hashlib
import json
import math
import os
from pathlib import Path
import re
import time
import uuid

import aiohttp
from engine import Candle
from research_pipeline import ResearchScanner
from server import Scanner

REST='https://api.bybit.com'
STREAM='wss://stream.bybit.com/v5/public/linear'
BOOTSTRAP_TIMEOUT=420 # 6 pages * (3 REST attempts * 20s + retry sleeps), with margin.
ALLOWED=frozenset(('/v5/market/time','/v5/market/kline'))

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)
def valid_symbol(symbol):return bool(re.fullmatch(r'[A-Z0-9]{2,24}USDT',symbol))

class Ledger:
    """Parsed public payloads, not wire bytes. Flush per row, fsync <=1s cadence.
    Hash manifest finalized chunks + current chunk on clean close. A killed process
    leaves explicit unclean run metadata; partial last JSONL is NOT silently fixed.
    """
    def __init__(self,root,rotate=16*1024*1024):
        self.root=Path(root);self.root.mkdir();self.rotate=rotate
        self.seq=0;self.chunk=0;self.files={};self.file=None;self.last_sync=0
        self.open_chunk()
    def open_chunk(self):
        self.chunk+=1;self.name=f'input-{self.chunk:05d}.jsonl'
        self.file=open(self.root/self.name,'x',encoding='utf-8',newline='\n');self.size=0
    def seal(self):
        self.file.flush();os.fsync(self.file.fileno());self.file.close()
        raw=(self.root/self.name).read_bytes()
        self.files[self.name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    def append(self,kind,payload,**meta):
        self.seq+=1
        row=dict(seq=self.seq,kind=kind,receive_wall_ms=int(time.time()*1000),
                 receive_mono_ns=time.monotonic_ns(),payload=payload,**meta)
        raw=canonical(row)+'\n';self.file.write(raw);self.file.flush();self.size+=len(raw.encode())
        if time.monotonic()-self.last_sync>=1:
            os.fsync(self.file.fileno());self.last_sync=time.monotonic()
        if self.size>=self.rotate:self.seal();self.open_chunk()
        return row
    def close(self):
        self.seal()
        (self.root/'manifest.json').write_text(json.dumps(dict(schema=1,events=self.seq,
            files=self.files,scope='normalized_public_payloads_not_wire_bytes'),indent=2),encoding='utf-8')

class LiveScanner(ResearchScanner):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,virtual_now_ms=0,**kwargs)
        self.audit.emit('live_clock_profile',clock='REST_offset_estimate_plus_local_wall')
    def now(self):return Scanner.now(self)
    def set_clock(self,*a,**kw):raise RuntimeError('virtual_clock_forbidden_in_live')
    def invalidate_streams(self,symbols=None,cause='unspecified'):
        # Includes native resets from pause/late print/clock/finalizer, not just WS.
        self.quote=None;self.quote_generation=getattr(self,'quote_generation',0)+1
        super().invalidate_streams(symbols,cause)
    def put(self,symbol,tf,candles):
        super().put(symbol,tf,candles)
        if candles and hasattr(self,'ledger'):
            self.ledger.append('materialization',dict(symbol=symbol,tf_seconds=tf,
                candles=[c.json() for c in candles]),
                materialized_mono_ns=time.monotonic_ns(),generation=self.temporal_generation[symbol])

class PublicClient:
    def __init__(self,session,scanner,ledger,proxy=None):
        self.session=session;self.s=scanner;self.ledger=ledger;self.proxy=proxy
    async def get(self,path,**params):
        if path not in ALLOWED:raise RuntimeError('non_public_endpoint_forbidden')
        for attempt in range(3):
            wall=time.time()*1000;start=time.monotonic_ns()
            try:
                async with self.session.get(REST+path,params=params,proxy=self.proxy,
                    allow_redirects=False,timeout=aiohttp.ClientTimeout(total=20)) as r:
                    if r.status!=200:raise RuntimeError('public_http_status')
                    payload=await r.json()
                end=time.monotonic_ns();endwall=time.time()*1000
                if payload.get('retCode')!=0:raise RuntimeError('public_retcode')
                self.ledger.append('rest_reply',dict(endpoint=path,params=params,response=payload),
                    request_wall_ms=wall,request_mono_ns=start,response_mono_ns=end)
                server_ms=payload.get('time')
                if path=='/v5/market/time':
                    server_ms=int(payload['result']['timeNano'])/1e6
                elapsed=(end-start)/1e6
                if server_ms and elapsed<2000 and abs(endwall-wall-elapsed)<1000:
                    offset=float(server_ms)-(wall+elapsed/2)
                    changed=self.s.offset is not None and abs(offset-self.s.offset)>3000
                    self.s.offset=offset;self.s.last_sync=time.monotonic()
                    self.s.clock_sample=(endwall,self.s.last_sync)
                    self.ledger.append('clock_sample',dict(offset_ms=offset,rtt_ms=elapsed,
                        offset_lower_ms=server_ms-endwall,offset_upper_ms=server_ms-wall,
                        assumption='server_timestamp_between_request_and_response'))
                    if changed:self.s.invalidate_streams(cause='clock_changed')
                return payload
            except asyncio.CancelledError:raise
            except Exception:
                self.ledger.append('rest_failure',dict(endpoint=path,attempt=attempt+1))
                if attempt==2:raise RuntimeError('public_rest_unavailable') from None
                await asyncio.sleep(1+attempt)

async def bootstrap(client,symbol):
    """Fixed as-of closed cutoff, no open candles/lookahead. Merge live tail via put."""
    s=client.s;generation=s.temporal_generation[symbol]
    cutoff=s.now()-3000;end=cutoff-60000;rows={}
    for _ in range(6):
        data=await client.get('/v5/market/kline',category='linear',symbol=symbol,
                              interval='1',end=end,limit=1000)
        batch=data.get('result',{}).get('list',[])
        if not batch:break
        for r in batch:
            c=Candle(int(r[0]),*map(float,r[1:6]))
            if c.t%60000 or not s._valid_candle(c):raise ValueError('invalid_history')
            if c.t+60000>cutoff:continue
            if c.t in rows and rows[c.t]!=c:raise ValueError('conflicting_history')
            rows[c.t]=c
        next_end=min(int(r[0]) for r in batch)-1
        if next_end>=end:raise ValueError('history_pagination_stalled')
        end=next_end
        if len(rows)>=4500:break
        await asyncio.sleep(.25)
    history=sorted(rows.values(),key=lambda c:c.t)[-4500:]
    if len(history)!=4500 or any(b.t-a.t!=60000 for a,b in zip(history,history[1:])):
        raise ValueError('history_incomplete')
    if not 0<=s.now()-(history[-1].t+60000)<=90000:raise ValueError('history_stale')
    # An internal clock/finalizer reset during REST invalidates this bootstrap.
    if generation!=s.temporal_generation[symbol] or not s.synchronized():
        raise ValueError('bootstrap_generation_changed_or_clock_unknown')
    s.put(symbol,60,history);s.db.commit();s.ready.add(symbol);s.history_pending.pop(symbol,None)
    client.ledger.append('bootstrap_ready',dict(symbol=symbol,minutes=len(history),as_of_cutoff_ms=cutoff))

class Bridge:
    def __init__(self,s,ledger,symbol):
        self.s=s;self.ledger=ledger;self.symbol=symbol
        self.topics=[f'publicTrade.{symbol}',f'kline.1.{symbol}',f'orderbook.1.{symbol}']
        self.seen=set();self.ids=deque();self.transport=0;self.active=False
        self.last_u=None;self.last_seq=None
    def reset(self,cause):
        self.active=False;self.seen.clear();self.ids.clear();self.last_u=None;self.last_seq=None
        self.s.invalidate_streams([self.symbol],cause=cause)
        self.s.shards={0:dict(connected=False,last=0,symbols=[self.symbol])}
        self.s.history_pending[self.symbol]=object();self.s.ready.discard(self.symbol)
        self.ledger.append('stream_reset',dict(cause=cause),transport=self.transport)
    def accept(self,p,received_ns=None):
        at=time.monotonic_ns() if received_ns is None else received_ns
        row=self.ledger.append('ws_payload',p,transport=self.transport,handler_entry_mono_ns=at)
        if not self.active:return
        topic=p.get('topic','')
        if topic not in self.topics:return
        self.s.shards[0]['last']=time.monotonic()
        self.s.market_observations[self.symbol]=dict(received_at=self.s.now(),exchange_event_at=p.get('ts'),
            topic=topic,clock='REST_offset_estimate_plus_local_wall')
        if topic==self.topics[0]:
            for t in p.get('data',[]):
                if t.get('s')!=self.symbol or not t.get('i'):raise ValueError('trade_identity')
                if t['i'] in self.seen:continue
                stamp=int(t['T']);price=float(t['p']);volume=float(t['v'])
                if stamp<0 or not math.isfinite(price) or not math.isfinite(volume) or min(price,volume)<=0:
                    raise ValueError('invalid_trade')
                self.seen.add(t['i']);self.ids.append(t['i'])
                if len(self.ids)>100000:self.seen.discard(self.ids.popleft())
                self.s.trade(t)
        elif topic==self.topics[1]:
            for k in p.get('data',[]):
                if k.get('confirm') is not True:continue
                c=Candle(int(k['start']),*[float(k[x]) for x in ('open','high','low','close','volume')])
                if c.t%60000 or c.t+60000>self.s.now() or not self.s._valid_candle(c):
                    raise ValueError('invalid_confirmed_minute')
                self.s.put(self.symbol,60,[c])
        else:
            d=p.get('data',{});u=d.get('u');seq=d.get('seq')
            # Unknown/delta/ID regression never leaves the old executable quote usable.
            if (p.get('type')!='snapshot' or d.get('s')!=self.symbol or type(u) is not int or type(seq) is not int
                or (self.last_u is not None and u<self.last_u and u!=1)
                or (self.last_seq is not None and seq<self.last_seq and u!=1)):
                self.s.quote=None;return
            if u==1:self.s.quote=None;self.last_u=None;self.last_seq=None
            self.last_u=u;self.last_seq=seq
            try:
                bid,bsize=map(float,d['b'][0]);ask,asize=map(float,d['a'][0])
                if not all(math.isfinite(x) and x>0 for x in (bsize,asize)):raise ValueError()
                self.s.observe_quote(bid,ask,receive_mono_ns=at)
            except (KeyError,ValueError,IndexError,TypeError):self.s.quote=None
        self.ledger.append('ingest_complete',dict(source_seq=row['seq']),transport=self.transport)
    async def consume(self,ws,client,stop,*,ack_timeout=15,idle_timeout=30):
        """Observe deadlines, stop and bootstrap independently of arriving data."""
        req=f'p4-{self.transport}'
        await ws.send_json(dict(op='subscribe',args=self.topics,req_id=req))
        deadline=time.monotonic()+ack_timeout
        warm=None;reader=None;stopper=asyncio.create_task(stop.wait())
        try:
            while not stop.is_set():
                if not self.active and time.monotonic()>=deadline:
                    raise TimeoutError('subscription_timeout')
                if reader is None:reader=asyncio.create_task(ws.receive())
                watched={reader,stopper}
                if warm is not None:watched.add(warm)
                timeout=idle_timeout if self.active else max(0,deadline-time.monotonic())
                done,_=await asyncio.wait(watched,timeout=timeout,return_when=asyncio.FIRST_COMPLETED)
                if stopper in done:return
                if not done:raise TimeoutError('stream_idle' if self.active else 'subscription_timeout')
                # Propagate bootstrap failure even when no market payload arrives.
                if warm in done:
                    warm.result();warm=None
                if reader not in done:continue
                msg=reader.result();reader=None
                if msg.type!=aiohttp.WSMsgType.TEXT:
                    if msg.type in (aiohttp.WSMsgType.ERROR,aiohttp.WSMsgType.CLOSED,aiohttp.WSMsgType.CLOSE):
                        raise ConnectionError('stream_closed')
                    continue
                at=time.monotonic_ns();payload=json.loads(msg.data)
                if not self.active:
                    self.ledger.append('ws_before_ack',payload,transport=self.transport)
                    if payload.get('op')=='subscribe' and payload.get('req_id')==req:
                        if payload.get('success') is not True:raise RuntimeError('subscription_rejected')
                        if time.monotonic()>deadline:raise TimeoutError('subscription_timeout')
                        self.active=True
                        self.s.invalidate_streams([self.symbol],cause='stream_connect')
                        self.s.shards={0:dict(connected=True,last=time.monotonic(),symbols=[self.symbol])}
                        warm=asyncio.create_task(asyncio.wait_for(
                            bootstrap(client,self.symbol),timeout=BOOTSTRAP_TIMEOUT))
                    continue
                self.accept(payload,at)
        finally:
            pending=[t for t in (reader,warm,stopper) if t is not None]
            for task in pending:
                if not task.done():task.cancel()
            await asyncio.gather(*pending,return_exceptions=True)

    async def run(self,client,stop):
        delay=2
        while not stop.is_set():
            self.transport+=1;self.reset('stream_connect')
            try:
                async with client.session.ws_connect(STREAM,proxy=client.proxy,heartbeat=20,
                    receive_timeout=30,max_msg_size=16*1024*1024,autoping=True) as ws:
                    await self.consume(ws,client,stop)
                    delay=2
            except asyncio.CancelledError:raise
            except Exception as exc:
                self.ledger.append('transport_failure',dict(error_type=type(exc).__name__),transport=self.transport)
            finally:
                # A successful ACK restores short reconnect backoff, even if the
                # later stream/bootstrap fails rather than returning normally.
                if self.active:delay=2
                self.reset('stream_disconnect')
            try:await asyncio.wait_for(stop.wait(),delay)
            except asyncio.TimeoutError:pass
            delay=min(delay*2,60)

def warmup_progress(s,symbol):
    """Informational contiguous suffix, never a substitute for admission guards."""
    boundary=s.allowed_from.get(symbol,s.now())
    tail=[]
    for candle in reversed(s.seconds.get(symbol,[])):
        if candle.t<boundary:break
        if candle.t+15000>s.now() or not s._valid_candle(candle):break
        if tail and tail[-1].t-candle.t!=15000:break
        tail.append(candle)
        if len(tail)==240:break
    return dict(fine_bars_post_boundary=len(tail),fine_boundary_ms=boundary,
        fine_tail_last_close_ms=tail[0].t+15000 if tail else None,
        fine_tail_current=bool(tail and 0<=s.now()-(tail[0].t+15000)<=18000))

async def monitor(s,client,stop):
    last_clock=0
    while not stop.is_set():
        if time.monotonic()-last_clock>=60:
            try:await client.get('/v5/market/time')
            except Exception:s.invalidate_streams(cause='clock_unsynchronized')
            last_clock=time.monotonic()
        for task in s.tasks:
            if task.done():raise RuntimeError('native_task_stopped')
        status=dict(at_utc_ms=int(time.time()*1000),clock_synced=s.synchronized(),
            minute_bars=len(s.minutes.get(s.symbols[0],[])),fine_bars=len(s.seconds.get(s.symbols[0],[])),
            ready=s.symbols[0] in s.ready,history_pending=s.symbols[0] in s.history_pending,
            signals=s.db.execute('SELECT count(*) FROM signals').fetchone()[0],runtime_errors=s.runtime_errors,
            transport_connected=any(x['connected'] for x in s.shards.values()),
            **warmup_progress(s,s.symbols[0]))
        temp=s.data_dir.parent/'status.tmp';temp.write_text(json.dumps(status,indent=2),encoding='utf-8')
        os.replace(temp,s.data_dir.parent/'status.json')
        print(f"clock={status['clock_synced']} minutes={status['minute_bars']}/4500 fine={status['fine_bars_post_boundary']}/240 signals={status['signals']}",flush=True)
        await asyncio.sleep(10)
