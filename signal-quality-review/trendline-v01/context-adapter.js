'use strict';
// Offline only. Input times are bar OPEN times; all availability uses CLOSE times.
const fields=['ms','left','right','swing','span','minRet','maxRet','qualityEnabled','minImpulseATR','minEfficiency'];
function contextConfig(input){
 const c=Object.fromEntries(fields.map(k=>[k,input[k]]));
 for(const k of fields.filter(k=>k!=='qualityEnabled'))if(!Number.isFinite(c[k]))throw Error('invalid_config:'+k);
 if(!Number.isSafeInteger(c.ms)||c.ms<=0||!Number.isInteger(c.left)||c.left<1||!Number.isInteger(c.right)||c.right<1||!Number.isInteger(c.span)||c.span<1||c.swing<0||c.minRet<0||c.maxRet>1||c.minRet>c.maxRet||c.minImpulseATR<0||c.minEfficiency<0||c.minEfficiency>1||typeof c.qualityEnabled!=='boolean')throw Error('invalid_config');
 return Object.freeze(c);
}
function validateBars(input,{ms,asOf}){
 if(!Array.isArray(input)||!Number.isSafeInteger(ms)||ms<=0||!Number.isFinite(asOf))throw Error('invalid_input_contract');
 let last=-Infinity;
 return input.map((v,i)=>{
  if(!v||!['t','o','h','l','c'].every(k=>Number.isFinite(v[k]))||!Number.isSafeInteger(v.t)||v.t<0||v.t<=last||v.l<=0||v.h<Math.max(v.o,v.c)||v.l>Math.min(v.o,v.c)||v.h<v.l)throw Error('invalid_bar:'+i);
  last=v.t;return Object.freeze(Object.fromEntries(['t','o','h','l','c'].map(k=>[k,v[k]])));
 }).filter(v=>v.t+ms<=asOf);
}
function atr(b,ms,n=14){let sum=0,prev,count=0,last;return b.map(v=>{
 if(last&&v.t-last.t!==ms){sum=0;prev=undefined;count=0;last=undefined;}
 const tr=last?Math.max(v.h-v.l,Math.abs(v.h-last.c),Math.abs(v.l-last.c)):v.h-v.l;last=v;count++;
 if(count<=n){sum+=tr;if(count===n)prev=sum/n;}else prev=(prev*(n-1)+tr)/n;
 return prev??NaN;
});}
function quality(b,p0,p1,a1){let path=0;for(let x=p0.i+1;x<=p1.i;x++)path+=Math.abs(b[x].c-b[x-1].c);return {impulseATR:a1>0?Math.abs(p1.p-p0.p)/a1:0,efficiency:path>0?Math.min(1,Math.abs(b[p1.i].c-b[p0.i].c)/path):0};}
function collectContextEvents(input,config,{asOf}){
 const cfg=contextConfig(config),b=validateBars(input,{ms:cfg.ms,asOf}),a=atr(b,cfg.ms),piv=[],rawHighs=[],events=[],consumed=new Set();let lastShape='';
 function add(p,threshold){const last=piv.at(-1);if(!last){piv.push(p);return true;}if(p.i<=last.i)return false;if(p.k===last.k){if(p.k*(p.p-last.p)>0){piv[piv.length-1]=p;return true;}return false;}if(p.k*(p.p-last.p)>0&&Math.abs(p.p-last.p)>=threshold){piv.push(p);if(piv.length>24)piv.shift();return true;}return false;}
 for(let i=0;i<b.length;i++){
  const eventAt=b[i].t+cfg.ms;
  if(i&&b[i].t-b[i-1].t!==cfg.ms){piv.length=0;rawHighs.length=0;lastShape='';events.push({type:'data_gap',index:i,eventAt});}
  const j=i-cfg.right;let changed=false;
  if(j>=cfg.left&&Number.isFinite(a[i])){
   let hi=true,lo=true,continuous=true;
   for(let x=j-cfg.left;x<=i;x++){if(x>j-cfg.left&&b[x].t-b[x-1].t!==cfg.ms)continuous=false;if(x===j)continue;if(b[x].h>b[j].h||(x>j&&b[x].h===b[j].h))hi=false;if(b[x].l<b[j].l||(x>j&&b[x].l===b[j].l))lo=false;}
   const point=k=>({p:k===1?b[j].h:b[j].l,k,i:j,t:b[j].t,confirmedAt:eventAt});
   if(continuous&&hi){const p=point(1);rawHighs.push({...p,dual:lo});events.push({type:'raw_high',index:i,eventAt,pivot:{...p,dual:lo}});if(!lo)changed=add(p,a[i]*cfg.swing)||changed;}
   if(continuous&&lo){const p=point(-1);events.push({type:'raw_low',index:i,eventAt,pivot:{...p,dual:hi}});if(!hi)changed=add(p,a[i]*cfg.swing)||changed;}
  }
  if(!changed||piv.length<3)continue;
  const [p0,p1,p2]=piv.slice(-3),shape=[p0.t,p1.t,p2.t,p0.p,p1.p,p2.p].join('/');
  if(shape===lastShape)continue;lastShape=shape;
  if(p1.k!==1)continue;
  const key=p0.t+'_'+p1.t,len=Math.abs(p1.p-p0.p),ret=Math.abs(p1.p-p2.p)/len,stats=quality(b,p0,p1,a[p1.i]);let reason=null;
  if(!(len>0&&p2.p>p0.p&&p1.p>p2.p))reason='geometry';
  else if(ret<cfg.minRet||ret>cfg.maxRet)reason='retracement';
  else if(p2.i-p0.i>cfg.span)reason='span';
  else if(b.slice(p2.i+1,i+1).some(v=>v.l<=p0.p))reason='p0_violation_before_armed';
  else if(cfg.qualityEnabled&&(stats.impulseATR<cfg.minImpulseATR||stats.efficiency<cfg.minEfficiency))reason='quality';
  else if(consumed.has(key))reason='leg_consumed';
  const payload={index:i,eventAt,key,p0:{...p0},p1:{...p1},p2:{...p2},ret,quality:stats,atr:a[i]};
  if(reason){events.push({type:'context_rejected',reason,...payload});continue;}
  consumed.add(key);
  // Select the last admissible raw high. Never retry an older B after setup rejection.
  const eligible=rawHighs.filter(p=>!p.dual&&p.t>p1.t&&p.t<p2.t&&p.p<p1.p&&p.confirmedAt<=eventAt);
  events.push({type:'context_eligible',...payload,A:{...p1},B:eligible.length?{...eligible.at(-1)}:null});
 }
 return {bars:b,atr:a,events,config:cfg};
}
module.exports={contextConfig,validateBars,atr,quality,collectContextEvents};
