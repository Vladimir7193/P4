'use strict';
const assert=require('node:assert/strict');
const {lineAt,createSetup,stepSetup,replay}=require('./trendline-core');
const oracle=require('./fixtures/line-oracle.json');
assert.equal(lineAt(oracle.A,oracle.B,20),100);assert.equal(lineAt(oracle.A,oracle.B,21),99);
assert.equal(lineAt(oracle.A,oracle.B,0),120);assert.equal(lineAt(oracle.A,oracle.B,10),110);
assert.ok(99.8<=100&&99.5>99);assert.ok(!(99.8<=99&&99.5>99));
// Unit state fixture: context eligibility is supplied; full adapter integration tested separately.
const cfg={ms:1,left:1,right:1,swing:.6,span:80,minRet:.1,maxRet:.9,qualityEnabled:false,minImpulseATR:0,minEfficiency:0};
function make(){
 const bars=Array.from({length:100},(_,i)=>({t:i,o:95,h:99,l:91,c:95}));bars[20]={t:20,o:99.8,h:100,l:99,c:99.8};
 const context={type:'context_eligible',key:'leg',index:20,eventAt:21,atr:2,p0:{t:0,i:0,p:80},p1:{t:0,i:0,p:120,confirmedAt:2},p2:{t:19,i:19,p:90,confirmedAt:21},A:{t:0,p:120,confirmedAt:2},B:{t:10,p:110,confirmedAt:12}};
 return {bars,context};
}
function setup(mod=()=>{}){const f=make();mod(f);return {...f,...createSetup(f.context,f.bars,cfg)};}
let f=setup();assert.equal(f.event.type,'setup_armed');assert.equal(f.state.plan.sl,89.8);assert.equal(f.state.plan.target,154.72);assert.ok(Object.isFrozen(f.state.p2));
let next={t:21,o:99.5,h:100,l:99,c:99.5};
let r=stepSetup(f.state,f.bars[20],next,21);assert.equal(r.event.type,'signal');assert.equal(r.event.eventAt,22);assert.equal(r.event.previousLevel,100);assert.equal(r.event.currentLevel,99);
assert.equal(stepSetup(r.state,next,{...next,t:22},22).event,null);
assert.equal(stepSetup(f.state,f.bars[19],f.bars[20],20).event,null);
assert.equal(setup(x=>x.context.B=null).event.reason,'no_anchors');
assert.equal(setup(x=>x.bars[20].c=100.01).event.reason,'missed_before_armed');
assert.equal(setup(x=>x.bars[20].l=90).event.reason,'p2_violation_on_armed');
assert.equal(setup(x=>x.context.atr=0).event.reason,'invalid_plan');
assert.equal(stepSetup(f.state,f.bars[20],{...next,l:90},21).event.reason,'p2_violation');
assert.equal(stepSetup(f.state,f.bars[20],{...next,t:22},22).event.reason,'data_gap');
assert.equal(stepSetup(f.state,{...next,t:97},{...next,t:98,c:95,l:94},98).event,null); // p2+79
assert.equal(stepSetup(f.state,{...next,t:98},{...next,t:99,c:95,l:94},99).event.reason,'expiry');
assert.equal(stepSetup(f.state,f.bars[20],{...next,c:99,h:110},21).event,null); // equality/shadow
// H1 does not require B and uses horizontal p1; all other first-p2 rules remain shared.
const h=make();h.context.B=null;const h1=createSetup(h.context,h.bars,cfg,{arm:'H1'});assert.equal(h1.event.type,'setup_armed');
assert.equal(stepSetup(h1.state,h.bars[20],{...next,c:121,h:122},21).event.type,'signal');
// JSON snapshot does not mutate historical anchors/plan; same next-bar transition.
assert.deepEqual(stepSetup(JSON.parse(JSON.stringify(f.state)),f.bars[20],next,21),r);
const bars=Array.from({length:100},(_,i)=>({t:i,o:100+Math.sin(i/3)*10,h:102+Math.sin(i/3)*10,l:98+Math.sin(i/3)*10,c:100+Math.sin(i/3)*10}));
for(const arm of ['T1','H1']){
 const full=replay(bars,cfg,{asOf:100,arm});
 for(let n=0;n<=100;n++)assert.deepEqual(replay(bars,cfg,{asOf:n,arm}).events,full.events.filter(e=>e.eventAt<=n),'replay prefix '+arm+n);
 assert.deepEqual(replay(bars,cfg,{asOf:100,arm}),full);
}
console.log('PASS trendline: numerical oracle, freeze/plan, strict trigger, next-bar, priority, terminal, H1, snapshot transition, prefix replay');
