'use strict';
const assert=require('node:assert/strict');
const {collectContextEvents,atr}=require('./context-adapter');
const {replay,createSetup,stepSetup}=require('./trendline-core');
const f=require('./fixtures/default-4-3.json'),{config:cfg}=f,ms=cfg.ms;
function build(knots){return Array.from({length:knots.at(-1)[0]+1},(_,i)=>{let k=0;while(k<knots.length-2&&i>knots[k+1][0])k++;const [x,a]=knots[k],[y,b]=knots[k+1],c=a+(b-a)*(i-x)/(y-x);return {t:i*ms,o:c,h:c+1,l:c-1,c};});}
const collect=(bars,config=cfg)=>collectContextEvents(bars,config,{asOf:bars.length*ms});
const contexts=r=>r.events.filter(e=>e.type.startsWith('context_'));
const base=collect(f.bars),e=contexts(base)[0];
// T01: exact inclusive ret/span/quality thresholds and adjacent failures, not market tuning.
const ret=42/62,impulse=e.quality.impulseATR,eff=e.quality.efficiency;
for(const c of [{minRet:ret,maxRet:ret},{span:36},{qualityEnabled:true,minImpulseATR:impulse,minEfficiency:eff}])assert.equal(contexts(collect(f.bars,{...cfg,...c}))[0].type,'context_eligible');
for(const [c,reason]of [[{minRet:ret+1e-8},'retracement'],[{maxRet:ret-1e-8},'retracement'],[{span:35},'span'],[{qualityEnabled:true,minImpulseATR:impulse+1e-8},'quality']])assert.equal(contexts(collect(f.bars,{...cfg,...c}))[0].reason,reason);
assert.throws(()=>collect(f.bars,{...cfg,qualityEnabled:true,minEfficiency:1+1e-8}),/invalid_config/);
const noisy=structuredClone(f.bars);noisy[25].o=noisy[25].c=noisy[25].l=94;const ne=contexts(collect(noisy))[0];assert.ok(ne.quality.efficiency<1);assert.equal(contexts(collect(noisy,{...cfg,qualityEnabled:true,minEfficiency:ne.quality.efficiency}))[0].type,'context_eligible');assert.equal(contexts(collect(noisy,{...cfg,qualityEnabled:true,minEfficiency:ne.quality.efficiency+1e-8}))[0].reason,'quality');
assert.ok(base.atr.slice(0,13).every(Number.isNaN));assert.equal(base.atr[13],2);
// Exact swing equality at p2 confirmation: 42 price units versus ATR(59)*swing.
const threshold=42/base.atr[59];
assert.ok(contexts(collect(f.bars,{...cfg,swing:threshold})).some(v=>v.p2.i===56));
assert.ok(!contexts(collect(f.bars,{...cfg,swing:threshold+1e-8})).some(v=>v.p2.i===56));
// T03/T05: full OHLC B failure, no B, equal-A B excluded, consumed p2, new leg.
const badKnots=[[0,100],[20,80],[32,140],[36,125],[40,132],[44,101],[48,104],[56,100],[65,115],[75,125]];
const bad=build(badKnots),bc=contexts(collect(bad))[0];
assert.deepEqual([bc.p0.i,bc.p1.i,bc.p2.i,bc.B.i,bc.B.p],[20,32,56,48,105]);
assert.deepEqual(replay(bad,cfg,{asOf:bad.length*ms}).events.map(v=>[v.type,v.reason,v.index]),[['setup_rejected','missed_before_armed',59]]);
const none=build([[0,100],[20,80],[32,140],[56,100],[75,125]]);
assert.equal(contexts(collect(none))[0].B,null);assert.equal(replay(none,cfg,{asOf:none.length*ms}).events[0].reason,'no_anchors');
assert.equal(replay(none,cfg,{asOf:none.length*ms,arm:'H1'}).events[0].type,'setup_armed');
const eq=structuredClone(f.bars);eq[48].h=141;assert.equal(contexts(collect(eq))[0].B.i,40);
const dual=structuredClone(f.bars);dual[48].l=98;const dr=collect(dual);assert.ok(dr.events.some(v=>v.type==='raw_high'&&v.pivot.i===48&&v.pivot.dual));assert.equal(contexts(dr)[0].B.i,40);
const replaceKnots=[[0,100],[20,80],[32,140],[36,125],[40,132],[44,115],[48,125],[56,100],[64,115],[72,96],[80,115],[88,170],[100,130],[110,150]];
const replacement=build(replaceKnots),rc=contexts(collect(replacement));
assert.deepEqual(rc.map(v=>[v.type,v.reason||null,v.p0.i,v.p1.i,v.p2.i]),[['context_eligible',null,20,32,56],['context_rejected','leg_consumed',20,32,72],['context_eligible',null,72,88,100]]);
const rr=replay(replacement,cfg,{asOf:replacement.length*ms});assert.equal(rr.states.length,2);assert.equal(rr.states[0].p2.i,56);assert.equal(rr.states[0].B.i,48);assert.equal(rr.states[0].plan.atr,rc[0].atr);assert.notEqual(rr.states[0].key,rr.states[1].key);
// A higher later low cannot replace native same-kind low; no reopening either.
const higher=build(replaceKnots.map(v=>v[0]===72?[72,104]:v));
const hr=collect(higher),higherLeg=contexts(hr).filter(v=>v.p0.i===20&&v.p1.i===32);
// The raw higher low exists (103 > 99), but native same-kind add must NOT replace low56.
assert.ok(hr.events.some(v=>v.type==='raw_low'&&v.pivot.i===72&&v.pivot.p===103));
assert.deepEqual(higherLeg.map(v=>[v.type,v.reason||null,v.p2.i,v.p2.p]),[['context_eligible',null,56,99]]);
const hs=replay(higher,cfg,{asOf:higher.length*ms}).states.find(v=>v.key===higherLeg[0].key),initial=replay(higher,cfg,{asOf:60*ms}).states[0];
for(const k of ['p0','p1','p2','A','B','atr','plan','config'])assert.deepEqual(hs[k],initial[k],'higher-low frozen '+k);
assert.deepEqual([hs.p2.i,hs.p2.p],[56,99]);
// Contrasting lower low is independently visible AND changes the native chain, but the leg stays consumed.
assert.ok(collect(replacement).events.some(v=>v.type==='raw_low'&&v.pivot.i===72&&v.pivot.p===95));
assert.deepEqual(rc.filter(v=>v.p0.i===20&&v.p1.i===32).map(v=>[v.type,v.reason||null,v.p2.i,v.p2.p]),[['context_eligible',null,56,99],['context_rejected','leg_consumed',72,95]]);
// A quality reject must not consume a leg: first p2 fails efficiency-independent ATR threshold,
// and later replacements remain observable as quality rejects rather than leg_consumed.
const qr=contexts(collect(replacement,{...cfg,qualityEnabled:true,minImpulseATR:100}));assert.ok(qr.length>=2);assert.ok(qr.slice(0,2).every(v=>v.reason==='quality'));
// Geometry equality/below p0, first unsuitable p2 not consumed, terminal rejects never reopen.
for(const price of [80,70]){const b=build([[0,100],[20,80],[32,140],[56,price],[75,125]]);assert.equal(contexts(collect(b))[0].reason,'geometry');}
const late=contexts(collect(replacement,{...cfg,minRet:.7}));assert.deepEqual(late.slice(0,2).map(v=>[v.type,v.reason||null,v.p2.i]),[['context_rejected','retracement',56],['context_eligible',null,72]]);
for(const knots of [
 [[0,100],[20,80],[32,140],[56,100],[64,115],[72,96],[80,115]],
 [[0,100],[20,80],[32,140],[36,125],[40,132],[44,101],[48,104],[56,100],[64,102],[72,96],[80,115]]
]){const bars=build(knots),r=collect(bars),cs=contexts(r),re=replay(bars,cfg,{asOf:bars.length*ms});assert.deepEqual(cs.slice(0,2).map(v=>[v.type,v.reason||null,v.p2.i]),[['context_eligible',null,56],['context_rejected','leg_consumed',72]]);assert.equal(re.states.length,1);assert.equal(re.events.length,1);assert.equal(re.events[0].type,'setup_rejected');assert.ok(['no_anchors','missed_before_armed'].includes(re.events[0].reason));}
// A raw high above A changes the native same-kind p1, rather than being treated as B.
const above=structuredClone(f.bars);above[48].h=142;assert.ok(contexts(collect(above)).every(v=>v.p1.i!==32||v.B?.i!==48));
// T07-T09: priority, all prearm closes, equality/shadows, frozen terminal state.
function unit(){const bars=Array.from({length:110},(_,i)=>({t:i*ms,o:100,h:101,l:99,c:100}));const ctx={type:'context_eligible',key:'unit',index:23,eventAt:24*ms,atr:2,p0:{t:0,i:0,p:80},p1:{t:0,i:0,p:140,confirmedAt:4*ms},p2:{t:20*ms,i:20,p:90,confirmedAt:24*ms},A:{t:0,p:140,confirmedAt:4*ms},B:{t:10*ms,p:130,confirmedAt:14*ms}};return {bars,ctx};}
for(const i of [20,21,22,23]){const u=unit();u.bars[i].c=u.bars[i].o=u.bars[i].h=141;assert.equal(createSetup(u.ctx,u.bars,cfg).event.reason,'missed_before_armed');}
const u=unit(),s=createSetup(u.ctx,u.bars,cfg).state;assert.equal(s.status,'setup_armed');
const prev={t:98*ms,o:40,h:41,l:39,c:40},b={t:99*ms,o:100,h:101,l:99,c:100};
assert.equal(stepSetup(s,prev,b,99).event.type,'signal'); // p2+79
assert.equal(stepSetup(s,{...prev,t:99*ms},{...b,t:100*ms,l:90},100).event.reason,'expiry'); // expiry beats cancel and trigger
assert.equal(stepSetup(s,u.bars[23],{...b,t:24*ms,l:90,c:141,h:142},24).event.reason,'p2_violation');
// Bad anchors are unit contract probes (not claimed to be causally generated pivots).
for(const B of [{...e.B,p:e.A.p},{...e.B,p:e.A.p+1},{...e.B,t:e.p1.t},{...e.B,t:e.p2.t}])assert.equal(createSetup({...e,B},f.bars,cfg).event.reason,'invalid_anchors');
for(const bars of [bad,none,replacement,eq,dual])for(const arm of ['T1','H1']){const full=replay(bars,cfg,{asOf:bars.length*ms,arm});for(let n=0;n<=bars.length;n++)assert.deepEqual(replay(bars,cfg,{asOf:n*ms,arm}).events,full.events.filter(v=>v.eventAt<=n*ms));}

for(const f of require('./fixtures/matrix-cases.json').cases){
 assert.deepEqual(build(f.knots),f.bars);const r=collect(f.bars,f.config),eligible=contexts(r).filter(v=>v.type==='context_eligible');
 assert.deepEqual(eligible.map(v=>[v.p0.i,v.p1.i,v.p2.i,v.index]),f.expected.context);
 assert.deepEqual(eligible[0].B&&[eligible[0].B.i,eligible[0].B.p],f.expected.B);
 assert.deepEqual(replay(f.bars,f.config,{asOf:f.asOf}).events.map(v=>[v.type,v.reason||null,v.index]),f.expected.events);
}

console.log('PASS matrix: inclusive ret/span/swing/quality, full OHLC B105 failure/no-B/equal-A/dual, lower/higher p2/new leg/quality rejects, prearm all closes, 79/80 priority, T1/H1 prefixes');
