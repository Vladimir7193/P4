'use strict';
const {collectContextEvents,contextConfig}=require('./context-adapter');
const clone=x=>JSON.parse(JSON.stringify(x));
function freeze(x){if(x&&typeof x==='object'){Object.freeze(x);Object.values(x).forEach(freeze);}return x;}
function lineAt(A,B,t){if(!A||!B||!(A.t<B.t&&B.p<A.p)||![A.t,A.p,B.t,B.p,t].every(Number.isFinite))throw Error('invalid_anchors');return A.p+(B.p-A.p)*(t-A.t)/(B.t-A.t);}
function levelAt(s,t){return s.arm==='H1'?s.p1.p:lineAt(s.A,s.B,t);}
function terminal(s,type,reason,bar,index,extra={}){return {state:freeze({...s,status:type}),event:freeze({type,reason,key:s.key,arm:s.arm,eventAt:bar.t+s.config.ms,index,...extra})};}
function createSetup(context,bars,config,{arm='T1'}={}){
 if(!['T1','H1'].includes(arm))throw Error('invalid_arm');
 if(context.type!=='context_eligible')throw Error('context_not_eligible');
 // Fixed protocol constants, not optimizable per-run filters.
 const cfg={...contextConfig(config),expiry:80,stopBuffer:0.1,targetMult:1.618};
 const payload=Object.fromEntries(['key','index','eventAt','atr','p0','p1','p2','A','B'].map(k=>[k,context[k]]));
 const s={...clone(payload),arm,config:cfg,armedAt:context.eventAt,armedIndex:context.index,status:'setup_armed'};
 s.plan={atr:s.atr,sl:s.p2.p-0.1*s.atr,target:s.p2.p+1.618*(s.p1.p-s.p0.p)};
 const bar=bars[s.armedIndex];
 if(!bar||bar.t+cfg.ms!==s.armedAt)throw Error('invalid_confirmation_clock');
 const reject=reason=>terminal(s,'setup_rejected',reason,bar,s.armedIndex);
 if(arm==='T1'&&(!s.A||!s.B))return reject('no_anchors');
 if(arm==='T1'&&(!(s.A.t<s.B.t&&s.B.t<s.p2.t&&s.B.p<s.A.p)||s.A.confirmedAt>s.armedAt||s.B.confirmedAt>s.armedAt))return reject('invalid_anchors');
 if(![s.atr,s.plan.sl,s.plan.target].every(v=>Number.isFinite(v)&&v>0)||!(s.plan.sl<s.p2.p&&s.plan.target>s.p2.p))return reject('invalid_plan');
 if(s.armedIndex-s.p2.i>=80)return reject('expiry');
 if(bar.l<=s.p2.p)return reject('p2_violation_on_armed');
 for(let x=s.p2.i;x<=s.armedIndex;x++)if(bars[x].c>levelAt(s,bars[x].t))return reject('missed_before_armed');
 return {state:freeze(s),event:freeze({type:'setup_armed',key:s.key,arm,eventAt:s.armedAt,index:s.armedIndex})};
}
function stepSetup(state,prev,bar,index){
 const s=state;
 if(s.status!=='setup_armed')return {state:s,event:null};
 if(index<=s.armedIndex)return {state:s,event:null};
 if(!bar||!prev||!['t','o','h','l','c'].every(k=>Number.isFinite(bar[k]))||bar.l<=0||bar.h<Math.max(bar.o,bar.c)||bar.l>Math.min(bar.o,bar.c)||bar.h<bar.l)throw Error('invalid_bar');
 if(bar.t-prev.t!==s.config.ms)return terminal(s,'setup_cancelled','data_gap',bar,index);
 if(index-s.p2.i>=80)return terminal(s,'setup_cancelled','expiry',bar,index);
 if(bar.l<=s.p2.p)return terminal(s,'setup_cancelled','p2_violation',bar,index);
 const previousLevel=levelAt(s,prev.t),currentLevel=levelAt(s,bar.t);
 if(prev.c<=previousLevel&&bar.c>currentLevel)return terminal(s,'signal',null,bar,index,{previousLevel,currentLevel,previousClose:prev.c,close:bar.c});
 return {state:s,event:null};
}
function replay(input,config,{asOf,arm='T1'}={}){
 const context=collectContextEvents(input,config,{asOf}),byIndex=new Map(),states=[],events=[];
 for(const e of context.events)if(e.type==='context_eligible'){if(!byIndex.has(e.index))byIndex.set(e.index,[]);byIndex.get(e.index).push(e);}
 for(let i=0;i<context.bars.length;i++){
  for(let n=0;n<states.length;n++){const r=stepSetup(states[n],context.bars[i-1],context.bars[i],i);states[n]=r.state;if(r.event)events.push(r.event);}
  for(const e of byIndex.get(i)||[]){const r=createSetup(e,context.bars,context.config,{arm});states.push(r.state);events.push(r.event);}
 }
 return {contextEvents:context.events,events,states};
}
module.exports={lineAt,levelAt,createSetup,stepSetup,replay};
