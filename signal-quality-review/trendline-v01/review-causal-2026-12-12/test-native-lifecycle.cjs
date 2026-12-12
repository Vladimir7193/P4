'use strict';
// Handwritten analytical cases, not expected=actual from analyze/replay.
// Independent geometry: p0=(20,79.9),p1=(32,140.1),p2=(56,99.9),
// right=3 => confirmation59. Close79=100+23*60/34>140.1; close78<140.1.
// Wick139 at65 confirms68 and replaces the alternating context, without breakout.
const a=require('node:assert/strict'),path=require('node:path'),root=path.resolve(__dirname,'..');
const {loadNativeObserver}=require(path.join(root,'native-research.cjs')),{replay}=require(path.join(root,'trendline-core'));
const m=require(path.join(root,'fixtures/g2-manifest.json')),cfg={...m.originalConfig,buffer:0,riskEnabled:false,swing:0},native=loadNativeObserver(path.resolve(root,'../../bybit-012-scanner-v1.3.0.html'));
function bars(){const knots=[[0,100],[20,80],[32,140],[56,100],[90,160]];return Array.from({length:91},(_,i)=>{let k=0;while(k<knots.length-2&&i>knots[k+1][0])k++;const [u,c]=knots[k],[v,d]=knots[k+1],p=c+(d-c)*(i-u)/(v-u);return {t:i*60000,o:p,h:p+.1,l:p-.1,c:p};});}
const candidate=['native_candidate',null,59,56],cancel=(reason,index)=>['setup_cancelled',reason,index,56];
const table=[
 {name:'no-B native trigger, T1 reject',obs:[candidate],signals:[79]},
 {name:'confirmation-bar crossover',mutate:b=>b[59]={t:59*60000,o:142,h:143,l:110,c:142},obs:[candidate],signals:[59]},
 // Preconfirmation close58 above level invalidates native admission: NOT a fabricated cancellation event.
 {name:'already-above without crossover',mutate:b=>{for(const i of [58,59])b[i]={t:i*60000,o:142,h:143,l:110,c:142};},obs:[],signals:[]},
 {name:'expiry at p2+5',config:{expiry:5},obs:[candidate,cancel('expiry',61)],signals:[]},
 {name:'p0 breach',mutate:b=>b[60].l=79,obs:[candidate,cancel('native_p0_violation',60)],signals:[]},
 {name:'lower p2 replaces only after confirmation',mutate:b=>b[60].l=99,obs:[candidate,cancel('native_p2_violation',60),['native_candidate',null,63,60]],signals:[79]},
 {name:'gap resets context',mutate:b=>{for(let i=60;i<b.length;i++)b[i].t+=60000;},obs:[candidate,cancel('data_gap',60)],signals:[]},
 {name:'native plan distance reject',config:{riskEnabled:true,maxEntryATR:.01},obs:[candidate,['native_plan_rejected','native_plan_distance',79,56]],signals:[]},
 {name:'new context wick without crossover',mutate:b=>b[65].h=139,obs:[candidate,cancel('native_context_replaced',68)],signals:[]}
];
let checks=0;
for(const t of table){const b=bars();t.mutate?.(b);const c={...cfg,...t.config},r=native(b,c);a.deepEqual(r.observations.filter(e=>e.d===1).map(e=>[e.type,e.reason??null,e.index,e.p2.i]),t.obs,t.name);a.deepEqual(r.signals.filter(e=>e.d===1).map(e=>e.index),t.signals,t.name);checks+=2;
 // Every prefix has only observations/signals actually available by its close.
 for(const n of [59,60,61,62,64,69,79,80,91]){const prefix=native(b.slice(0,n),c);a.deepEqual(prefix.observations.filter(e=>e.d===1).map(e=>[e.type,e.reason??null,e.index,e.p2.i]),t.obs.filter(e=>e[2]<n),t.name+' prefix '+n);a.deepEqual(prefix.signals.filter(e=>e.d===1).map(e=>e.index),t.signals.filter(i=>i<n));checks+=2;}
}
const t1=replay(bars(),{...m.config,swing:0},{asOf:91*60000,arm:'T1'});a.ok(t1.events.some(e=>e.type==='setup_rejected'&&e.reason==='no_anchors'&&e.index===59));checks++;
console.log(`PASS handwritten native lifecycle table: ${checks} checks, ${table.length} cases; observer parity retained; synthetic only; no complete pre-horizontal reject ledger claim`);
