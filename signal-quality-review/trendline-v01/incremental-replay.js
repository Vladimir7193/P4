'use strict';
// Reference offline collector: retain all accepted closed bars and replay the pure batch oracle.
// Deliberately O(N^2) for N single-bar deliveries, NOT a live collector or durable ledger.
const {contextConfig,validateBars}=require('./context-adapter');
const {replay}=require('./trendline-core');
const clone=x=>JSON.parse(JSON.stringify(x));
const VERSION='g1-reference-1';
function eventKey(event,config,arm,stream){
 // Local delivery identity only. G2 authoritative event IDs/schema remain a separate gate.
 return JSON.stringify([VERSION,config,arm,stream,event]);
}
function createCollector(config,{arm='T1',snapshot=null}={}){
 const cfg=contextConfig(config);if(!['T1','H1'].includes(arm))throw Error('invalid_arm');
 let bars=[],delivered=new Set();
 const compute=()=>replay(bars,cfg,{asOf:bars.length?bars.at(-1).t+cfg.ms:0,arm});
 function records(result){return ['contextEvents','events'].flatMap(stream=>result[stream].map(event=>({stream,event,key:eventKey(event,cfg,arm,stream)})));}
 if(snapshot!==null){
  if(snapshot.version!==VERSION||JSON.stringify(snapshot.config)!==JSON.stringify(cfg)||snapshot.arm!==arm||!Array.isArray(snapshot.bars)||!Array.isArray(snapshot.delivered))throw Error('snapshot_contract_mismatch');
  bars=validateBars(snapshot.bars,{ms:cfg.ms,asOf:Number.MAX_SAFE_INTEGER});
  const keys=records(compute()).map(v=>v.key);
  if(JSON.stringify(keys)!==JSON.stringify(snapshot.delivered))throw Error('snapshot_replay_mismatch');
  delivered=new Set(keys);
 }
 return {
  ingest(input,{asOf}){
   const closed=validateBars(input,{ms:cfg.ms,asOf});
   const next=bars.slice(),byTime=new Map(bars.map(v=>[v.t,v]));
   for(const b of closed){
    const old=byTime.get(b.t);
    if(old){if(JSON.stringify(old)!==JSON.stringify(b))throw Error('historical_bar_revision');continue;}
    if(next.length&&b.t<=next.at(-1).t)throw Error('historical_bar_insertion');
    next.push(b);byTime.set(b.t,b);
   }
   // Atomic validation: no partial delivery/state advance on a bad batch.
   const result=replay(next,cfg,{asOf:next.length?next.at(-1).t+cfg.ms:0,arm});
   const all=records(result),delta=all.filter(v=>!delivered.has(v.key));
   bars=next;delivered=new Set(all.map(v=>v.key));
   return {result,delta};
  },
  snapshot(){const result=compute();return clone({version:VERSION,config:cfg,arm,bars,delivered:records(result).map(v=>v.key)});},
  result(){return compute();}
 };
}
module.exports={createCollector,eventKey,VERSION};
