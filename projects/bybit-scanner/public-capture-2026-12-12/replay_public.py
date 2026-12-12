"""Offline public-ledger integrity, BBO diagnostics, explicit-cost shadow economics.
Reference engine replay is post-minute-confirm code-reference, NOT native Scanner.
"""
import argparse, hashlib, json, math, socket, statistics, subprocess, sys, time
from collections import Counter, defaultdict
from pathlib import Path

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def finite(x):return type(x) in (int,float) and math.isfinite(x)
def quantiles(xs):
    xs=sorted(xs)
    if not xs:return {'n':0,'p50':None,'p95':None,'p99':None,'max':None}
    return {'n':len(xs),**{k:xs[max(0,math.ceil(len(xs)*p)-1)] for k,p in [('p50',.5),('p95',.95),('p99',.99)]},'max':xs[-1]}

def executable_rr(event, bid, ask, *, entry_fee_bps=0, exit_fee_bps=0, slippage_bps=0, min_rr=1.5):
    """Per-unit stable-quote convention; fees on actual scenario entry/exit notionals.
    Assumed adverse slippage separately moves entry, stop exit AND target exit.
    Does not model size, fills, funding, depth, partials, liquidation or market impact.
    """
    vals=[bid,ask,event.get('stop'),event.get('target'),entry_fee_bps,exit_fee_bps,slippage_bps,min_rr]
    if not all(finite(v) for v in vals) or min(bid,ask,event['stop'],event['target'])<=0:
        return {'state':'unknown','reason':'invalid_numeric'}
    if bid>ask:return {'state':'unknown','reason':'crossed_quote'}
    if min(entry_fee_bps,exit_fee_bps,slippage_bps,min_rr)<0 or slippage_bps>=10000:
        return {'state':'unknown','reason':'invalid_cost'}
    direction=event.get('direction'); sign=1 if direction=='long' else -1
    if direction not in ('long','short'):return {'state':'unknown','reason':'invalid_direction'}
    q=ask if sign==1 else bid; s=slippage_bps/10000
    fill=q*(1+sign*s); stop=event['stop']*(1-sign*s); target=event['target']*(1-sign*s)
    # Original levels must bracket current executable entry before exit modelling.
    if not (event['stop']<fill<event['target'] if sign==1 else event['target']<fill<event['stop']):
        return {'state':'rejected','reason':'entry_outside_frozen_levels','fill':fill}
    fees_stop=fill*entry_fee_bps/10000+stop*exit_fee_bps/10000
    fees_target=fill*entry_fee_bps/10000+target*exit_fee_bps/10000
    risk=sign*(fill-stop)+fees_stop; reward=sign*(target-fill)-fees_target
    if risk<=0:return {'state':'unknown','reason':'nonpositive_net_risk'}
    rr=reward/risk
    return {'state':'pass' if reward>0 and rr>=min_rr else 'rejected','reason':'min_rr' if rr<min_rr else 'meets_min_rr',
            'side':'ask' if sign==1 else 'bid','fill':fill,'stop_exit':stop,'target_exit':target,
            'net_risk':risk,'net_reward':reward,'net_rr':rr,'min_rr':min_rr,
            'entry_fee_bps':entry_fee_bps,'exit_fee_bps':exit_fee_bps,'adverse_slippage_bps_each_leg':slippage_bps}

class BBO:
    def __init__(self):self.reset()
    def reset(self):self.quote=None;self.u=None;self.cross_seq=None;self.transport=None;self.anomalies=Counter()
    def invalidate(self):self.quote=None;self.u=None;self.cross_seq=None;self.transport=None
    def apply(self,row):
        p=row['payload']; d=p.get('data',{}); transport=row.get('transport_session')
        if self.transport is not None and transport!=self.transport:self.invalidate()
        self.transport=transport
        u=d.get('u');seq=d.get('seq')
        if u==1:self.invalidate();self.transport=transport;self.anomalies['exchange_reset_u1']+=1
        if isinstance(u,int) and self.u is not None and u<self.u:
            self.invalidate();self.anomalies['update_id_regression']+=1;return
        if isinstance(seq,int) and self.cross_seq is not None and seq<self.cross_seq:
            self.invalidate();self.anomalies['cross_sequence_regression']+=1;return
        if p.get('type')!='snapshot':
            self.invalidate();self.anomalies['unsupported_delta']+=1;return
        try:
            bid,bsize=map(float,d['b'][0]);ask,asize=map(float,d['a'][0])
        except (KeyError,IndexError,TypeError,ValueError):
            self.invalidate();self.anomalies['malformed_quote']+=1;return
        if not all(finite(x) and x>0 for x in (bid,ask,bsize,asize)) or bid>ask:
            self.invalidate();self.anomalies['invalid_quote']+=1;return
        self.u=u;self.cross_seq=seq
        self.quote={'bid':bid,'ask':ask,'bid_size':bsize,'ask_size':asize,'ledger_seq':row['seq'],
                    'receive_mono_ns':row['receive_mono_ns'],'exchange_ms':p.get('ts'),'u':u,'cross_seq':seq}
    def at(self,mono_ns,max_age_ms=2000):
        if self.quote is None:return None,'missing_quote'
        age=(mono_ns-self.quote['receive_mono_ns'])/1e6
        if not 0<=age<=max_age_ms:return None,'stale_or_future_quote'
        return {**self.quote,'age_ms':age},None

def load(root):
    m=json.loads((root/'manifest.json').read_text());rows=[]
    for name,meta in sorted(m['files'].items()):
        p=root/name
        if p.parent!=root or not name.startswith('ledger-'):raise ValueError('invalid ledger path')
        raw=p.read_bytes()
        if len(raw)!=meta['bytes'] or hashlib.sha256(raw).hexdigest()!=meta['sha256']:raise ValueError('chunk integrity')
        for line in raw.splitlines():rows.append(json.loads(line))
    previous=None
    for i,r in enumerate(rows,1):
        if r['seq']!=i:raise ValueError('ledger seq gap/duplicate')
        if r['session_id']!=m['recording_id']:raise ValueError('session mismatch')
        if digest(r['payload'])!=r['payload_sha256']:raise ValueError('payload integrity')
        if previous is not None and r['receive_mono_ns']<previous:raise ValueError('receive monotonic regression')
        if r['recorder_usable_mono_ns']<r['receive_mono_ns']:raise ValueError('usable before receive')
        previous=r['receive_mono_ns']
    if len(rows)!=m['events']:raise ValueError('event count mismatch')
    return m,rows

def minute_bar(k):return {'t':int(k['start']),**{b:float(k[a]) for a,b in [('open','o'),('high','h'),('low','l'),('close','c'),('volume','v')]}}
def same(a,b):return all(math.isfinite(x) and math.isfinite(y) and abs(x-y)<=32*max(math.ulp(x),math.ulp(y)) for x,y in zip(a,b))

def reference_inputs(rows):
    """Freeze only observed full minutes with matching trade OHLCV at confirmation.
    No silent zero-trade filling; no post-confirm repairs of frozen snapshots.
    Source minutes filtered to trigger close; all receive-known at decision_seq.
    """
    minutes={}; trades=defaultdict(list); seen=set(); fine={}; pending=[]; stats=Counter(); current_transport=None
    snapshots=[]; eval_start=None; lower_exchange=None; confirmed=set(); proofed=set(); late_invalidations=[]; ack=False
    window=next((r['payload'] for r in rows if r['kind']=='window_start'),None)
    start_mono=next((r['receive_mono_ns'] for r in rows if r['kind']=='window_start'),None)
    first_ts=next((r['payload'].get('ts') for r in rows if r['kind']=='ws_message' and isinstance(r['payload'].get('ts'),int)),None)
    for row in rows:
        p=row['payload'];kind=row['kind']
        if kind=='window_start':eval_start=p['evaluation_start_mono_ns']
        if kind=='rest_reply' and p['path']=='/v5/market/kline' and p.get('status')==200:
            body=p.get('body',{})
            # REST response exchange time limits last closed minute; not local clock.
            now=body.get('time',0)
            for b in body.get('result',{}).get('list',[]):
                t=int(b[0]);c=dict(zip(('o','h','l','c','v'),map(float,b[1:6])));c['t']=t
                if t+60000<=now:minutes[t]=c
            stats['rest_closed_minutes']=len(minutes)
        if kind in ('stream_reset','recording_gap','stream_error','stream_end'):
            current_transport=row.get('transport_session');trades.clear();fine.clear();seen.clear();confirmed.clear();proofed.clear();lower_exchange=None;ack=False
        if kind!='ws_message':continue
        if not window or not start_mono<=row['receive_mono_ns']<window['end_mono_ns']:
            stats['outside_fixed_receive_window_messages']+=1;continue
        if p.get('op')=='subscribe':
            ack=p.get('success') is True
            stats['subscription_ack_success' if ack else 'subscription_ack_failure']+=1
            continue
        topic=p.get('topic','')
        if not topic:continue
        if not ack:
            stats['unacknowledged_topic_messages']+=1;continue
        if lower_exchange is None and isinstance(p.get('ts'),int):lower_exchange=((p['ts']//60000)+1)*60000
        if topic.startswith('publicTrade.'):
            for t in p.get('data',[]):
                tid=t.get('i');key=(t.get('s'),tid)
                if tid is None:stats['missing_trade_id']+=1;continue
                if key in seen:stats['duplicate_trades']+=1;continue
                seen.add(key);T=int(t['T']);minute=T//60000*60000
                if minute in proofed:
                    stats['late_after_frozen_minute']+=1
                    late_invalidations.append({'minute_ms':minute,'late_seq':row['seq'],'transport_session':current_transport})
                trades[T//15000*15000].append((T,float(t['p']),float(t['v']),row['seq']))
        if topic.startswith('kline.1.'):
            for k in p.get('data',[]):
                if k.get('confirm') is not True:continue
                c=minute_bar(k);t=c['t'];minutes[t]=c
                if t in confirmed:continue
                confirmed.add(t)
                if lower_exchange is None or t<lower_exchange:stats['initial_partial_minutes_excluded']+=1;continue
                bars=[]
                for b in range(t,t+60000,15000):
                    # Tie ordering reproduces source: first equal-T retains open, last equal-T closes.
                    xs=sorted(enumerate(trades.get(b,[])),key=lambda z:(z[1][0],z[0]))
                    if not xs:break
                    xs=[z[1] for z in xs];prices=[x[1] for x in xs]
                    bars.append(dict(t=b,o=prices[0],h=max(prices),l=min(prices),c=prices[-1],v=math.fsum(x[2] for x in xs)))
                if len(bars)!=4:stats['minute_missing_trade_slot']+=1;continue
                agg=[bars[0]['o'],max(b['h'] for b in bars),min(b['l'] for b in bars),bars[-1]['c'],math.fsum(b['v'] for b in bars)]
                expected=[c[x] for x in ('o','h','l','c','v')]
                prior=minutes.get(t-60000);seeded=[prior['c'],max(prior['c'],agg[1]),min(prior['c'],agg[2]),agg[3],agg[4]] if prior else None
                if not same(agg,expected) and not (seeded and same(seeded,expected)):
                    stats['minute_ohlcv_proof_failed']+=1;continue
                stats['minutes_trade_proof_pass']=stats['minutes_trade_proof_pass']+1;proofed.add(t)
                for b in bars:fine[b['t']]=b
                for b in bars:
                    close=b['t']+15000
                    if eval_start is None or row['receive_mono_ns']<eval_start:stats['warmup_prefix_excluded']+=1;continue
                    # Only a decision whose trigger close is after diagnostic warmup exchange boundary.
                    if first_ts is None or close<first_ts+60000:stats['warmup_prefix_excluded']+=1;continue
                    payload={'minute':[minutes[x] for x in sorted(minutes) if x+60000<=close],
                             'fine':[fine[x] for x in sorted(fine) if x+15000<=close],
                             'decision_seq':row['seq'],'decision_mono_ns':row['receive_mono_ns'],'decision_exchange_ms':p.get('ts'),
                             'delivery_closed':[fine[x] for x in sorted(fine)],
                             'trigger_close_ms':close,'profile':'post_minute_confirm_code_reference','native_lookback_coverage':'not_proven; retained REST minute history plus contiguous observed fine suffix; not native eligibility',
                             'transport_session':current_transport}
                    payload['input_sha256']=digest({'minute':payload['minute'],'fine':payload['fine']})
                    snapshots.append(payload)
    for snap in snapshots:
        snap['future_late_trade_invalidations']=[x for x in late_invalidations if x['transport_session']==snap['transport_session'] and x['late_seq']>snap['decision_seq'] and x['minute_ms']<snap['trigger_close_ms']]
    return snapshots,dict(stats)

WORKER=r'''
import json,socket,sys,time,hashlib
sys.dont_write_bytecode=True
sys.path.insert(0,sys.argv[1])
def deny(*a,**kw):raise AssertionError('offline worker network forbidden')
socket.socket.connect=socket.socket.connect_ex=socket.getaddrinfo=deny
import engine
try:
 import stale_delivery
except ModuleNotFoundError:
 stale_delivery=None
rows=json.load(sys.stdin);out=[]
for p in rows:
 m=[engine.Candle(**c) for c in p['minute']];f=[engine.Candle(**c) for c in p['fine']]
 start=time.perf_counter_ns();bars=engine.aggregate(m,7,engine.DEFAULT_RULES['anchor_7m']);setup,reason=engine.setup_7m(bars,engine.DEFAULT_RULES);setup_end=time.perf_counter_ns()
 signal,entry_reason=engine.entry_15s(f,setup,engine.DEFAULT_RULES) if setup else (None,reason);end=time.perf_counter_ns()
 delivery=stale_delivery.check(signal,now=p['decision_exchange_ms'],closed=p['delivery_closed']) if signal and stale_delivery and isinstance(p.get('decision_exchange_ms'),int) else None
 out.append({'existing_helper_reference':delivery,'input_sha256':p['input_sha256'],'decision_seq':p['decision_seq'],'trigger_close_ms':p['trigger_close_ms'],'setup':setup,'entry_called':setup is not None,'signal':signal,'reason':entry_reason,'setup_ns':setup_end-start,'entry_ns':end-setup_end})
print(json.dumps({'rules':engine.DEFAULT_RULES,'outcomes':out},sort_keys=True))
'''

def engine_reference(root,inputs):
    proc=subprocess.run([sys.executable,'-I','-c',WORKER,str(root)],input=json.dumps(inputs),text=True,capture_output=True,timeout=60)
    if proc.returncode:raise RuntimeError('isolated engine reference failed: '+proc.stderr[-1500:])
    result=json.loads(proc.stdout)
    result['source_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.glob('*.py'))}
    return result

def analyze(root,original=None,candidate=None):
    m,rows=load(root);book=BBO();topics=Counter();spreads=[];intervals=[];quotes=[];last_quote_mono=None;clocks=[];counts=Counter();materialize=[];wallsteps=[];prev=None;age_observations=[]
    for r in rows:
        p=r['payload'];materialize.append((r['recorder_usable_mono_ns']-r['receive_mono_ns'])/1e6)
        if prev:
            step=((r['receive_wall_ns']-prev['receive_wall_ns'])-(r['receive_mono_ns']-prev['receive_mono_ns']))/1e6
            if abs(step)>100:wallsteps.append({'seq':r['seq'],'wall_minus_mono_step_ms':step})
        prev=r
        if r['kind']=='rest_reply' and p['path']=='/v5/market/time' and p.get('status')==200:
            body=p['body'];ex=body.get('time');q=r['request'];lo=q['started_wall_ns']/1e6;hi=r['receive_wall_ns']/1e6
            if finite(ex):clocks.append({'seq':r['seq'],'exchange_ms':ex,'round_trip_ms':(r['receive_mono_ns']-q['started_mono_ns'])/1e6,
                    'exchange_minus_local_offset_interval_ms':[ex-hi,ex-lo],'assumption':'exchange timestamp generated within request/response interval; no one-way delay inference'})
        if r['kind'] in ('stream_reset','stream_error','stream_end'):book.invalidate();counts[r['kind']]+=1
        if r['kind']=='ws_message':
            topic=p.get('topic','');topics[topic]+=1
            if p.get('op')=='subscribe':counts['subscribe_success' if p.get('success') is True else 'subscribe_failed']+=1
            if topic.startswith('orderbook.'):
                book.apply(r);q,reason=book.at(r['receive_mono_ns'])
                if q:
                    spreads.append((q['ask']-q['bid'])/((q['ask']+q['bid'])/2)*10000)
                    quotes.append({**q,'cts':p.get('cts')})
                    if last_quote_mono is not None:intervals.append((r['receive_mono_ns']-last_quote_mono)/1e6)
                    last_quote_mono=r['receive_mono_ns']
            if topic.startswith(('publicTrade.','kline.')):
                q,reason=book.at(r['receive_mono_ns']);counts['quote_at_market_message_'+(reason or 'usable')]+=1
                if q:age_observations.append(q['age_ms'])
    inputs,reference_stats=reference_inputs(rows)
    window=next((r for r in rows if r['kind']=='window_start'),None)
    expected=[]
    if window and clocks:
        # Conservative constant-offset interval from initial REST sample; drift beyond
        # observed local clock checks is UNKNOWN, not a calibrated UTC accuracy claim.
        lo,hi=clocks[0]['exchange_minus_local_offset_interval_ms'];start=window['payload']['start_wall_ns']/1e6
        a=math.ceil((start+60000+hi)/15000)*15000
        b=math.floor((start+m['configuration']['duration_seconds']*1000+lo)/15000)*15000
        byclose={x['trigger_close_ms']:x for x in inputs}
        for close in range(a,b+1,15000):
            snap=byclose.get(close)
            state='diagnostic_source_proven_postconfirm' if snap and not snap['future_late_trade_invalidations'] else 'unknown_censored'
            expected.append({'trigger_close_ms':close,'state':state,'decision_seq':snap['decision_seq'] if snap else None,
                             'reason':None if state.startswith('diagnostic_source_proven') else 'missing_recording_or_trade_proof_or_late_invalidation'})
    result={'schema_version':1,'recording_id':m['recording_id'],'ledger_manifest_sha256':hashlib.sha256((root/'manifest.json').read_bytes()).hexdigest(),
            'ledger_integrity':'PASS','events':len(rows),'ws_topics':dict(topics),'counters':dict(counts),'bbo_anomalies':dict(book.anomalies),
            'spread_bps':quantiles(spreads),'quote_update_interval_ms':quantiles(intervals),'quote_age_at_market_message_ms':quantiles(age_observations),
            'recorder_receive_to_append_entry_ms':quantiles(materialize),'clock_samples':clocks,'wall_clock_steps_over_100ms':wallsteps,
            'expected_prefixes':expected,'expected_prefix_partition':dict(Counter(x['state'] for x in expected)),
            'expected_grid_clock_assumption':'initial REST constant offset bounds, warmup 60s, fixed window; not native scheduler denominator',
            'recording_gaps':[{'seq':r['seq'],**r['payload']} for r in rows if r['kind']=='recording_gap'],
            'reference':{'scope':'post-minute-confirm code-reference, not native ingestion/queue/delivery','input_snapshots':len(inputs),'coverage_stats':reference_stats},
            'production_queue_latency':None,'production_mtf_latency':None,'precision':None,'recall':None,'profitability':None,
            'assumptions':'fresh BBO max local receive age 2000ms; quotes not fills; no upstream completeness claim'}
    if original and candidate:
        arms={name:engine_reference(path,inputs) for name,path in [('original',original),('candidate',candidate)]}
        semantics={}
        for name,arm in arms.items():
            semantic=[{k:v for k,v in x.items() if k not in ('setup_ns','entry_ns')} for x in arm['outcomes']]
            semantics[name]=digest(semantic)
            result['reference'][name]={'rules':arm['rules'],'source_sha256':arm['source_sha256'],'semantic_sha256':semantics[name],
                'outcomes':arm['outcomes'],'function_positive_snapshots':sum(x['signal'] is not None for x in semantic),
                'unique_frozen_signal_payloads':len({digest(x['signal']) for x in semantic if x['signal'] is not None}),
                'aggregate_setup_elapsed_ms':quantiles([x['setup_ns']/1e6 for x in arm['outcomes']]),
                'entry_phase_elapsed_ms':quantiles([x['entry_ns']/1e6 for x in arm['outcomes']])}
        pairs=[]
        for name,arm in arms.items():
            for o in arm['outcomes']:
                if not o['signal']:continue
                book=BBO()
                for r in rows:
                    if r['seq']>o['decision_seq']:break
                    if r['kind'] in ('stream_reset','stream_error','stream_end'):book.invalidate()
                    if r['kind']=='ws_message' and r['payload'].get('topic','').startswith('orderbook.'):book.apply(r)
                at=next(r for r in rows if r['seq']==o['decision_seq']);q,reason=book.at(at['receive_mono_ns'])
                # Not native stale check: record unknown to prohibit overclaiming paired send comparison.
                pairs.append({'arm':name,'input_sha256':o['input_sha256'],'decision_seq':o['decision_seq'],'signal':o['signal'],
                    'existing_helper_reference':o.get('existing_helper_reference'),'native_send_status':None,'native_send_unknown_reason':'native_pipeline_not_run','quote':q,'quote_unknown_reason':reason,
                    'economics':[executable_rr(o['signal'],q['bid'],q['ask'],entry_fee_bps=f,exit_fee_bps=f,slippage_bps=s,min_rr=arm['rules']['min_rr']) for f in (0,5) for s in (0,2)] if q else []})
        result['shadow_economics']=pairs;result['native_paired_comparisons']=0
        result['native_pairing_conclusion']='NOT_RUN_NATIVE_PIPELINE; no send-vs-RR comparison claim'
    return result,inputs,quotes

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--capture',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    p.add_argument('--original',type=Path);p.add_argument('--candidate',type=Path);a=p.parse_args()
    def deny(*args,**kwargs):raise AssertionError('offline replay forbids network')
    socket.socket.connect=socket.socket.connect_ex=socket.getaddrinfo=deny
    result,inputs,quotes=analyze(a.capture,a.original,a.candidate)
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/'replay-summary.json').write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n')
    (a.output/'reference-inputs.jsonl').write_text(''.join(canonical(x)+'\n' for x in inputs))
    (a.output/'quotes.jsonl').write_text(''.join(canonical(x)+'\n' for x in quotes))
    print(json.dumps({k:result[k] for k in ['recording_id','events','ledger_integrity','native_paired_comparisons'] if k in result}))
