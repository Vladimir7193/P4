"""Synthetic paired real-Scanner evaluation, NOT user runtime/live comparison.
No notifier/start/network; controlled snapshot injection skips ingress/finalizer.
Run from repo: python THIS --repo . --output /tmp/paired.json
"""
import argparse,asyncio,copy,hashlib,importlib.util,json,pathlib,socket,sys,tempfile,time,zipfile
from dataclasses import replace
from unittest.mock import patch

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def deny(*a,**k):raise AssertionError('network forbidden')

async def run(root,out,profile):
    helper=load(root/'projects/bybit-scanner/session-2026-12-12-e2e/e2e_boundary_controls.py','pinned_prepare')
    with tempfile.TemporaryDirectory() as td:
        dest=pathlib.Path(td); hashes=helper.prepare(root,dest)
        if profile=='archive':
            for p in dest.glob('*.py'):p.unlink()
            with zipfile.ZipFile(root/'Bybit-Scanner-MTF-Liquidity-Alerts-2026-12-03.zip') as z:
                for n in z.namelist():
                    if n.count('/')==1 and n.endswith('.py'):(dest/pathlib.Path(n).name).write_bytes(z.read(n))
            hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.glob('*.py')}
        sys.path.insert(0,str(dest))
        import engine,server
        from test_engine_release import complete_market,STEP
        _,fine=complete_market();split=105*28
        prefix=fine[:split]+[engine.Candle(105*STEP+i*15000,85,85,85,85,1) for i in range(23)]+[replace(c,t=c.t+345000) for c in fine[split:]]
        T=prefix[-1].t+15000;D=T+16000
        full=prefix+[engine.Candle(T,84.28,84.3,84.28,84.28,1)]
        minutes=[]
        for i in range(0,len(full),4):
            g=full[i:i+4];assert len(g)==4
            minutes.append(engine.Candle(g[0].t,g[0].o,max(c.h for c in g),min(c.l for c in g),g[-1].c,sum(c.v for c in g)))
        # Synthetic availability declaration, NOT measured exchange arrival.
        assert all(c.t+60000<=D for c in minutes) and T+3000<=D
        rows=[]
        with patch.object(socket.socket,'connect',deny),patch.object(socket,'create_connection',deny),patch.object(socket,'getaddrinfo',deny):
            for arm,event_cutoff in [('current',D),('unified_trigger',T)]:
                folder=dest/arm;folder.mkdir()
                with patch.object(server,'ROOT',folder):s=server.Scanner(folder)
                symbol='TESTUSDT';s.now=lambda:D;s.offset=0;s.last_sync=time.monotonic()
                s.symbols=[symbol];s.ready.add(symbol);s.allowed_from[symbol]=0
                s.config['scan_enabled']=True;s.config['telegram_enabled']=False;s.config['manual_candidates_enabled']=False
                # Immutable selected snapshots injected; no claim to test feed/queue.
                selected=[c for c in minutes if c.t+60000<=event_cutoff]
                s.minutes[symbol]=copy.deepcopy(selected);s.seconds[symbol]=copy.deepcopy(prefix)
                await s.evaluate_async(symbol)
                saved=s.db.execute('SELECT payload,delivery FROM signals').fetchall()
                assert len(saved)==1,(arm,s.reasons,s.runtime_errors)
                payload=json.loads(saved[0][0]);assert saved[0][1]=='off' and s.runtime_errors==0
                setup=server.Scanner.calculate_snapshot(selected,prefix,s.config['rules'],None)[1][0]
                rows.append({'arm':arm,'trigger_close':T,'decision_at':D,'minute_max_close':selected[-1].t+60000,
                             'setup_max_close':payload.get('setup_last_complete_bar_close_at',engine.aggregate(selected,7,s.config['rules']['anchor_7m'])[-1].t+7*60000),'atr':setup['atr'],
                             'entry':payload['entry'],'stop':payload['stop'],'target':payload['target'],'rr':payload['rr'],
                             'setup_id':payload['setup_id'],'waves':payload['waves_7m'],'line':payload['line_15s'],
                             'delivery':saved[0][1],'runtime_errors':s.runtime_errors})
                s.db.close()
        a,b=rows;assert a['setup_id']==b['setup_id'] and a['waves']==b['waves'] and a['line']==b['line']
        assert a['stop']!=b['stop'];assert a['setup_max_close']>T>=b['setup_max_close']
        result={'schema':'synthetic-paired-real-evaluate-v1','source_profile':profile,'source_hashes':hashes,'rows':rows,
                'delta_current_minus_unified':{k:a[k]-b[k] for k in ['atr','stop','rr']},
                'limits':['Synthetic source fixture; no user build/config or real availability ledger.',
                'Minutes assumed usable at close; trigger assumed usable close+3000ms; both arms same synthetic D.',
                'Real Scanner constructor/evaluate_async/calculate_snapshot/evaluate/freeze/SQLite; direct snapshot injection skips ingress/finalizer/queue.',
                'No notifier, start, websocket, REST or transport; telegram disabled, external sockets/DNS denied.',
                'One fixed boundary example; not frequency, latency, coverage, fill or profitability.']}
        out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result['delta_current_minus_unified']))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--profile',choices=['archive','overlay'],default='archive');p.add_argument('--repo',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args();asyncio.run(run(a.repo.resolve(),a.output,a.profile))
