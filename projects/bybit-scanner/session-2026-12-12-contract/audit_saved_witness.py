"""Read prior E2E JSON; classify bounds without rerunning scanner or filling gaps."""
import argparse,hashlib,json
from pathlib import Path
from shadow_contract import audit_dependency_horizon
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
raw=a.evidence.read_bytes();j=json.loads(raw);rows=[]
for index,case in enumerate(j['cases']):
    for s in case['signals']:
        result=audit_dependency_horizon(trigger_close=s['trigger_close'],decision_at=case['now'],
            max_input_close=s['setup_max_close'],max_input_usable_at=None)
        rows.append({'case_index':index,'mode':case['mode'],'trigger_close':s['trigger_close'],
            'decision_at':case['now'],'setup_max_close':s['setup_max_close'],
            'max_input_usable_at':None,**result})
out={'schema':'saved-e2e-bounds-audit-v1','evidence_sha256':hashlib.sha256(raw).hexdigest(),
     'case_count':len(j['cases']),'signal_count':len(rows),'rows':rows,
     'limits':['Historical saved evidence; no fresh Scanner run.',
               'No complete usable_at revision ledger: decision-time admissibility not proven.',
               'False event bound is necessary-contract violation, not trading loss.']}
a.output.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'cases':len(j['cases']),'signals':len(rows),
    'event_bound_false':sum(r['event_time_ok'] is False for r in rows),
    'decision_bound_unknown':sum(r['decision_time_ok'] is None for r in rows)}))
