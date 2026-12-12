"""Public-only bounded Bybit normalized parsed-payload capture (v2). Credentials only via BYBIT_CAPTURE_PROXY env.
Requires requests and websocket-client. Never imports/starts Scanner.
"""
import argparse, hashlib, json, os, time, uuid
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit, unquote
import requests
import websocket

BASE='https://api.bybit.com'
WS='wss://stream.bybit.com/v5/public/linear'

def clocks():
    return {'wall_ns': time.time_ns(), 'mono_ns': time.monotonic_ns()}

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False)

class Ledger:
    def __init__(self, root, session):
        self.root=root; self.session=session; self.seq=0; self.total=0
        self.f=None; self.chunk=0; self.size=0; self.counts=Counter()
    def append(self, kind, payload, *, received=None, transport=None, request=None):
        received=received or clocks(); usable=clocks(); self.seq+=1
        raw=canonical(payload)
        row={'schema_version':1,'seq':self.seq,'session_id':self.session,
             'transport_session':transport,'kind':kind,
             'receive_wall_ns':received['wall_ns'],'receive_mono_ns':received['mono_ns'],
             'recorder_usable_wall_ns':usable['wall_ns'],'recorder_usable_mono_ns':usable['mono_ns'],
             'scanner_usable_mono_ns':None,'scanner_usability_reason':'not_running_scanner',
             'exchange_ms':payload.get('ts',payload.get('time')) if isinstance(payload,dict) else None,
             'request':request,'payload':payload,'payload_sha256':hashlib.sha256(raw.encode()).hexdigest()}
        line=(canonical(row)+'\n').encode()
        if self.f is None or self.size+len(line)>1024*1024:
            if self.f:self.f.close()
            self.chunk+=1; self.size=0; self.f=open(self.root/f'ledger-{self.chunk:03}.jsonl','wb')
        self.f.write(line); self.f.flush(); self.size+=len(line); self.total+=len(line)
        self.counts[kind]+=1
        return row
    def close(self):
        if self.f:self.f.close()

def run(a):
    root=a.output; root.mkdir(parents=True,exist_ok=False)
    session='capture-'+uuid.uuid4().hex[:12]; ledger=Ledger(root,session)
    proxy=os.environ.get('BYBIT_CAPTURE_PROXY'); http=requests.Session();http.trust_env=False
    if proxy:http.proxies={'http':proxy,'https':proxy}
    config={'symbol':a.symbol,'category':'linear','duration_seconds':a.seconds,
            'diagnostic_warmup_seconds':60,'max_messages':100000,'max_ledger_bytes':32*1024*1024,
            'max_connections':3,'topics':[f'orderbook.1.{a.symbol}',f'publicTrade.{a.symbol}',f'kline.1.{a.symbol}'],
            'quote_freshness_ms':2000,'proxy_used':bool(proxy),'trading':False,'scanner_running':False}
    ledger.append('capture_start',config)
    def rest(path,params):
        begin=clocks()
        try:
            response=http.get(BASE+path,params=params,timeout=(10,15)); received=clocks()
            try:body=response.json()
            except ValueError:body={'unparsed_response':True,'response_bytes':len(response.content)}
            ledger.append('rest_reply',{'path':path,'params':params,'status':response.status_code,'body':body},
                          received=received,request={'started_wall_ns':begin['wall_ns'],'started_mono_ns':begin['mono_ns']})
            return response.status_code==200 and body.get('retCode')==0
        except Exception as exc:
            ledger.append('rest_error',{'path':path,'error_class':type(exc).__name__},request=begin)
            return False
    rest('/v5/market/time',{})
    rest('/v5/market/instruments-info',{'category':'linear','symbol':a.symbol})
    rest('/v5/market/kline',{'category':'linear','symbol':a.symbol,'interval':'1','limit':1000})
    wsopts={'timeout':2,'enable_multithread':False}
    if proxy:
        p=urlsplit(proxy)
        if p.scheme not in ('http','socks5','socks5h'):raise ValueError('unsupported proxy scheme')
        wsopts.update(http_proxy_host=p.hostname,http_proxy_port=p.port,
                      proxy_type='http' if p.scheme=='http' else p.scheme,
                      http_proxy_auth=(unquote(p.username or ''),unquote(p.password or '')))
    start=None; deadline=None; count=0; stop='connections_exhausted'; start_wall=None
    try:
        for attempt in range(1,4):
            if deadline and time.monotonic()>=deadline:break
            transport=f'ws-{attempt}'; ws=None
            ledger.append('stream_reset',{'reason':'initial_connect' if attempt==1 else 'reconnect','attempt':attempt},transport=transport)
            try:
                ws=websocket.create_connection(WS,**wsopts)
                if start is None:
                    c=clocks();start=time.monotonic();deadline=start+a.seconds;start_wall=c['wall_ns']
                    ledger.append('window_start',{'start_wall_ns':start_wall,'end_mono_ns':c['mono_ns']+a.seconds*10**9,
                                  'evaluation_start_mono_ns':c['mono_ns']+60*10**9},received=c,transport=transport)
                ws.send(canonical({'op':'subscribe','args':config['topics'],'req_id':'capture-topics'}))
                ledger.append('subscribe_sent',{'topics':config['topics']},transport=transport)
                ping=time.monotonic()
                while time.monotonic()<deadline:
                    if count>=100000 or ledger.total>=32*1024*1024:stop='capture_cap';break
                    if time.monotonic()-ping>=20:
                        ws.send('{"op":"ping"}');ping=time.monotonic()
                        ledger.append('ping_sent',{},transport=transport)
                    ws.settimeout(max(.001,min(2,deadline-time.monotonic())))
                    try:raw=ws.recv(); received=clocks()
                    except websocket.WebSocketTimeoutException:continue
                    if not raw:raise EOFError()
                    count+=1
                    try:payload=json.loads(raw)
                    except (ValueError,TypeError):
                        ledger.append('parse_error',{'message_bytes':len(raw)},received=received,transport=transport);continue
                    ledger.append('ws_message' if received['mono_ns']<int(deadline*1e9) else 'ws_message_outside_window',payload,received=received,transport=transport)
                if stop=='capture_cap':break
                if time.monotonic()>=deadline:stop='duration_complete';break
            except Exception as exc:
                ledger.append('stream_error',{'error_class':type(exc).__name__},transport=transport)
            finally:
                if ws:
                    try:ws.close(timeout=1)
                    except Exception:pass
                ledger.append('stream_end',{'reason':stop},transport=transport)
            if deadline and time.monotonic()<deadline:time.sleep(min(2,max(0,deadline-time.monotonic())))
        rest('/v5/market/time',{})
    finally:
        ledger.append('capture_end',{'reason':stop,'ws_messages':count,'application_drops_detected':0,
                      'upstream_drops':'unknown','backpressure':'synchronous_writer_no_app_queue'})
        ledger.close();http.close()
        files={p.name:{'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size}
               for p in sorted(root.glob('ledger-*.jsonl'))}
        manifest={'schema_version':1,'recording_id':session,'configuration':config,'window_start_wall_ns':start_wall,
                  'stop_reason':stop,'ws_messages':count,'events':ledger.seq,'counts':dict(ledger.counts),'files':files,
                  'recorder_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  'capture_scope':'public raw receive-order smoke; not native scanner replay or fills'}
        (root/'manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
        print(json.dumps({'stop_reason':stop,'events':ledger.seq,'ws_messages':count,'chunks':len(files)}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path)
    p.add_argument('--seconds',default=360,type=int);p.add_argument('--symbol',default='BTCUSDT',choices=['BTCUSDT'])
    a=p.parse_args()
    if not 1<=a.seconds<=360:raise SystemExit('duration outside safety bound')
    run(a)
