'use strict';
const assert=require('node:assert/strict');
const {freezePlan,validateCosts,executeTrade}=require('./research-execution');
let assertions=0;
function eq(a,b){assert.deepEqual(a,b);assertions++;}
function near(a,b){assert.ok(Math.abs(a-b)<=1e-10*Math.max(1,Math.abs(b)),`${a} != ${b}`);assertions++;}
function throws(fn,code){assert.throws(fn,e=>e.message===code);assertions++;}
const zero=Object.freeze({spreadBps:0,entrySlippageBps:0,exitSlippageBps:0,entryFeeBps:0,exitFeeBps:0,funding:'excluded'});
const plan=Object.freeze({atr:10,sl:90,target:120}), ms=1000;
const bar=(i,o=100,h=110,l=95,c=100)=>({t:i*ms,o,h,l,c});
const run=(bars,extra={})=>executeTrade(bars,{signalIndex:0,plan,ms,costs:zero,...extra});
const stableBars=n=>Array.from({length:n+1},(_,i)=>bar(i));
// T16: frozen reference levels, no distance/RR/zone filter.
const anchors={p0:{p:80},p1:{p:100},p2:{p:90},atr:10};
const frozen=freezePlan(anchors);eq(frozen,{atr:10,sl:89,target:122.36});eq(Object.isFrozen(frozen),true);
anchors.p2.p=99;eq(frozen.sl,89);eq(freezePlan({p0:80,p1:100,p2:90,atr:10}),frozen);
for(const bad of [null,{}, {p0:0,p1:100,p2:90,atr:10},{p0:80,p1:80,p2:90,atr:10},{p0:80,p1:100,p2:80,atr:10},{p0:80,p1:100,p2:100,atr:10},{p0:80,p1:100,p2:90,atr:0},{p0:80,p1:100,p2:90,atr:NaN},{p0:80,p1:100,p2:90,atr:1000},{p0:1,p1:Number.MAX_VALUE,p2:2,atr:1}]) throws(()=>freezePlan(bad),'invalid_plan');
for(const key of ['atr','sl','target']) for(const value of [0,-1,NaN,Infinity,-Infinity,'10',null]) throws(()=>run(stableBars(1),{plan:{...plan,[key]:value}}),'invalid_plan');
throws(()=>run([],{plan:{atr:1,sl:120,target:90}}),'invalid_plan');
const narrow=freezePlan({p0:1,p1:1.0001,p2:1.00001,atr:0.00001});eq(narrow.sl>0,true);
// Costs must be explicit; no implicit defaults or secret/unknown fields propagated.
eq(validateCosts({...zero,secret:'CANARY'}),zero);eq(Object.isFrozen(validateCosts(zero)),true);
for(const key of Object.keys(zero)) {const x={...zero};delete x[key];throws(()=>validateCosts(x),'invalid_costs');}
for(const key of Object.keys(zero).filter(k=>k!=='funding')) for(const value of [-1,NaN,Infinity,-Infinity,'1',null,undefined]) throws(()=>validateCosts({...zero,[key]:value}),'invalid_costs');
for(const x of [null,undefined,{}, {...zero,funding:0},{...zero,funding:'included'}]) throws(()=>validateCosts(x),'invalid_costs');
throws(()=>executeTrade([],{signalIndex:0,plan,ms}),'invalid_costs');
// T15: exactly next open, signal range/close never used as fill or barriers.
let r=run([bar(0,100,130,80,115),bar(1)]);eq([r.status,r.reason,r.entryFill,r.entryIndex],['right_censored','missing',100,1]);
eq([r.grossPnl,r.netPnl,r.netR],[null,null,null]);
for(const bars of [[],[bar(0)],[bar(0),null,bar(2,100,130,95)]]) {r=run(bars);eq([r.status,r.reason,r.entryIndex],['unfilled','missing',null]);}
for(const t of [0,2000,500,-1000]) {r=run([bar(0),{...bar(1),t},bar(2,100,130,95)]);eq([r.status,r.reason],['unfilled',t<0?'invalid_bar':'data_gap']);}
for(const open of [80,90,120,130]) {r=run([bar(0),bar(1,open,Math.max(open,130),Math.min(open,80))]);eq([r.status,r.reason],['unfilled','outside_plan']);}
r=run([bar(0),bar(1,119,121,95)],{costs:{...zero,entrySlippageBps:100}});eq([r.status,r.reason],['unfilled','outside_plan']);
r=run([bar(0),bar(1,100,110,95)],{costs:{...zero,entrySlippageBps:2000}});eq(r.reason,'outside_plan'); // adverse fill equality at TP
// T17: entry bar hits and later bars, exact touch, conservative ambiguity.
for(const [h,l,reason,exit,ambiguous] of [[110,90,'stop',90,false],[120,95,'target',120,false],[120,90,'stop',90,true],[130,80,'stop',90,true]]) for(const offset of [0,1,5]) {
 const bars=stableBars(offset+1);bars[offset+1]=bar(offset+1,100,h,l);
 r=run(bars);eq([r.status,r.reason,r.rawExit,r.holdingBars,r.ambiguous],['resolved',reason,exit,offset+1,ambiguous]);near(r.grossPnl,exit-100);near(r.netR,(exit-100)/10);
}
r=run([bar(0),bar(1),bar(2,85,100,80,90)]);eq([r.reason,r.rawExit,r.grossPnl],['stop',85,-15]);
r=run([bar(0),bar(1),bar(2,125,130,121,125)]);eq([r.reason,r.rawExit,r.grossPnl],['target',120,20]);
r=run([bar(0),bar(1),bar(2,125,130,85,125)]);eq([r.reason,r.rawExit,r.ambiguous],['stop',90,true]);
// Manually computed all-sided oracle: 20bps full spread => 10bps each side;
// +30bps entry slip -> 100*1.004=100.4; +40bps exit slip ->120*.995=119.4.
// Entry fee 25bps = .251; exit fee 50bps = .597; gross 19; net 18.152.
const costs={spreadBps:20,entrySlippageBps:30,exitSlippageBps:40,entryFeeBps:25,exitFeeBps:50,funding:'excluded'};
r=run([bar(0),bar(1,100,120,95)],{costs});
for(const [k,v] of Object.entries({entryFill:100.4,exitFill:119.4,entryFee:.251,exitFee:.597,totalFees:.848,grossPnl:19,netPnl:18.152,referenceGrossPnl:20,executionCost:1,risk:10.4,referenceRisk:10,grossR:19/10.4,netR:18.152/10.4})) near(r[k],v);
// Gap-stop raw 85 -> 84.575; fee .422875; gross -15.825; net -16.498875.
r=run([bar(0),bar(1),bar(2,85,100,80,90)],{costs});
for(const [k,v] of Object.entries({rawExit:85,exitFill:84.575,entryFee:.251,exitFee:.422875,grossPnl:-15.825,netPnl:-16.498875,netR:-16.498875/10.4})) near(r[k],v);
// T18: entry=1; 79 isn't timeout, 80 is; 81 never influences terminal.
r=run(stableBars(79));eq([r.status,r.reason,r.holdingBars],['right_censored','missing',79]);
const timeoutBars=stableBars(80);timeoutBars[80]=bar(80,100,110,95,103);
r=run(timeoutBars);eq([r.status,r.reason,r.exitIndex,r.holdingBars,r.rawExit,r.exitTime],['resolved','timeout',80,80,103,81000]);near(r.netR,.3);
const expected=r;eq(run([...timeoutBars,{secret:'CANARY'}]),expected);
for(const held of [1,79,80]) {const bars=stableBars(held);bars[held]=bar(held,100,120,95);r=run(bars);eq([r.reason,r.holdingBars],['target',held]);}
for(const held of [2,79,80]) {const bars=stableBars(held);bars[held].t+=1000;r=run(bars);eq([r.status,r.reason,r.holdingBars,r.netPnl],['unknown','data_gap',held-1,null]);}
// Invalid OHLC/timestamp isn't sorted, repaired, skipped or inferred as zero.
for(const bad of [{o:NaN},{h:90},{l:105},{c:0},{t:1.5},{h:Infinity},{l:-1}]) {
 r=run([bar(0),{...bar(1),...bad}]);eq([r.status,r.reason],[Object.hasOwn(bad,'o')||Object.hasOwn(bad,'t')?'unfilled':'unknown','invalid_bar']);
 r=run([bar(0),bar(1),{...bar(2),...bad}]);eq([r.status,r.reason,r.netPnl],['unknown','invalid_bar',null]);
}
for(const index of [-1,.5,NaN,Infinity,'0']) throws(()=>run([],{signalIndex:index}),'invalid_execution');
for(const duration of [0,-1,.5,NaN,Infinity,'1000']) throws(()=>run([],{ms:duration}),'invalid_execution');
throws(()=>executeTrade(null,{signalIndex:0,plan,ms,costs:zero}),'invalid_execution');
// Nonzero signal index, no inspection of prior/future malformed data after resolution.
r=executeTrade([null,bar(1),bar(2,100,120,95),{secret:'CANARY'}],{signalIndex:1,plan,ms,costs:zero});eq([r.entryIndex,r.exitIndex,r.reason],[2,2,'target']);
// No inputs mutated; deterministic output and frozen result; unlisted fields don't leak.
const inputBars=stableBars(80).map(b=>Object.freeze({...b,secret:'CANARY'}));Object.freeze(inputBars);
const options=Object.freeze({signalIndex:0,plan,ms,costs:Object.freeze({...zero,secret:'CANARY'})});
const snapshot=JSON.stringify([inputBars,options]);const a=executeTrade(inputBars,options),b=executeTrade(inputBars,options);
eq(a,b);eq(Object.isFrozen(a),true);eq(JSON.stringify([inputBars,options]),snapshot);eq(JSON.stringify(a).includes('CANARY'),false);
// Every prefix before observed exit remains censored; adding later bars cannot revise it.
const prefix=stableBars(8);prefix[8]=bar(8,100,120,95);
for(let end=2;end<9;end++) eq(run(prefix.slice(0,end)).status,'right_censored');
eq(run([...prefix,...stableBars(4)]),run(prefix));
// Finite cost rates are accepted, but unrepresentable/economically nonpositive
// adverse fills fail explicitly, never produce negative fees or fabricated net.
eq(validateCosts({...zero,exitSlippageBps:20000}).exitSlippageBps,20000);
throws(()=>run([bar(0),bar(1,100,120,95)],{costs:{...zero,exitSlippageBps:10000}}),'invalid_execution');
eq(run([bar(0),bar(1,100,120,95)],{costs:{...zero,entrySlippageBps:Number.MAX_VALUE}}).reason,'outside_plan');
r=run([bar(0),bar(1,100,120,95)]);eq([r.exitBarOpen,r.exitTime],[1000,null]);
console.log(`execution: ${assertions} assertions passed (synthetic only; no quality inference)`);
