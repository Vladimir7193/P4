'use strict';
const assert=require('node:assert/strict');
const {createCollector}=require('./incremental-replay');
const {replay}=require('./trendline-core');
const {collectContextEvents}=require('./context-adapter');
const {bars,config:cfg}=require('./fixtures/default-4-3.json'),ms=cfg.ms;
for(const arm of ['T1','H1']){
 const full=replay(bars,cfg,{asOf:bars.length*ms,arm});let c=createCollector(cfg,{arm}),keys=[];
 for(let n=0;n<bars.length;n++){
  const {result,delta}=c.ingest([bars[n]],{asOf:(n+1)*ms});keys.push(...delta.map(v=>v.key));
  assert.deepEqual(result,replay(bars.slice(0,n+1),cfg,{asOf:(n+1)*ms,arm}));
  assert.equal(c.ingest([bars[n]],{asOf:(n+1)*ms}).delta.length,0);
  // Recover at EVERY prefix, including before arming, after arming, after terminal signal.
  const snap=JSON.parse(JSON.stringify(c.snapshot()));c=createCollector(cfg,{arm,snapshot:snap});
  assert.deepEqual(c.result(),result);assert.equal(c.ingest(bars.slice(0,n+1),{asOf:(n+1)*ms}).delta.length,0);
 }
 assert.deepEqual(c.result(),full);assert.equal(new Set(keys).size,keys.length);
 assert.equal(c.ingest(bars,{asOf:bars.length*ms}).delta.length,0);
 assert.deepEqual(createCollector(cfg,{arm}).ingest(bars,{asOf:bars.length*ms}).delta.map(v=>v.key),c.snapshot().delivered);
 assert.throws(()=>createCollector({...cfg,swing:1},{arm,snapshot:c.snapshot()}),/snapshot_contract/);
 const corrupt=c.snapshot();corrupt.delivered.pop();assert.throws(()=>createCollector(cfg,{arm,snapshot:corrupt}),/snapshot_replay/);
 const rev=structuredClone(bars[0]);rev.h++;const before=c.snapshot();assert.throws(()=>c.ingest([rev],{asOf:ms}),/revision/);assert.deepEqual(c.snapshot(),before);
}
// Unclosed updates are never accepted, so a later final close is not a historical revision.
const c=createCollector(cfg),updated={...bars[0],h:10000};assert.equal(c.ingest([updated],{asOf:ms-1}).delta.length,0);c.ingest([bars[0]],{asOf:ms});
// Gap cancels the active setup and resets ATR. No entry is reconstructed across the gap.
const gap=bars.map((b,i)=>({...b,t:b.t+(i>=61?ms:0)}));
const gr=replay(gap,cfg,{asOf:gap.at(-1).t+ms});assert.equal(gr.events[1].reason,'data_gap');assert.ok(collectContextEvents(gap,cfg,{asOf:gap.at(-1).t+ms}).atr.slice(61,74).every(Number.isNaN));
const gc=createCollector(cfg);for(const b of gap)gc.ingest([b],{asOf:b.t+ms});assert.deepEqual(gc.result(),gr);
// A historical hole cannot silently be backfilled/reordered after later bars are accepted.
assert.throws(()=>gc.ingest([{...bars[61]}],{asOf:gap.at(-1).t+ms}),/historical_bar_insertion/);
// Restart through no_anchors/missed terminal states, consumed replacement and a genuinely new leg.
for(const f of require('./fixtures/matrix-cases.json').cases)for(const arm of ['T1','H1']){
 let c=createCollector(f.config,{arm});const keys=[];
 for(const b of f.bars){const r=c.ingest([b],{asOf:b.t+ms});keys.push(...r.delta.map(v=>v.key));const snapshot=JSON.parse(JSON.stringify(c.snapshot()));c=createCollector(f.config,{arm,snapshot});assert.equal(c.ingest([b],{asOf:b.t+ms}).delta.length,0);}
 assert.deepEqual(c.result(),replay(f.bars,f.config,{asOf:f.asOf,arm}));assert.equal(new Set(keys).size,keys.length);
 assert.equal(c.ingest(f.bars,{asOf:f.asOf}).delta.length,0);
}
console.log('PASS incremental: sequential/batch exact, T1/H1 restart every prefix, terminal dedup keys, repeated delivery, unclosed updates, config/corrupt/revision rejection, atomicity, active gap/ATR reset');
