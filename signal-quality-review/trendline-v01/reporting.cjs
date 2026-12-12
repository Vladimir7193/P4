'use strict';
// Descriptive synthetic reporting only. No portfolio returns or live latency.
const {ARMS}=require('./event-ledger');
const TERMINALS=['outcome','unknown','right_censored','unfilled'];
const leg=e=>e.seriesId+'/'+e.legKey;
const version=e=>JSON.stringify([leg(e),e.payload.p0?.t,e.payload.p1?.t,e.payload.p2?.t,e.payload.confirmed]);
function distribution(xs){if(xs.some(x=>!Number.isFinite(x)))throw Error('nonfinite_report_metric');const a=[...xs].sort((x,y)=>x-y),n=a.length;return {n,mean:n?a.reduce((s,x)=>s+x,0)/n:null,min:n?a[0]:null,median:n?(a[Math.floor((n-1)/2)]+a[Math.ceil((n-1)/2)])/2:null,max:n?a[n-1]:null};}
function report(events,ms){
 const arms={};
 for(const arm of ARMS){const es=events.filter(e=>e.arm===arm),counts={},outcomes=es.filter(e=>e.type==='outcome');for(const e of es)counts[e.type]=(counts[e.type]||0)+1;
  for(const e of outcomes)for(const k of ['grossR','netR'])if(!Number.isFinite(e.payload[k]))throw Error('missing_resolved_metric');
  const eligible=es.filter(e=>['context_eligible','native_candidate'].includes(e.type)),unique=new Set(eligible.map(leg));
  let lifecycle;
  if(['T1','H1'].includes(arm)){
   const armed=counts.setup_armed||0,rejected=counts.setup_rejected||0,signalled=counts.signal||0,cancelled=counts.setup_cancelled||0,stillActive=armed-signalled-cancelled;
   if(eligible.length!==armed+rejected||stillActive<0)throw Error('accounting_first_p2');
   lifecycle={unit:'first_eligible_leg',eligible:eligible.length,armed,rejected,signalled,cancelled,stillActive};
  }else{
   const candidates=es.filter(e=>e.type==='native_candidate'),states=candidates.map(e=>{const related=es.filter(x=>version(x)===version(e));const terminal=related.filter(x=>['signal','setup_cancelled','native_plan_rejected'].includes(x.type));if(terminal.length>1)throw Error('accounting_native_multiple_terminal');return terminal[0]?.type??(related.some(x=>x.type==='native_active')?'native_active':'unaccounted');});
   const byState={};for(const s of states)byState[s]=(byState[s]||0)+1;if(byState.unaccounted)throw Error('accounting_native_unaccounted');
   lifecycle={unit:'native_candidate_version',candidateVersions:candidates.length,uniqueNativeLegs:unique.size,byState,notComparableToFirstP2:true,preHorizontalRejects:'not observed; aggregate native rejects include LONG/SHORT'};
  }
  if(arm!=='baseline_native'&&((counts.signal||0)!==(counts.fill||0)+(counts.unfilled||0)||(counts.fill||0)!==(counts.outcome||0)+(counts.unknown||0)+(counts.right_censored||0)))throw Error('accounting_execution');
  const signalled=es.filter(e=>e.type==='signal'),armDelays=eligible.filter(e=>e.payload.p2).map(e=>(e.eventAt-(e.payload.p2.t+ms))/ms),signalDelays=signalled.map(e=>(e.eventAt-(e.payload.armedAt??(e.payload.confirmed+ms)))/ms);
  const grossR=distribution(outcomes.map(e=>e.payload.grossR)),netR=distribution(outcomes.map(e=>e.payload.netR));
  arms[arm]={signalType:es[0]?.signalType??({T1:'trendline_v01',H1:'horizontal_matched',H0:'horizontal_research',baseline_native:'baseline_native'})[arm],counts,reasons:es.reduce((r,e)=>{if(e.reason)r[e.reason]=(r[e.reason]||0)+1;return r;},{}),uniqueEligibleLegs:unique.size,denominator:lifecycle,resolved:outcomes.length,ambiguous:outcomes.filter(e=>e.payload.ambiguous).length,meanGrossR:grossR.mean,meanNetR:netR.mean,distribution:{grossR,netR},delays:{unit:'bars',armingFromP2Close:distribution(armDelays),signalFromArmingClose:distribution(signalDelays),liveReceiveLatency:null,reason:'historical_receive_times_unavailable'},excursions:{mae:null,mfe:null,reason:'not_measured_intrabar_order_unknown; no zero substitution'},uncertainty:{interval:null,reason:'synthetic_only; dependent overlapping events; no sampling inference'}};
 }
 const legSets=Object.fromEntries(['T1','H1','H0'].map(arm=>[arm,new Set(events.filter(e=>e.arm===arm&&['context_eligible','native_candidate'].includes(e.type)).map(leg))]));
 const all=[...new Set(Object.values(legSets).flatMap(s=>[...s]))].sort();
 const rows=all.map(key=>({leg:key,arms:Object.fromEntries(['T1','H1','H0'].map(arm=>{const es=events.filter(e=>e.arm===arm&&leg(e)===key),signal=es.find(e=>e.type==='signal');if(es.filter(e=>e.type==='signal').length>1)throw Error('multiple_signals_per_leg');const terminal=signal?es.find(e=>TERMINALS.includes(e.type)&&e.payload.signalIndex===signal.index):null;if(signal&&!terminal)throw Error('missing_signal_terminal');return [arm,{eligible:legSets[arm].has(key),signalIndex:signal?.index??null,signalAt:signal?.eventAt??null,status:terminal?.type??es.find(e=>e.type==='setup_rejected')?.reason??(legSets[arm].has(key)?'no_signal':'not_eligible'),netR:terminal?.type==='outcome'?terminal.payload.netR:null}];}))}));
 const pairs={};for(const other of ['H0','H1']){const eligible=rows.filter(r=>r.arms.T1.eligible&&r.arms[other].eligible),signalled=eligible.filter(r=>r.arms.T1.signalAt!==null&&r.arms[other].signalAt!==null),resolved=signalled.filter(r=>r.arms.T1.status==='outcome'&&r.arms[other].status==='outcome');pairs['T1-'+other]={bothEligible:eligible.length,bothSignalled:signalled.length,bothResolved:resolved.length,excludedFromOutcomeDifference:eligible.length-resolved.length,netRDifference:distribution(resolved.map(r=>r.arms.T1.netR-r.arms[other].netR)),signalDelayDifferenceBars:distribution(signalled.map(r=>(r.arms.T1.signalAt-r.arms[other].signalAt)/ms)),uncertainty:{interval:null,reason:'synthetic_only; no independent market blocks; not evidence of improvement'}};}
 const matched=rows.filter(r=>Object.values(r.arms).every(a=>a.eligible));
 return {arms,matched:{threeArmLegCount:matched.length,unmatched:Object.fromEntries(Object.entries(legSets).map(([arm,s])=>[arm,[...s].filter(k=>!matched.some(r=>r.leg===k)).length])),rows,pairs}};
}
module.exports={report,distribution};
