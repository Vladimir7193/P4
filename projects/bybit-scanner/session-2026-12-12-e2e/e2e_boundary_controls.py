"""Actual Scanner lifecycle research; no start(), real SQLite, denied external sockets.
Run: python e2e_boundary.py --repo REPO --output result.json
"""
import argparse, asyncio, copy, hashlib, json, pathlib, socket, sys, tempfile, time, types, zipfile, threading
from dataclasses import replace
from unittest.mock import patch

PIN='5254e35a3bef93fccbf6904606db7ee6ad95ffb0'
HASHES={'zip':'cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca','engine.py':'f55f4fcfb4c8eb8f2cdc904460afb2341dca08a9353345cec3571614f7601f6e','server.py':'d8065b7da71e25febd67481d35add43879e4c3a6799f26c619a2c47739592041'}
def deny(*a,**k): raise AssertionError('External network denied')

def prepare(root,dest):
    archive=root/'Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip'
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==HASHES['zip']
    with zipfile.ZipFile(archive) as z:
        # Python sources only: never extract settings/private proxy files.
        for n in z.namelist():
            if n.count('/')==1 and n.endswith('.py'): (dest/pathlib.Path(n).name).write_bytes(z.read(n))
    overlay=root/'projects/bybit-scanner/implementation'
    hashes={}
    for p in overlay.glob('*.py'):
        b=p.read_bytes(); hashes[p.name]=hashlib.sha256(b).hexdigest(); (dest/p.name).write_bytes(b)
    for n in ('engine.py','server.py'): assert hashes[n]==HASHES[n]
    return hashes

async def scenario(server,engine,full,minutes,boundary,offset,order,folder,mode="normal"):
    symbol='TESTUSDT'; clock=[boundary-60000]; received=[]; trace=[]; phases=[]
    with patch.object(server,'ROOT',folder): s=server.Scanner(folder)
    def advance(value):
        assert value>=clock[0],('clock_regression',clock[0],value)
        clock[0]=value
    s.now=lambda:clock[0]
    s.offset=0; s.last_sync=time.monotonic(); s.symbols=[symbol]; s.ready.add(symbol)
    s.allowed_from[symbol]=0; s.config['telegram_enabled']=True
    # Disable independent manual-candidate product, not any baseline strategy gate.
    s.config['manual_candidates_enabled']=False
    s.shards={0:{'connected':True,'last':time.monotonic(),'symbols':[symbol]}}
    s.put(symbol,60,minutes[:-1]); s.put(symbol,15,full[:-4])
    real_observe=s.scan_observe
    def observe(action,*a,**k):
        trace.append({'action':action,'at':clock[0]}); return real_observe(action,*a,**k)
    s.scan_observe=observe
    async def local_send(text): received.append({'at':clock[0],'text':text}); return 'sent','LOCAL_RECEIVER_ACCEPTED_NOT_TELEGRAM',0
    s.telegram=local_send
    # Enrichment may otherwise fetch native TF REST. Baseline stale/delivery gates remain real.
    async def no_enrichment(*a): pass
    s.enrich_notification_liquidity=no_enrichment
    tick_request=asyncio.Queue(); tick_done=asyncio.Queue()
    real_asyncio=asyncio
    async def controlled_sleep(delay):
        if asyncio.current_task().get_name()=='research-finalizer':
            await tick_done.put(True); await tick_request.get()
        else: await real_asyncio.sleep(delay)
    proxy=types.SimpleNamespace(**{n:getattr(asyncio,n) for n in dir(asyncio)})
    proxy.sleep=controlled_sleep
    with patch.object(server,'asyncio',proxy):
        finalizer=asyncio.create_task(s.finalizer(),name='research-finalizer')
        await tick_done.get()
        async def tick():
            await tick_request.put(True); await tick_done.get()
        # Recreate each final-minute OHLCV from actual trade() ingestion.
        for c in full[-4:]:
            if mode=='preexisting' and c.t==boundary-15000:
                early=asyncio.create_task(s.scan_worker())
                await asyncio.wait_for(s.scan_queue.join(),10)
                early.cancel(); await asyncio.gather(early,return_exceptions=True)
                phases.append({'phase':'before_future_minute','signal_count':s.db.execute('SELECT count(*) FROM signals').fetchone()[0]})
            if c.v==0: continue
            for j,p in enumerate((c.o,c.h,c.l,c.c)):
                advance(c.t+j+4000)
                s.trade({'s':symbol,'T':clock[0],'p':str(p),'v':str(c.v/4)})
            if c.t+15000<boundary:
                advance(c.t+18000); await tick()
        advance(boundary+offset)
        if mode=='pending_repair': s._hold_continuity(symbol,{boundary-60000},'research pending proof')
        entered,release=threading.Event(),threading.Event()
        original_calculate=s.calculate_snapshot
        first=[True]
        def blocked_calculate(*args):
            if first[0]:
                first[0]=False; entered.set()
                if not release.wait(5): raise AssertionError('compute control timeout')
            return original_calculate(*args)
        if mode=='inflight_update':
            s.calculate_snapshot=blocked_calculate
            worker=asyncio.create_task(s.scan_worker())
            assert await asyncio.to_thread(entered.wait,5)
        if order=='minute_first': s.put(symbol,60,[minutes[-1]]); await tick()
        else: await tick(); s.put(symbol,60,[minutes[-1]])
        if mode=='inflight_update': release.set()
        else: worker=asyncio.create_task(s.scan_worker())
        await asyncio.wait_for(s.scan_queue.join(),10)
        if mode=='pending_repair':
            phases.append({'phase':'pending_inside_grace','pending':bool(s.candle_pending),'signal_count':s.db.execute('SELECT count(*) FROM signals').fetchone()[0]})
            advance(boundary+3000); await tick(); await asyncio.wait_for(s.scan_queue.join(),10)
            phases.append({'phase':'after_proof','pending':bool(s.candle_pending),'signal_count':s.db.execute('SELECT count(*) FROM signals').fetchone()[0]})
        before=s.db.execute('SELECT count(*) FROM signals').fetchone()[0]
        # Repeat schedule verifies real INSERT OR IGNORE unique(symbol,setup_id).
        s.queue_symbol(symbol); await asyncio.wait_for(s.scan_queue.join(),10)
        rows=s.db.execute('SELECT id,payload,delivery FROM signals').fetchall()
        notifier=asyncio.create_task(s.notifier())
        for _ in range(100):
            await asyncio.sleep(0)
            if received or not rows or s.db.execute('SELECT delivery FROM signals').fetchone()[0] not in ('pending','sending'):break
        for task in (notifier,worker,finalizer):task.cancel()
        await asyncio.gather(notifier,worker,finalizer,return_exceptions=True)
    records=[]
    for ident,payload,_ in rows:
        d=json.loads(payload)
        frozen=json.loads(s.db.execute("SELECT payload FROM observation_inputs WHERE table_name='signals' AND record_id=?",(ident,)).fetchone()[0])
        frozen_setup=engine.setup_7m(engine.aggregate([engine.Candle(**c) for c in frozen['setup_bars']],7,s.config['rules']['anchor_7m']),s.config['rules'])[0]
        records.append({'setup_atr':frozen_setup['atr'],'setup_confirmed_at':frozen_setup['confirmed_at'],'waves_7m':d['waves_7m'],'line_15s':d['line_15s'],'trigger_close':d['time'],'setup_max_close':d['setup_last_complete_bar_close_at'],'ahead_ms':d['setup_last_complete_bar_close_at']-d['time'],'stop':d['stop'],'rr':d['rr'],'setup_id':d['setup_id'],'delivery':s.db.execute('SELECT delivery FROM signals WHERE id=?',(ident,)).fetchone()[0]})
    out={'clock_monotonic_asserted':True,'mode':mode,'phases':phases,'recovery':dict(s.candle_recovery),'offset_ms':offset,'order':order,'now':clock[0],'latest_seconds_close':s.seconds[symbol][-1].t+15000,'pending':bool(s.candle_pending),'signals':records,'count_before_repeat':before,'count_after_repeat':len(rows),'local_receiver_count':len(received),'attempts':s.db.execute('SELECT outcome FROM delivery_attempts').fetchall(),'trace':trace,'runtime_errors':s.runtime_errors,'reason':s.reasons.get(symbol)}
    assert s.runtime_errors==0,out
    assert before==len(rows) and len(received)<=1,out
    if mode=='normal':
        assert len(records)==int(offset<3000),out
        assert len(received)==int(offset<3000),out
        if records: assert records[0]['ahead_ms']==15000 and records[0]['stop']==83.84313367346938,out
    if mode=='preexisting':
        assert phases[0]['signal_count']==1 and len(records)==1 and records[0]['ahead_ms']<0,out
        assert records[0]['stop']==83.83955816326531 and len(received)==1,out
    if mode=='inflight_update':
        assert any(x['action']=='discarded_after_compute' for x in trace) and len(records)==1 and len(received)==1,out
    if mode=='pending_repair':
        assert phases[0]['pending'] and phases[0]['signal_count']==0 and not phases[1]['pending'] and not records,out
    if mode=='zero_final' and offset>=3000:
        assert s.candle_recovery['zero_slots_recovered']==1 and not records,out
    s.db.close(); return out

async def run(root,output):
    with tempfile.TemporaryDirectory(prefix='bybit-e2e-') as td:
        dest=pathlib.Path(td); hashes=prepare(root,dest); sys.path.insert(0,str(dest))
        import engine,server
        from test_engine_release import complete_market,STEP
        _,fine=complete_market(); split=105*28
        prefix=fine[:split]+[engine.Candle(105*STEP+i*15000,85,85,85,85,1) for i in range(23)]+[replace(c,t=c.t+345000) for c in fine[split:]]
        trigger=prefix[-1].t+15000; boundary=trigger+15000
        full=prefix+[engine.Candle(trigger,84.28,84.3,84.28,84.28,1)]
        minutes=[]
        for i in range(0,len(full),4):
            g=full[i:i+4]; assert len(g)==4
            minutes.append(engine.Candle(g[0].t,g[0].o,max(c.h for c in g),min(c.l for c in g),g[-1].c,sum(c.v for c in g)))
        reference_setup=engine.setup_7m(engine.aggregate([c for c in minutes if c.t+60000<=trigger],7,engine.DEFAULT_RULES['anchor_7m']),engine.DEFAULT_RULES)[0]
        reference=server.Scanner.calculate_snapshot([c for c in minutes if c.t+60000<=trigger],prefix,engine.DEFAULT_RULES,None)[1][2]
        results=[]
        with patch.object(socket.socket,'connect',deny),patch.object(socket,'create_connection',deny),patch.object(socket,'getaddrinfo',deny):
            for order in ('minute_first','seconds_first'):
                for offset in (0,1,2999,3000,3001):
                    folder=dest/f'{order}-{offset}'; folder.mkdir()
                    results.append(await scenario(server,engine,full,minutes,boundary,offset,order,folder))
            for mode,offset in [('preexisting',1),('inflight_update',1),('pending_repair',1),('zero_final',1),('zero_final',3000)]:
                control_full=list(full)
                if mode=='zero_final': control_full[-1]=engine.Candle(trigger,84.28,84.28,84.28,84.28,0)
                control_minutes=list(minutes)
                g=control_full[-4:];control_minutes[-1]=engine.Candle(g[0].t,g[0].o,max(c.h for c in g),min(c.l for c in g),g[-1].c,sum(c.v for c in g))
                folder=dest/f'{mode}-{offset}';folder.mkdir()
                results.append(await scenario(server,engine,control_full,control_minutes,boundary,offset,'minute_first',folder,mode))
        out={'schema':'actual-scanner-boundary-controls-v1','python':sys.version.split()[0],'input_commit':PIN,'source_hashes':hashes,'trigger_close':trigger,'boundary':boundary,'reference_atr':reference_setup['atr'],'reference_setup_confirmed_at':reference_setup['confirmed_at'],'reference_waves_7m':reference['waves_7m'],'reference_line_15s':reference['line_15s'],'reference_stop':reference['stop'],'reference_rr':reference['rr'],'cases':results,'substitutions':['Synthetic continuous market history seeded via actual put; final minute generated via trade from four OHLC prints/bar.','Server imported and Scanner constructed in clean temp dir; start/websocket/REST not started; external connect and DNS denied.','now controlled; synchronized uses real offset/last_sync guard; finalizer sleep driven by permits without changing body or 3s grace.','Actual scan_worker withheld to create backlog, then queue drained; actual SQLite/evaluate/freeze/notifier/stale guards.','Independent manual candidates disabled; optional MTF network enrichment replaced with no-op.','Only telegram transport replaced by local async receiver returning explicit LOCAL acknowledgement; sent is simulated local ACK, not Telegram delivery.'],'limits':['Deterministic synthetic reachability witness, not observed exchange occurrence/frequency or profitability.','Historical seed is not replayed trade-by-trade; only boundary minute is.','WebSocket parsing/subscription behavior and actual network/API ACK not tested.']}
        for case in results:
            for record in case['signals']:
                assert record['waves_7m']==reference['waves_7m'] and record['line_15s']==reference['line_15s'],case
                assert record['setup_confirmed_at']==reference_setup['confirmed_at'],case
        output.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps([{k:r[k] for k in ('order','offset_ms','signals','local_receiver_count','runtime_errors')} for r in results],indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args();asyncio.run(run(a.repo,a.output))
