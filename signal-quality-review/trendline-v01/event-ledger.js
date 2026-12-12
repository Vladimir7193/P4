'use strict';
// Offline authoritative journal. No UI cache or reference snapshot is a substitute.
const fs=require('node:fs'),crypto=require('node:crypto');
const SCHEMA='trendline-ledger/2',VERSION='trendline-offline/0.1-g2.2';
const ARMS=['T1','H1','H0','baseline_native'];
const TYPES=['context_eligible','context_rejected','setup_armed','setup_rejected','setup_cancelled','signal','fill','unfilled','outcome','unknown','right_censored','data_gap','native_candidate','native_plan_rejected','native_rejected_counts','native_active','correction'];
const CONFIG=['ms','left','right','swing','span','minRet','maxRet','qualityEnabled','minImpulseATR','minEfficiency','buffer','expiry','riskEnabled','maxEntryATR','stopBasis','stopBuffer','targetMult','minRR','zoneWidth','zoneTouches','zoneGap','zoneLife','maxAgeMin','maxAgeBars','maxSpreadPct'];
const PAYLOAD=['attemptIndex','attemptTime','attemptOpen','attemptFill','entryTime','entryOpen','entryFill','exitBarOpen','exitTime','exitFill','holdingBars','totalFees','referenceGrossPnl','executionCost','d','level','confirmed','p0','p1','p2','A','B','i','t','p','k','confirmedAt','dual','atr','sl','target','plan','armedAt','armedIndex','index','ret','quality','impulseATR','efficiency','previousLevel','currentLevel','previousClose','close','status','signalIndex','entryIndex','exitIndex','entryAt','exitAt','entry','exit','rawEntry','rawExit','risk','referenceRisk','grossPnl','netPnl','grossR','netR','fees','entryFee','exitFee','ambiguous','holdBars','reason','type','key','arm','eventAt','quality','distance','zone','rr','count','observedBars','funding','mae','mfe','excursionPolicy','costs','spreadBps','entrySlippageBps','exitSlippageBps','entryFeeBps','exitFeeBps'];
function stable(x){if(x===null||typeof x!=='object')return JSON.stringify(x);if(Array.isArray(x))return '['+x.map(stable).join(',')+']';return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}';}
const hash=x=>crypto.createHash('sha256').update(typeof x==='string'?x:stable(x)).digest('hex');
function clean(value,allowed){if(value===null||['string','boolean'].includes(typeof value))return value;if(typeof value==='number')return Number.isFinite(value)?value:null;if(Array.isArray(value))return value.map(v=>clean(v,allowed));if(value&&typeof value==='object')return Object.fromEntries(Object.keys(value).filter(k=>allowed.includes(k)&&value[k]!==undefined).map(k=>[k,clean(value[k],allowed)]));throw Error('invalid_payload');}
function configSnapshot(input){return clean(input,CONFIG);}
function configHash(input){return hash(configSnapshot(input));}
function setupId({seriesId,arm,legKey,configHash:cfg,version=VERSION}){if(!ARMS.includes(arm)||![seriesId,legKey,cfg].every(v=>typeof v==='string'&&v.length))throw Error('invalid_identity');return hash({seriesId,arm,legKey,configHash:cfg,version});}
function makeEvent({runId,seq,seriesId,arm,legKey=null,configHash:cfg,type,reason=null,eventAt,index=null,bar=null,sourceKind='closed_bar',signalSource=null,attemptSource=null,payload={},supersedes=null}){
 if(typeof runId!=='string'||!Number.isSafeInteger(seq)||seq<1||!ARMS.includes(arm)||!TYPES.includes(type)||!Number.isFinite(eventAt)||!(index===null||Number.isSafeInteger(index)))throw Error('invalid_event');
 if(!['closed_bar','bar_open','none'].includes(sourceKind))throw Error('invalid_source_kind');
 const source=bar&&sourceKind!=='none'?clean(bar,sourceKind==='bar_open'?['t','o']:['t','o','h','l','c']):null;
 const identity={schema:SCHEMA,version:VERSION,seriesId,arm,signalType:({T1:'trendline_v01',H1:'horizontal_matched',H0:'horizontal_research',baseline_native:'baseline_native'})[arm],configHash:cfg,setupId:legKey===null?null:setupId({seriesId,arm,legKey,configHash:cfg}),legKey,type,reason,eventAt,index,sourceKind,signalSource,attemptSource,barOpen:source?.t??null,barClose:source?source.t+payload.ms:null,sourceHash:source?hash(source):null,payload:clean(payload,PAYLOAD),supersedes};
 // barClose supplied separately by deterministic caller; ms is never exported into payload.
 identity.barClose=source&&sourceKind==='closed_bar'&&Number.isFinite(payload.ms)?source.t+payload.ms:null;
 const event={...identity,runId,seq,eventId:hash(identity),detectedAt:null,detectedAtReason:'offline_receive_time_unavailable'};validateEvent(event);return event;
}
function validateEvent(e){
 const keys=['schema','version','seriesId','arm','signalType','configHash','setupId','legKey','type','reason','eventAt','index','sourceKind','signalSource','attemptSource','barOpen','barClose','sourceHash','payload','supersedes','runId','seq','eventId','detectedAt','detectedAtReason'];
 if(!e||Object.keys(e).some(k=>!keys.includes(k))||e.schema!==SCHEMA||e.version!==VERSION||!ARMS.includes(e.arm)||!TYPES.includes(e.type)||!Number.isSafeInteger(e.seq)||e.seq<1||typeof e.runId!=='string'||!Number.isFinite(e.eventAt)||stable(clean(e.payload,PAYLOAD))!==stable(e.payload))throw Error('ledger_schema_mismatch');
 if(!['closed_bar','bar_open','none'].includes(e.sourceKind)||e.sourceKind!=='closed_bar'&&e.barClose!==null)throw Error('ledger_source_contract');
 for(const [key,projection] of [['signalSource','closed_bar'],['attemptSource','bar_open']]){const r=e[key];if(r!==null&&(!r||Object.keys(r).sort().join(',')!=='barOpen,index,projection,sourceHash'||r.projection!==projection||!Number.isSafeInteger(r.index)||r.index<0||!(r.barOpen===null||Number.isSafeInteger(r.barOpen)&&r.barOpen>=0)||!(/^[a-f0-9]{64}$/).test(r.sourceHash)))throw Error('ledger_source_contract');}
 if(e.sourceKind==='bar_open'&&(!e.attemptSource||e.index!==e.attemptSource.index||e.barOpen!==e.attemptSource.barOpen||e.sourceHash!==e.attemptSource.sourceHash))throw Error('ledger_source_contract');
 if(e.attemptSource&&e.payload.attemptIndex!==e.attemptSource.index||e.signalSource&&e.payload.signalIndex!==e.signalSource.index)throw Error('ledger_source_contract');
 const {runId,seq,eventId,detectedAt,detectedAtReason,...identity}=e;
 if(hash(identity)!==eventId||detectedAt!==null||detectedAtReason!=='offline_receive_time_unavailable')throw Error('ledger_integrity');
 if(e.setupId!==(e.legKey===null?null:setupId({seriesId:e.seriesId,arm:e.arm,legKey:e.legKey,configHash:e.configHash})))throw Error('ledger_identity');return e;
}
function parseJSONL(text,{runId,configHashes}={}){
 if(text&& !text.endsWith('\n'))throw Error('ledger_partial_tail');const events=[];const ids=new Set();
 for(const line of text.split('\n').slice(0,-1)){let e;try{e=JSON.parse(line);}catch{throw Error('ledger_corrupt');}validateEvent(e);if(e.seq!==events.length+1||ids.has(e.eventId)||runId&&e.runId!==runId||configHashes&&!configHashes.includes(e.configHash))throw Error('ledger_sequence_or_config');if(e.type==='correction'&&(!e.supersedes||!ids.has(e.supersedes)))throw Error('ledger_correction');ids.add(e.eventId);events.push(e);}return events;
}
function openLedger(file,{runId,configHashes,resume=false,io=fs}={}){
 let events=[];try{if(resume)events=parseJSONL(io.readFileSync(file,'utf8'),{runId,configHashes});}catch(e){throw e;}
 let fd;try{fd=io.openSync(file,resume?'a':'wx');}catch{throw Error('ledger_write_failed');}let failed=false,closed=false;const ids=new Set(events.map(e=>e.eventId));
 return {get events(){return structuredClone(events);},append(event){if(failed||closed)throw Error('ledger_not_writable');validateEvent(event);if(ids.has(event.eventId)){const old=events.find(e=>e.eventId===event.eventId);if(stable({...old,seq:event.seq,runId:event.runId})!==stable(event))throw Error('ledger_duplicate_conflict');return false;}if(event.seq!==events.length+1||event.runId!==runId||!configHashes.includes(event.configHash)||event.type==='correction'&&(!event.supersedes||!ids.has(event.supersedes)))throw Error('ledger_sequence_or_config');
 try{const data=Buffer.from(JSON.stringify(event)+'\n');let at=0;while(at<data.length){const n=io.writeSync(fd,data,at,data.length-at);if(!(n>0))throw Error();at+=n;}io.fsyncSync(fd);}catch{failed=true;throw Error('ledger_write_failed');}events.push(structuredClone(event));ids.add(event.eventId);return true;},close(){if(closed)return;try{io.closeSync(fd);}catch{failed=true;throw Error('ledger_write_failed');}closed=true;if(failed)throw Error('ledger_incomplete');},get complete(){return closed&&!failed;}};
}
module.exports={SCHEMA,VERSION,ARMS,CONFIG,stable,hash,clean,configSnapshot,configHash,setupId,makeEvent,validateEvent,parseJSONL,openLedger};
