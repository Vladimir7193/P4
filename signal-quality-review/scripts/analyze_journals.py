#!/usr/bin/env python3
"""Read-only audit. No network, orders, model fitting, or inferred trade outcomes."""
import argparse,collections,csv,hashlib,json,statistics
from pathlib import Path
from datetime import datetime,timezone

def utc(t): return datetime.fromtimestamp(t/1000,timezone.utc).isoformat()
def counts(rows,key): return dict(collections.Counter(str(r.get(key)) for r in rows))
def stats(values): return {'min':min(values),'median':statistics.median(values),'max':max(values)}
def main():
 p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 files={k:next(a.inputs.glob(pattern)) for k,pattern in {'observations':'bybit-012*-observations.json','retests':'bybit-012*-retests*.csv','events':'bybit-012*-events.csv'}.items()}
 j=json.loads(files['observations'].read_text());rs=j['records'];rt=list(csv.DictReader(files['retests'].open(encoding='utf-8-sig'),delimiter=';'));ev=list(csv.DictReader(files['events'].open(encoding='utf-8-sig'),delimiter=';'))
 assert len(set(r['id'] for r in rs))==len(rs)
 assert {r['id'] for r in rs}=={r['id'] for r in rt}
 byid={r['id']:r for r in rt};byevent={(r['symbol'],r['tf_minutes'],r['closed_utc']):r for r in ev}
 errors=[];table=[]
 for r in rs:
  s=r['source'];p=s['plan'];e=r.get('evidence',{});c=byid[r['id']]
  assert c['state']==r['state'] and int(c['bars'])==r['bars']
  key=(r['symbol'],r['tf'],utc(r['breakTime']).replace('+00:00','').replace('.000','')+'Z')
  # exports use milliseconds in ISO; normalize rather than string-match.
  found=[v for v in ev if v['symbol']==r['symbol'] and v['tf_minutes']==r['tf'] and datetime.fromisoformat(v['closed_utc'].replace('Z','+00:00')).timestamp()*1000==r['breakTime']]
  assert len(found)==1;v=found[0]
  for csvkey,jsonvalue in [('close',s['bar']['c']),('point0',s['p0']['p']),('point1',s['p1']['p']),('point2',s['p2']['p']),('rr_before_costs',p['rr'])]:
   assert abs(float(v[csvkey])-jsonvalue)<=max(1e-12,abs(jsonvalue)*1e-12)
  assert v['telegram']==s['tg']
  bars=s['bars'];ms=int(r['tf'])*60000
  assert bars[-1]==s['bar']
  assert all(bars[i]['t']-bars[i-1]['t']==ms for i in range(1,len(bars)))
  assert max(b['t'] for b in bars)+ms==r['breakTime']
  price=s['bar']['c'];fee=.00055 # scenario ONLY: 0.055% per side, not actual user fee.
  gain=p['reward']-fee*(price+p['target']);loss=p['risk']+fee*(price+p['sl'])
  table.append({'id':r['id'],'symbol':r['symbol'],'tf':r['tf'],'side':'LONG' if r['d']==1 else 'SHORT','breakout_utc':utc(r['breakTime']),'state':r['state'],'bars':r['bars'],'breakout_detection_delay_sec':(s['detected']-r['breakTime'])/1000,'rr_gross':p['rr'],'risk_pct':100*p['risk']/price,'rr_fee_scenario_0_055_each_side':gain/loss,'flow_available':e.get('available'),'flow_pass':e.get('pass'),'flow_count':e.get('count'),'flow_reason':e.get('reason'),'source_bars_count':len(bars),'source_last_utc':utc(bars[-1]['t']),'event_utc':utc(r['eventTime']) if r['eventTime'] else None})
 confirmed=[r for r in rs if r['state']=='confirmed']
 summary={'version':j['version'],'exported_utc':j['exportedUTC'],'input_manifest':{k:{'name':v.name,'bytes':v.stat().st_size,'sha256':hashlib.sha256(v.read_bytes()).hexdigest()} for k,v in files.items()},'rows':{'observations':len(rs),'retests':len(rt),'events':len(ev),'unique_observations':len(rs)},'states':counts(rs,'state'),'timeframes':counts(rs,'tf'),'directions':counts(rs,'d'),'telegram':counts([r['source'] for r in rs],'tg'),'symbol_count':len({r['symbol'] for r in rs}),'breakout_range_utc':[utc(min(r['breakTime'] for r in rs)),utc(max(r['breakTime'] for r in rs))],'breakout_delay_sec':stats([r['breakout_detection_delay_sec'] for r in table]),'breakouts_detected_after_10s':sum(r['breakout_detection_delay_sec']>10 for r in table),'confirmed_flow':{'n':len(confirmed),'available':sum(bool(r.get('evidence',{}).get('available')) for r in confirmed),'pass':sum(bool(r.get('evidence',{}).get('pass')) for r in confirmed),'reason_counts':dict(collections.Counter(reason for r in confirmed for reason in r.get('evidence',{}).get('reason','').split('; ')))},'rr_gross':stats([r['rr_gross'] for r in table]),'risk_pct':stats([r['risk_pct'] for r in table]),'rr_fee_scenario':{'fee_pct_each_side':.055,'not_actual_fee':True,'below_1_5':sum(r['rr_fee_scenario_0_055_each_side']<1.5 for r in table)},'csv_json_consistency':'12 IDs/state/bars and breakout price, points, RR, telegram matched; all stored source bars end at breakout, no retest replay bars','limitations':['not trades or outcomes','no full base-engine configuration','no full signal universe/rejection denominators','detected is browser clock, no saved exchange offset','no retest detection timestamp or raw flow; missing flow is not negative delta','all saved candles stop at breakout; cannot assess future MFE/MAE, SL/target outcomes']}
 (a.out/'journal-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');(a.out/'observations-normalized.json').write_text(json.dumps(table,ensure_ascii=False,indent=2)+'\n')
 with (a.out/'observations-normalized.csv').open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(table[0]));w.writeheader();w.writerows(table)
 print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
