"""Export only research runs, not env/proxy/venv or unrelated files."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import zipfile
ROOT=Path(__file__).resolve().parent

def export(root=ROOT):
    runs=root/'runs';out=root/'exports';out.mkdir(exist_ok=True)
    if not runs.exists():raise ValueError('No runs yet')
    target=out/('P4-results-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.zip')
    # User should stop logger first, otherwise SQLite/current JSONL may be changing.
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        files=[p for p in runs.rglob('*') if p.is_file() and not p.is_symlink()]
        for p in files:
            rel=p.relative_to(runs)
            if len(rel.parts)<2:continue
            if p.name in ('settings.json','status.tmp'):continue
            z.write(p,'runs/'+str(rel).replace('\\','/'))
        z.writestr('EXPORT-NOTE.txt','Research only. Check clean_end in run.json, hashes, gaps and warmup. No trading/notification claims.\n')
    digest=hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix('.zip.sha256').write_text(digest+'  '+target.name+'\n',encoding='ascii')
    print(target);print('SHA256',digest)
    return target
if __name__=='__main__':export()
