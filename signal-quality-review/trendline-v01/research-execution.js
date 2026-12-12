'use strict';
// Pure offline LONG execution; OHLC timestamps are OPEN times, prices are per unit.
// grossPnl includes adverse fills but excludes fees; referenceGrossPnl excludes
// fills and fees. Funding is explicitly excluded, never silently assumed zero.
const BPS = 10000;
const HOLD_BARS = 80;
const COST_KEYS = ['spreadBps','entrySlippageBps','exitSlippageBps','entryFeeBps','exitFeeBps'];
const fail = code => { throw new Error(code); };
const positive = x => Number.isFinite(x) && x > 0;
function validateCosts(input) {
  if (!input || COST_KEYS.some(k => !Object.hasOwn(input,k) || !Number.isFinite(input[k]) || input[k] < 0) || input.funding !== 'excluded') fail('invalid_costs');
  return Object.freeze(Object.fromEntries([...COST_KEYS.map(k => [k,input[k]]), ['funding','excluded']]));
}
function validPlan(plan) {
  if (!plan || !['atr','sl','target'].every(k => positive(plan[k])) || !(plan.sl < plan.target)) fail('invalid_plan');
  return Object.freeze({atr:plan.atr,sl:plan.sl,target:plan.target});
}
function freezePlan(input) {
  if (!input) fail('invalid_plan');
  const price = x => typeof x === 'number' ? x : x && x.p;
  const p0=price(input.p0),p1=price(input.p1),p2=price(input.p2),atr=input.atr;
  if (![p0,p1,p2,atr].every(positive) || !(p0 < p2 && p2 < p1)) fail('invalid_plan');
  const plan=validPlan({atr,sl:p2-0.1*atr,target:p2+1.618*(p1-p0)});
  if (!(plan.sl < p2 && p2 < plan.target)) fail('invalid_plan');
  return plan;
}
function validBar(b) {
  return !!b && Number.isSafeInteger(b.t) && b.t>=0 && ['o','h','l','c'].every(k=>positive(b[k])) && b.l<=Math.min(b.o,b.c) && b.h>=Math.max(b.o,b.c) && b.l<=b.h;
}
function validOpen(b) { return !!b && Number.isSafeInteger(b.t) && b.t>=0 && positive(b.o); }
function executeTrade(bars, options) {
  if (!Array.isArray(bars) || !options || !Number.isSafeInteger(options.signalIndex) || options.signalIndex<0 || !Number.isSafeInteger(options.ms) || options.ms<=0) fail('invalid_execution');
  const {signalIndex,ms}=options, plan=validPlan(options.plan), costs=validateCosts(options.costs);
  const base={status:null,reason:null,signalIndex,attemptIndex:null,attemptTime:null,attemptOpen:null,attemptFill:null,entryIndex:null,entryTime:null,entryOpen:null,entryFill:null,exitIndex:null,exitBarOpen:null,exitTime:null,rawExit:null,exitFill:null,holdingBars:0,ambiguous:false,atr:plan.atr,sl:plan.sl,target:plan.target,referenceRisk:null,risk:null,entryFee:null,exitFee:null,totalFees:null,referenceGrossPnl:null,executionCost:null,grossPnl:null,netPnl:null,grossR:null,netR:null,funding:'excluded'};
  const end=(status,reason,extra={})=>Object.freeze({...base,status,reason,...extra});
  const signal=bars[signalIndex];
  if (!signal) return end('unfilled','missing');
  if (!validBar(signal)) return end('unfilled','invalid_bar');
  const entryIndex=signalIndex+1, entry=bars[entryIndex];
  if (!entry) return end('unfilled','missing');
  // Only timestamp/open exist at the attempt. HLC is validated below at outcome time.
  Object.assign(base,{attemptIndex:entryIndex,attemptTime:Number.isSafeInteger(entry.t)&&entry.t>=0?entry.t:null,attemptOpen:positive(entry.o)?entry.o:null});
  if (!validOpen(entry)) return end('unfilled','invalid_bar');
  if (entry.t-signal.t!==ms) return end('unfilled','data_gap');
  const entryFill=entry.o*(1+(costs.spreadBps/2+costs.entrySlippageBps)/BPS);
  if (!Number.isFinite(entryFill)) fail('invalid_execution');
  base.attemptFill=entryFill;
  if (!(entry.o>plan.sl && entry.o<plan.target && entryFill>plan.sl && entryFill<plan.target)) return end('unfilled','outside_plan');
  const risk=entryFill-plan.sl, entryFee=entryFill*costs.entryFeeBps/BPS;
  if (!Number.isFinite(entryFee)) fail('invalid_execution');
  Object.assign(base,{entryIndex,entryTime:entry.t,entryOpen:entry.o,entryFill,referenceRisk:entry.o-plan.sl,risk,entryFee});
  // OHLC barrier hits have unknown intrabar time; never label bar open as fill time.
  function resolve(reason,b,i,rawExit,ambiguous) {
    const exitFill=rawExit*(1-(costs.spreadBps/2+costs.exitSlippageBps)/BPS);
    if (!positive(exitFill)) fail('invalid_execution');
    const exitFee=exitFill*costs.exitFeeBps/BPS;
    const grossPnl=exitFill-entryFill,totalFees=entryFee+exitFee,netPnl=grossPnl-totalFees;
    const referenceGrossPnl=rawExit-entry.o, executionCost=referenceGrossPnl-grossPnl;
    const grossR=grossPnl/risk,netR=netPnl/risk;
    if (![exitFill,exitFee,grossPnl,totalFees,netPnl,referenceGrossPnl,executionCost,grossR,netR].every(Number.isFinite)) fail('invalid_execution');
    return end('resolved',reason,{exitIndex:i,exitBarOpen:b.t,exitTime:reason==='timeout'?b.t+ms:null,rawExit,exitFill,holdingBars:i-entryIndex+1,ambiguous,exitFee,totalFees,referenceGrossPnl,executionCost,grossPnl,netPnl,grossR,netR});
  }
  for(let held=1;held<=HOLD_BARS;held++) {
    const i=entryIndex+held-1,b=bars[i];
    if (!b) return end('right_censored','missing',{holdingBars:held-1});
    if (!validBar(b)) return end('unknown','invalid_bar',{holdingBars:held-1});
    if (held>1 && b.t-bars[i-1].t!==ms) return end('unknown','data_gap',{holdingBars:held-1});
    const stop=b.l<=plan.sl,target=b.h>=plan.target,ambiguous=stop&&target;
    if (stop) return resolve('stop',b,i,Math.min(b.o,plan.sl),ambiguous);
    if (target) return resolve('target',b,i,plan.target,false);
    if (held===HOLD_BARS) return resolve('timeout',b,i,b.c,false);
  }
}
module.exports={freezePlan,validateCosts,executeTrade};
