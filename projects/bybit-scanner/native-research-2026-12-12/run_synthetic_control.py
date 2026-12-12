"""Reproducible synthetic positive witness; NOT historical/live signal data."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import platform
import shutil
import aiohttp
from test_research import NativeResearch

async def run(output):
    output.mkdir(parents=True,exist_ok=False)
    results=[]
    for method in ('test_positive_real_detector_worker_and_paired_rr','test_positive_native_trade_finalizer_to_worker'):
        case=NativeResearch(method)
        await case.asyncSetUp()
        try:
            await getattr(case,method)()
            # Stop actual tasks before freezing artifact, include shutdown records.
            await case.s.close()
            audit=case.root/'audit.jsonl'
            shutil.copyfile(audit,output/(method+'.jsonl'))
            rows=[json.loads(x) for x in audit.read_text().splitlines()]
            paired=[x for x in rows if x['kind']=='shadow_pair']
            pairs=[]
            for p in paired:
                t=p['ticket_id']; related=[r for r in rows if r.get('ticket_id')==t]
                times={r['kind']:r['local_mono_ns'] for r in related}
                delta=lambda a,b:(times[b]-times[a])/1e6 if a in times and b in times else None
                pairs.append(dict(baseline_eligible=p['baseline_eligible'],economics=p['economics'],
                    admission_to_worker_ms=delta('admission','worker_start'),
                    detector_elapsed_ms=delta('detector_start','detector_end'),
                    worker_to_shadow_ms=delta('worker_start','shadow_pair'),mtf_ms=None,notification_ms=None))
            results.append(dict(control=method,rows=len(rows),pairs=pairs,audit_sha256=hashlib.sha256(audit.read_bytes()).hexdigest()))
        finally: case.tmp.cleanup()
    sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.glob('*.py')}
    (output/'summary.json').write_text(json.dumps(dict(scope='SYNTHETIC_NATIVE_CORE_CONFORMANCE_NOT_MARKET',
        python=platform.python_version(),aiohttp=aiohttp.__version__,timings='local execution incl fsync instrumentation overhead; no live SLA',
        source_sha256=sources,controls=results),indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    asyncio.run(run(p.parse_args().output))
