"""One-symbol public research logger. Ctrl+C stops; never trades or notifies."""
import argparse
import asyncio
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'research'),str(ROOT/'core')]
import aiohttp
from live_bridge import Bridge,Ledger,LiveScanner,PublicClient,monitor,valid_symbol

async def run(symbol,seconds,output):
    if not valid_symbol(symbol):raise ValueError('invalid_USDT_symbol')
    proxy=os.environ.get('P4_PROXY_HTTP') or None
    if proxy and urlsplit(proxy).scheme not in ('http','https'):raise ValueError('proxy_scheme_must_be_http')
    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]
    folder=output/run_id;folder.mkdir(parents=True,exist_ok=False)
    metadata=dict(schema=1,run_id=run_id,symbol=symbol,started_utc=datetime.now(timezone.utc).isoformat(),
        clean_end=False,scope='LIVE_PUBLIC_CANDIDATE_CORE_SHADOW_NO_TRADES_NO_NOTIFICATIONS',
        python=sys.version.split()[0],aiohttp=aiohttp.__version__,warmup_minutes=4500,warmup_fine_bars=240,
        source_sha256={str(p.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()
                       for sub in ('research','core') for p in (ROOT/sub).glob('*.py')})
    meta=folder/'run.json';meta.write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    ledger=Ledger(folder/'inputs')
    s=LiveScanner(folder/'state',folder/'audit.jsonl',symbol=symbol);s.ledger=ledger
    stop=asyncio.Event();tasks=[];clean=False
    print('Session:',folder,flush=True)
    print('Public research only; minimum one uninterrupted hour fine warmup after ACK/reset.',flush=True)
    try:
        async with aiohttp.ClientSession(trust_env=False,headers={'User-Agent':'P4-Research-Public/1.0'}) as session:
            client=PublicClient(session,s,ledger,proxy)
            await client.get('/v5/market/time')
            if not s.synchronized():raise RuntimeError('clock_not_certified')
            await s.start_core()
            bridge=Bridge(s,ledger,symbol)
            tasks=[asyncio.create_task(bridge.run(client,stop)),asyncio.create_task(monitor(s,client,stop))]
            async def deadline():
                if seconds>0:await asyncio.sleep(seconds);stop.set()
                else:await stop.wait()
            tasks.append(asyncio.create_task(deadline()))
            done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
            for task in done:task.result()
            clean=True
    except asyncio.CancelledError:
        clean=True
        raise
    except Exception as exc:
        # Never print exception text/URLs/headers; proxy credentials might be present.
        metadata['failure_type']=type(exc).__name__
        print('Stopped safely:',type(exc).__name__,'(details intentionally redacted)',flush=True)
        raise RuntimeError('public_research_run_failed') from None
    finally:
        stop.set()
        for t in tasks:t.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        try:await s.close()
        finally:
            ledger.close()
            metadata.update(clean_end=clean,ended_utc=datetime.now(timezone.utc).isoformat(),
                            input_events=ledger.seq)
            meta.write_text(json.dumps(metadata,indent=2),encoding='utf-8')
            print('Results saved:',folder,flush=True)
    return folder

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--symbol',default='BTCUSDT');p.add_argument('--seconds',type=int,default=0,
        help='0=continuous; bounded smoke does not complete strategy warmup')
    p.add_argument('--output',type=Path,default=ROOT/'runs');a=p.parse_args()
    if a.seconds<0:p.error('seconds must be nonnegative')
    try:asyncio.run(run(a.symbol,a.seconds,a.output.resolve()))
    except KeyboardInterrupt:print('Stopped by operator.',flush=True)
    except Exception:print('Run failed. Check run.json/status.json; no secrets are printed.');return 1
    return 0
if __name__=='__main__':sys.exit(main())
