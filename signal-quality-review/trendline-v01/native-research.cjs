'use strict';
// Instrument only a hash-verified pure block. Native outputs are checked against
// the uninstrumented Engine on every call. No HTML or native decision is changed.
const vm=require('node:vm');const {readPinnedBlock,loadBaseline}=require('./baseline-loader.cjs');
function loadNativeObserver(html){
 let block=readPinnedBlock(html);
 function replace(needle,replacement){if(block.split(needle).length!==2)throw Error('native_observer_marker');block=block.replace(needle,replacement);}
 replace('function analyze(b,cfg){','function analyze(b,cfg){const observations=[];');
 replace("if(shape!==lastShape){lastShape=shape;active=null;","if(shape!==lastShape){lastShape=shape;if(active)observations.push({type:'setup_cancelled',reason:'native_context_replaced',index:i,...active});active=null;");
 replace("else active={p0:{...p0},p1:{...p1},p2:{...p2},d,key,level,confirmed:b[i].t,ret,atr:a[i],quality:stats};","else {active={p0:{...p0},p1:{...p1},p2:{...p2},d,key,level,confirmed:b[i].t,ret,atr:a[i],quality:stats};observations.push({type:'native_candidate',index:i,...active});}");
 replace("if(i&&b[i].t-b[i-1].t!==cfg.ms){piv.length=0;zones.length=0;active=null;lastShape='';}","if(i&&b[i].t-b[i-1].t!==cfg.ms){if(active)observations.push({type:'setup_cancelled',reason:'data_gap',index:i,...active});piv.length=0;zones.length=0;active=null;lastShape='';}");
 replace("if(i-q.p2.i>=cfg.expiry||q.d*(against-q.p0.p)<=0||(i>q.p2.i+cfg.right&&q.d*(against-q.p2.p)<0)){active=null;continue;}","if(i-q.p2.i>=cfg.expiry||q.d*(against-q.p0.p)<=0||(i>q.p2.i+cfg.right&&q.d*(against-q.p2.p)<0)){observations.push({type:'setup_cancelled',reason:i-q.p2.i>=cfg.expiry?'expiry':q.d*(against-q.p0.p)<=0?'native_p0_violation':'native_p2_violation',index:i,...q});active=null;continue;}");
 replace("if(q.d*(b[i].c-q.level)>0){","if(q.d*(b[i].c-q.level)>0){if(!(i>0&&q.d*(b[i-1].c-q.level)<=0))observations.push({type:'setup_cancelled',reason:'native_above_without_crossover',index:i,...q});");
 replace('if(plan.reject)rejected[plan.reject]++;',"if(plan.reject){rejected[plan.reject]++;observations.push({...q,type:'native_plan_rejected',reason:'native_plan_'+plan.reject,index:i});}");
 replace('return {signals,early,active:active?{...active,bar:b.at(-1)}:null,rejected};','return {signals,early,active:active?{...active,bar:b.at(-1)}:null,rejected,observations};');
 const observer=vm.runInNewContext(block+'\nEngine;',Object.create(null),{timeout:1000}),native=loadBaseline(html);
 return (bars,config)=>{const observed=JSON.parse(JSON.stringify(observer.analyze(bars,config))),original=JSON.parse(JSON.stringify(native.analyze(bars,config)));const {observations,...result}=observed;if(JSON.stringify(result)!==JSON.stringify(original))throw Error('native_observer_parity');return observed;};
}
module.exports={loadNativeObserver};
