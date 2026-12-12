"""Reproduce two offline semantic runs; ignore ONLY named wall-elapsed fields."""
import argparse,hashlib,json,subprocess,sys,tempfile
from pathlib import Path
EXCLUDED={'setup_ns','entry_ns','aggregate_setup_elapsed_ms','entry_phase_elapsed_ms'}
def clean(x):
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items() if k not in EXCLUDED}
    if isinstance(x,list):return [clean(v) for v in x]
    return x
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--capture',required=True,type=Path);p.add_argument('--original',required=True,type=Path);p.add_argument('--candidate',required=True,type=Path);a=p.parse_args()
    hashes=[]
    with tempfile.TemporaryDirectory() as t:
        for n in (1,2):
            out=Path(t)/str(n)
            subprocess.run([sys.executable,str(Path(__file__).with_name('replay_public.py')),'--capture',str(a.capture),'--original',str(a.original),'--candidate',str(a.candidate),'--output',str(out)],check=True)
            payload=clean(json.loads((out/'replay-summary.json').read_text()))
            hashes.append(hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest())
    if hashes[0]!=hashes[1]:raise SystemExit('FAIL semantic nondeterminism')
    print(json.dumps({'status':'PASS','semantic_sha256':hashes[0],'excluded_fields':sorted(EXCLUDED)}))
