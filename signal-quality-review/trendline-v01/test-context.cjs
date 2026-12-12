'use strict';
const assert=require('node:assert/strict'),path=require('node:path');
const {contextConfig,validateBars,atr,collectContextEvents}=require('./context-adapter');
const {loadBaseline}=require('./baseline-loader.cjs');
const baseline=loadBaseline(process.argv[2]||path.resolve(__dirname,'../../bybit-012-scanner-v1.3.0.html'));
const cfg={ms:60000,left:1,right:1,swing:0.6,span:80,minRet:0.1,maxRet:0.9,qualityEnabled:false,minImpulseATR:0,minEfficiency:0};
const bars=Array.from({length:32},(_,i)=>({t:i*cfg.ms,o:100+i*.1,h:101+i*.1,l:99+i*.1,c:100+i*.1}));
// Hand oracle: p0 low at 16, p1 high at 20, first p2 low at 24.
const special={15:[103,100,102],16:[102,90,100],17:[105,95,103],18:[110,100,108],19:[115,105,112],20:[120,110,115],21:[116,108,112],22:[113,106,110],23:[111,104,108],24:[110,100,107],25:[112,104,110],26:[114,106,112],27:[116,108,114],28:[118,110,116],29:[119,112,118],30:[122,114,121],31:[123,116,122]};
for(const [i,[h,l,c]]of Object.entries(special))bars[i]={t:+i*cfg.ms,o:c,h,l,c};
const asOf=bars.at(-1).t+cfg.ms;
const r=collectContextEvents(bars,cfg,{asOf});
const eligible=r.events.filter(e=>e.type==='context_eligible');
assert.equal(eligible.length,1);const e=eligible[0];
assert.deepEqual([e.p0.i,e.p1.i,e.p2.i,e.index,e.eventAt],[16,20,24,25,26*cfg.ms]);
assert.equal(e.p0.p,90);assert.equal(e.p1.p,120);assert.equal(e.p2.p,100);assert.equal(e.B,null);
assert.equal(e.p2.confirmedAt,26*cfg.ms);assert.equal(e.ret,2/3);
assert.deepEqual(atr(bars,cfg.ms),Array.from(baseline.atr(bars,14,cfg.ms)));
for(let n=0;n<=bars.length;n++){
 const cutoff=n*cfg.ms,actual=collectContextEvents(bars,cfg,{asOf:cutoff}).events;
 assert.deepEqual(actual,r.events.filter(v=>v.eventAt<=cutoff),'prefix '+n);
}
// Updating an unclosed final bar cannot change any closed decision.
const changed=structuredClone(bars);changed.at(-1).h=10000;
assert.deepEqual(collectContextEvents(bars,cfg,{asOf:31*cfg.ms}),collectContextEvents(changed,cfg,{asOf:31*cfg.ms}));
for(const mutate of [b=>b.splice(2,0,{...b[1]}),b=>b.reverse(),b=>b[2].c=NaN,b=>b[2].l=0,b=>b[2].h=1]){const b=structuredClone(bars);mutate(b);assert.throws(()=>validateBars(b,{ms:cfg.ms,asOf}));}
assert.throws(()=>contextConfig({...cfg,right:0}));
const gapped=bars.map((b,i)=>({...b,t:b.t+(i>=18?cfg.ms:0)}));
const gap=collectContextEvents(gapped,cfg,{asOf:asOf+cfg.ms});assert.equal(gap.events.filter(e=>e.type==='data_gap').length,1);assert.ok(gap.atr.slice(18,31).every(Number.isNaN));
assert.deepEqual(gap.atr,Array.from(baseline.atr(gapped,14,cfg.ms)));
// Raw tie and dual rules: rightmost equal high wins, dual remains raw but never alters chain.
const tie=structuredClone(bars);tie[20].h=tie[21].h=120;
const rt=collectContextEvents(tie,cfg,{asOf});assert.ok(!rt.events.some(e=>e.type==='raw_high'&&e.pivot.i===20));assert.ok(rt.events.some(e=>e.type==='raw_high'&&e.pivot.i===21));
const dual=structuredClone(bars);dual[20].l=80;
assert.ok(collectContextEvents(dual,cfg,{asOf}).events.some(e=>e.type==='raw_high'&&e.pivot.i===20&&e.pivot.dual));
// Native early is only a subset (horizontal gates remain native). On this no-confound fixture it agrees exactly.
const nativeCfg={...cfg,buffer:0,expiry:80,riskEnabled:false,maxEntryATR:0,zoneWidth:.1,zoneTouches:2,zoneLife:80,zoneGap:1,stopBuffer:.1,stopBasis:'p2',targetMult:1.618};
const native=baseline.analyze(bars,nativeCfg);
assert.equal(native.early.length,1);assert.deepEqual([native.early[0].p0.i,native.early[0].p1.i,native.early[0].p2.i,native.early[0].index],[16,20,24,25]);
assert.equal(native.early[0].confirmed+cfg.ms,e.eventAt);
// quality gate boundary uses ATR at p1, not armedAt.
const q=e.quality;
assert.equal(collectContextEvents(bars,{...cfg,qualityEnabled:true,minImpulseATR:q.impulseATR,minEfficiency:q.efficiency},{asOf}).events.filter(e=>e.type==='context_eligible').length,1);
assert.ok(collectContextEvents(bars,{...cfg,qualityEnabled:true,minImpulseATR:q.impulseATR+1e-8},{asOf}).events.some(e=>e.reason==='quality'));
console.log('PASS context: hand oracle, prefix/closed, ATR exact parity/gap, validation, ties/dual, native subset, quality equality');
