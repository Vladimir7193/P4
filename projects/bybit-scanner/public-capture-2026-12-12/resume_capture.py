"""Recover interrupted capture ONLY inside its pre-existing fixed monotonic window.
Records gap + process restart. Does not start a new outcome-selected market window.
"""
import argparse,hashlib,json,os,time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit,unquote
import requests,websocket
from capture_public import Ledger,clocks,canonical,WS

def resume(root,segment_seconds):
    files=sorted(root.glob('ledger-*.jsonl'));rows=[json.loads(x) for f in files for x in f.read_bytes().splitlines()]
    first=rows[0];window=next(r for r in rows if r['kind']=='window_start');config=first['payload'];end=window['payload']['end_mono_ns']
    start=clocks();ledger=Ledger(root,first['session_id']);ledger.seq=len(rows);ledger.chunk=len(files)
    ledger.total=sum(p.stat().st_size for p in files);ledger.counts=Counter(r['kind'] for r in rows)
    ledger.append('recording_gap',{'reason':'clean_segment_continuation' if rows[-1]['kind']=='segment_end' else 'previous_recorder_process_terminated_without_capture_end',
        'from_receive_mono_ns':rows[-1]['receive_mono_ns'],'until_receive_mono_ns':start['mono_ns'],
        'duration_ms':(start['mono_ns']-rows[-1]['receive_mono_ns'])/1e6,
        'unknown_reason':'no_market_data_received_or_materialized_in_gap','clock_domain':'same_sandbox_kernel_monotonic'},received=start)
    stop='duration_complete' if start['mono_ns']>=end else 'segment_boundary';ws=None
    attempt=sum(r['kind']=='stream_reset' for r in rows)+1;transport=f'ws-{attempt}'
    if attempt>config['max_connections'] and start['mono_ns']<end:stop='connections_exhausted'
    ledger.append('source_code',{'transport_session':transport,'recovery_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'previous_recovery_sha256':hashlib.sha256((Path(__file__).parent/'resume_capture_v1.py').read_bytes()).hexdigest()})
    try:
        if start['mono_ns']<end and attempt<=config['max_connections']:
            p=urlsplit(os.environ['BYBIT_CAPTURE_PROXY']);opts={'http_proxy_host':p.hostname,'http_proxy_port':p.port,
                'http_proxy_auth':(unquote(p.username or ''),unquote(p.password or '')),'proxy_type':'http','timeout':2}
            ledger.append('stream_reset',{'reason':'recorder_process_restart','attempt':attempt},transport=transport)
            ws=websocket.create_connection(WS,**opts);ws.send(canonical({'op':'subscribe','args':config['topics'],'req_id':'capture-topics'}))
            ledger.append('subscribe_sent',{'topics':config['topics']},transport=transport);ping=time.monotonic()
            limit=min(end,time.monotonic_ns()+segment_seconds*10**9)
            while time.monotonic_ns()<limit:
                if ledger.total>=config['max_ledger_bytes'] or ledger.counts['ws_message']>=config['max_messages']:stop='capture_cap';break
                if time.monotonic()-ping>20:ws.send('{"op":"ping"}');ping=time.monotonic();ledger.append('ping_sent',{},transport=transport)
                ws.settimeout(max(.001,min(2,(limit-time.monotonic_ns())/1e9)))
                try:raw=ws.recv();received=clocks()
                except websocket.WebSocketTimeoutException:continue
                if not raw:raise EOFError()
                try:p=json.loads(raw)
                except ValueError:ledger.append('parse_error',{'message_bytes':len(raw)},received=received,transport=transport);continue
                ledger.append('ws_message',p,received=received,transport=transport)
            if time.monotonic_ns()>=end:stop='duration_complete'
    except Exception as exc:ledger.append('stream_error',{'error_class':type(exc).__name__},transport=transport);stop='stream_error'
    finally:
        if ws:
            try:ws.close(timeout=1)
            except Exception:pass
        ledger.append('stream_end',{'reason':stop},transport=transport)
        terminal=stop!='segment_boundary'
        ledger.append('capture_end' if terminal else 'segment_end',{'reason':stop,'recording_gaps_present':True,'upstream_drops':'unknown'})
        ledger.close()
        manifest={'schema_version':1,'recording_id':first['session_id'],'configuration':config,
            'window_start_wall_ns':window['payload']['start_wall_ns'],'stop_reason':stop,'terminal':terminal,
            'ws_messages':ledger.counts['ws_message'],'events':ledger.seq,'counts':dict(ledger.counts),
            'recorder_sha256':hashlib.sha256((Path(__file__).parent/'capture_public.py').read_bytes()).hexdigest(),
            'recovery_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'files':{p.name:{'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size} for p in sorted(root.glob('ledger-*.jsonl'))},
            'capture_scope':'interrupted fixed-window smoke; recording gaps; no native paired validity'}
        (root/'manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
        print(json.dumps({'stop_reason':stop,'events':ledger.seq,'messages':ledger.counts['ws_message'],'remaining_window_seconds':max(0,(end-time.monotonic_ns())/1e9)}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--capture',type=Path,required=True);p.add_argument('--segment-seconds',type=int,default=105);a=p.parse_args()
    if not 1<=a.segment_seconds<=105:raise SystemExit('segment safety bound')
    resume(a.capture,a.segment_seconds)
