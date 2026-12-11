"""Synthetic local SQLite benchmark; NOT live capacity or latency evidence."""
import json, random, sqlite3, statistics, tempfile, time
from pathlib import Path
from types import SimpleNamespace as Bar
import mtf_snapshot as s
from mtf_liquidity import analyze_liquidity

def pct(xs,q):return sorted(xs)[round((len(xs)-1)*q)]
def bars(count,step,end,rng):
    price=100;out=[]
    for i in range(count):
        close=price+rng.uniform(-.1,.1)
        out.append(Bar(t=end-(count-i)*step,o=price,h=max(price,close)+rng.uniform(.01,.2),l=min(price,close)-rng.uniform(.01,.2),c=close))
        price=close
    return out

def run(mode,native,recent_count,n=30):
    rng=random.Random(112026);end=320*3600000;now=end+3000
    h={tf:bars(native,tf*60000,end,rng) for tf in (60,240)}
    recent=bars(recent_count,15000,end,rng);sources=[{'source':'seconds_cache','duration_ms':15000}]*len(recent)
    result=analyze_liquidity(h,100,'long',now,recent)
    times={};sizes={}
    for recording in (False,True):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'bench.db';db=sqlite3.connect(path)
            db.execute('PRAGMA journal_mode='+mode);db.execute('PRAGMA synchronous=FULL')
            for t in ('signals','manual_candidates'):db.execute(f'CREATE TABLE {t}(id INTEGER PRIMARY KEY,payload TEXT)')
            if recording:s.init_schema(db)
            for i in range(n):db.execute('INSERT INTO signals VALUES(?,?)',(i,'{}'))
            db.commit();elapsed=[];phases={k:[] for k in ('capture_ms','detach_ms','envelope_ms','persist_commit_ms')}
            size=0;retained=0
            for i in range(n):
                start=time.perf_counter_ns();p=start
                if recording:
                    snap=s.capture(h,100,'long',now,recent,reference=None,acquisition={},recent_sources=sources,captured_at=now)
                    q=time.perf_counter_ns();phases['capture_ms'].append((q-p)/1e6);p=q
                    s.call_arguments(snap)
                    q=time.perf_counter_ns();phases['detach_ms'].append((q-p)/1e6);p=q
                    e=s.assessment(snap,result,'calculated',completed_at=now)
                    q=time.perf_counter_ns();phases['envelope_ms'].append((q-p)/1e6);p=q
                    output=s.persist(db,'signals',i,{'mtf_liquidity':result},e);db.commit()
                    retained+=output['mtf_assessment']['capture']=='stored_subject_to_retention'
                    size=len(s.canonical(e).encode())
                else:
                    db.execute('UPDATE signals SET payload=? WHERE id=?',(json.dumps({'mtf_liquidity':result},ensure_ascii=False),i));db.commit()
                stop=time.perf_counter_ns();elapsed.append((stop-start)/1e6)
                if recording:phases['persist_commit_ms'].append((stop-p)/1e6)
            label='recording' if recording else 'baseline_result_update_commit'
            times[label]={'n':n,'p50_ms':pct(elapsed,.5),'p95_ms':pct(elapsed,.95)}
            if recording:times['recording_phase_p50_ms']={k:pct(v,.5) for k,v in phases.items()}
            sizes[label]={x.name:x.stat().st_size for x in Path(d).iterdir()}
            if recording:times.update(assessment_json_bytes=size,retained_rows=retained)
            db.close()
    return {'journal_mode':mode,'synchronous':'FULL','native_per_tf':native,'recent':recent_count,'times':times,'files_before_close_bytes':sizes}
if __name__=='__main__':
    import platform
    print(json.dumps({'scope':'synthetic random walk; temp filesystem; formula time EXCLUDED and unchanged; capture/detach/envelope/persist+commit measured; no Scanner scheduling/load/live I/O; no product capacity forecast', 'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,'policy':{'max_rows':s.MAX_ROWS,'max_payload_bytes':s.MAX_PAYLOAD_BYTES},'runs':[run(m,n,r) for m in ('DELETE','WAL') for n,r in ((80,0),(600,3000))]},indent=2))
