"""Run AFTER passing tests, with SCANNER_ISOLATED_ROOT and PYTHONPATH set.
Synthetic byte sizes/timing are not production latency/storage estimates.
"""
import asyncio, gzip, hashlib, json, os, platform, statistics, time
from pathlib import Path
from engine import Candle, aggregate
from harness import load_harness
from mtf_replay import capture, replay, canonical
from test_g1g2 import candidate, G2Tests, ALG, MIN, SYMBOL, ROOT
from test_mtf_liquidity import fixture, history

async def main():
    out=Path(os.environ['G1G2_RESULTS']);out.mkdir(parents=True,exist_ok=True)
    h,p,prefix,ident=candidate(clock=13*86400000+15*MIN+3000,count=15)
    m=h.minutes[SYMBOL];seven=aggregate(m,7,'utc_day');h.db.close()
    g1={'fixture':'fresh contiguous 1m, day13 00:15:03 UTC elapsed epoch',
        'reference_1m':{'open_at':m[-1].t,'close_at':m[-1].t+MIN,'price':m[-1].c},
        'setup_7m':{'open_at':seven[-1].t,'close_at':seven[-1].t+7*MIN,'price':seven[-1].c},
        'payload_mtf_reference_price':p['mtf_reference_price'],
        'payload_observed_bar_close_at':p['observed_times']['bar_close_at'],
        'detected_at':p['time']}
    # Compute all minute suffixes near a UTC boundary, not a market sample.
    boundary=[]
    for count in range(1435,1448):
        bars=[Candle(i*MIN,100,101,99,100) for i in range(count)]
        boundary.append({'minute_close':count,'utc_day_gap_minutes':(bars[-1].t+MIN-(aggregate(bars,7,'utc_day')[-1].t+7*MIN))//MIN,
            'epoch_gap_minutes':(bars[-1].t+MIN-(aggregate(bars,7,'epoch')[-1].t+7*MIN))//MIN})
    helper=G2Tests();base,pbase,cbase=await helper.make()
    _,now=fixture();alt,palt,calt=await helper.make([Candle(now-18000,100,102,80,100)])
    assert pbase==palt
    for name,(snap,result) in [('baseline',cbase[0]),('changed-recent-15s',calt[0])]:
        (out/(name+'-snapshot.json')).write_text(canonical(snap)+'\n')
        (out/(name+'-result.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    sizes=[]
    for n in (80,600):
        hs={tf:history(tf,count=n,end=800*3600000) for tf in (60,240)}
        for recent_n in (0,600,3000):
            end=800*3600000;recent=[Candle(end-(recent_n-i)*15000,100.123456789,102.123456789,98.123456789,100.123456789) for i in range(recent_n)]
            snap=capture(hs,90,'long',end+3000,recent,ALG)
            raw=canonical(snap).encode();sizes.append({'native_bars_each_tf':n,'recent_count':recent_n,'json_bytes':len(raw),'gzip_bytes':len(gzip.compress(raw,mtime=0))})
    _,hashes=load_harness(ROOT)
    report={'scope':'synthetic method-level diagnostics; no production integration or quality evaluation',
        'python':platform.python_version(),'intended_baseline_zip_sha256_not_verified_by_this_report':'cc5ea2a5628a15d10ceedfb2a4aa2a703713484ad27f440de2d2dfcf2bc462ca',
        'intended_restored_branch_head_not_verified_by_this_report':'dabbb9f742d9693eb4c0820b0a96fb09ba255049','method_source_sha256':hashes,
        'algorithm_sha256':ALG,'observed_dependency_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ('server.py','engine.py','event_contract.py','manual_timeframes.py','mtf_liquidity.py','p3_assessment.py','divergence.py','test_mtf_liquidity.py')},'g1':g1,'midnight_synthetic_boundaries':boundary,
        'g2_same_prefix':{'input_prefix_sha256':base['provenance']['input_prefix_hash'],
            'before':base['mtf_liquidity']['status'],'changed_only_unfrozen_recent_15s':alt['mtf_liquidity']['status'],
            'snapshots_differ':cbase[0][0]['snapshot_sha256']!=calt[0][0]['snapshot_sha256']},
        'snapshot_size_synthetic_only':sizes}
    (out/'diagnostic-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))
asyncio.run(main())
