'use strict';
// Independent acceptance probes, not imports/copies of the implementation's test oracles.
// Usage: node independent-causal-probes.cjs /absolute/snapshot/root
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const repo=path.resolve(process.argv[2]),root=path.join(repo,'signal-quality-review/trendline-v01');
const X=require(root+'/research-execution'),L=require(root+'/event-ledger'),C=require(root+'/compare.cjs'),N=require(root+'/native-research.cjs');
const manifest=JSON.parse(fs.readFileSync(root+'/fixtures/g2-manifest.json')),fixture=JSON.parse(fs.readFileSync(root+'/fixtures/default-4-3.json'));
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');
function canonical(x){if(x===null||typeof x!=='object')return JSON.stringify(x);if(Array.isArray(x))return '['+x.map(canonical).join(',')+']';return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';}
const digest=x=>hash(canonical(x)),clone=x=>structuredClone(x),results=[];let assertions=0;
function equal(a,b){assert.deepEqual(a,b);assertions++;}function yes(v){assert.ok(v);assertions++;}function throws(f,re){assert.throws(f,re);assertions++;}
function test(name,fn){const before=assertions;try{const detail=fn();results.push({name,status:'PASS',assertions:assertions-before,detail:detail??null});}catch(e){results.push({name,status:'FAIL',assertions:assertions-before,error:e.stack});}}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'p4-independent-causal-'));let serial=0;
function compare(bars,patch={}){const m=clone(manifest),file=path.join(tmp,`data-${serial++}.json`),bytes=JSON.stringify(bars);fs.writeFileSync(file,bytes);Object.assign(m,patch);m.datasets=[{...m.datasets[0],path:file,sha256:hash(bytes),asOf:bars.at(-1).t+m.config.ms}];return C.compare(m,{html:path.join(repo,'bybit-012-scanner-v1.3.0.html')});}
const pick=(r,arm,type)=>{const v=r.events.filter(e=>e.arm===arm&&e.type===type);equal(v.length,1);return v[0];};
const identity=e=>{const {runId,seq,...v}=e;return v;};
const ms=60000,zero={spreadBps:0,entrySlippageBps:0,exitSlippageBps:0,entryFeeBps:0,exitFeeBps:0,funding:'excluded'},plan={atr:10,sl:90,target:120};
const b=(t,o=100)=>({t,o,h:Math.max(o,110),l:Math.min(o,95),c:o}),exec=(bars,costs=zero)=>X.executeTrade(bars,{signalIndex:0,ms,plan,costs});
test('direct boundary: signal, missing, invalid and discontinuous attempt are distinct',()=>{
 const table=[{bars:[],want:['unfilled','missing',null,null,null,null]}, {bars:[b(0)],want:['unfilled','missing',null,null,null,null]}, {bars:[{...b(0),c:0},b(ms)],want:['unfilled','invalid_bar',null,null,null,null]}, {bars:[b(0),{...b(ms),o:0}],want:['unfilled','invalid_bar',1,ms,null,null]}, {bars:[b(0),{...b(ms),t:-1}],want:['unfilled','invalid_bar',1,null,100,null]}, {bars:[b(0),b(2*ms)],want:['unfilled','data_gap',1,2*ms,100,null]}, {bars:[b(0),b(0)],want:['unfilled','data_gap',1,0,100,null]}];
 for(const row of table){const x=exec(row.bars);equal([x.status,x.reason,x.attemptIndex,x.attemptTime,x.attemptOpen,x.attemptFill],row.want);equal([x.entryIndex,x.entryTime,x.entryOpen,x.entryFill,x.netPnl],[null,null,null,null,null]);}return table.length+' manually specified cases';
});
test('direct open decisions ignore 25 future HLC mutations, including invalid values',()=>{
 const patches=[{h:0},{l:200},{c:NaN},{h:Infinity},{h:1000,l:1,c:900}];
 for(const o of [80,90,100,120,140])for(const patch of patches){const x=exec([b(0),{...b(ms,o),...patch}]);equal([x.attemptIndex,x.attemptTime,x.attemptOpen,x.attemptFill],[1,ms,o,o]);if(o===100){equal([x.entryIndex,x.entryTime,x.entryOpen,x.entryFill],[1,ms,100,100]);yes(['unknown','resolved'].includes(x.status));}else{equal([x.status,x.reason,x.entryIndex,x.netPnl],['unfilled','outside_plan',null,null]);}}
 const x=exec([b(0),b(ms,119)],{...zero,entrySlippageBps:100});equal([x.status,x.attemptOpen,x.attemptFill,x.entryFill],['unfilled',119,120.19,null]);
});
function wave(){const knots=[[0,120],[24,90],[40,150],[64,110],[104,180]];return Array.from({length:105},(_,i)=>{let k=0;while(k<knots.length-2&&i>knots[k+1][0])k++;const [u,a]=knots[k],[v,z]=knots[k+1],c=a+(z-a)*(i-u)/(v-u);return {t:i*ms,o:c,h:c+.1,l:c-.1,c};});}
const scenarios=[{arm:'T1',bars:fixture.bars,signal:64},{arm:'H1',bars:wave(),signal:87},{arm:'H0',bars:wave(),signal:87}];
for(const sc of scenarios)test(sc.arm+' full comparator: signal/attempt source, outside-plan open mutation, future noninterference',()=>{
 const k=sc.signal,j=k+1,bars=clone(sc.bars);bars[j]={...bars[j],o:300,h:350};const r=compare(bars),u=pick(r,sc.arm,'unfilled'),s=pick(r,sc.arm,'signal');
 equal([u.reason,u.index,u.eventAt,u.barOpen,u.barClose,u.sourceKind],['outside_plan',j,bars[j].t,bars[j].t,null,'bar_open']);
 equal(u.sourceHash,digest({t:bars[j].t,o:300}));equal(u.signalSource,{index:k,barOpen:bars[k].t,projection:'closed_bar',sourceHash:digest(bars[k])});equal(u.attemptSource,{index:j,barOpen:bars[j].t,projection:'bar_open',sourceHash:digest({t:bars[j].t,o:300})});equal(u.signalSource.sourceHash,s.sourceHash);
 equal([u.payload.signalIndex,u.payload.attemptIndex,u.payload.attemptTime,u.payload.attemptOpen,u.payload.entryIndex,u.payload.entryTime,u.payload.entryOpen,u.payload.entryFill],[k,j,bars[j].t,300,null,null,null,null]);
 const changed=clone(bars);changed[j].o=310;const v=pick(compare(changed),sc.arm,'unfilled');yes(v.eventId!==u.eventId);yes(v.sourceHash!==u.sourceHash);equal(v.signalSource,u.signalSource);equal(v.reason,u.reason);
 for(let n=0;n<4;n++){const future=clone(bars);future[j]={...future[j],h:400+n*20,l:101,c:160+n};const rr=compare(future);equal(identity(pick(rr,sc.arm,'unfilled')),identity(u));equal(identity(pick(rr,sc.arm,'signal')),identity(s));yes(rr.manifest.runId!==r.manifest.runId);}
 const missing=pick(compare(sc.bars.slice(0,j)),sc.arm,'unfilled');equal([missing.index,missing.sourceKind,missing.eventAt,missing.attemptSource,missing.payload.attemptIndex,missing.payload.entryIndex],[k,'closed_bar',sc.bars[k].t+ms,null,null,null]);
 const gap=clone(sc.bars);for(let i=j;i<gap.length;i++)gap[i].t+=ms;const g=pick(compare(gap),sc.arm,'unfilled');equal([g.reason,g.index,g.sourceKind,g.payload.attemptFill,g.payload.entryIndex],['data_gap',j,'bar_open',null,null]);
 return {signal:k,attempt:j,eventId:u.eventId,sourceHash:u.sourceHash};
});
for(const sc of scenarios)test(sc.arm+' fill identity stays fixed while entry-bar future determines outcome',()=>{
 const k=sc.signal,j=k+1,bars=clone(sc.bars),r=compare(bars),f=pick(r,sc.arm,'fill');equal(f.sourceHash,digest({o:bars[j].o,t:bars[j].t}));equal([f.index,f.barClose,f.sourceKind,f.payload.entryIndex],[j,null,'bar_open',j]);
 const changed=clone(bars);changed[j].l=1;const rr=compare(changed);equal(identity(pick(rr,sc.arm,'fill')),identity(f));equal(pick(rr,sc.arm,'outcome').reason,'stop');yes(rr.manifest.runId!==r.manifest.runId);
 const invalid=clone(bars);invalid[j].h=0;throws(()=>compare(invalid),/invalid/); // comparator admission remains strict
});
test('H0 invalid-plan is signal-sourced without an entry attempt',()=>{
 const bars=wave(); // Reuse independent knot times but extreme valid geometry makes frozen SL negative.
 const knots=[[0,2000],[24,1],[40,10000],[64,2],[104,18000]];
 for(let i=0;i<bars.length;i++){let k=0;while(k<knots.length-2&&i>knots[k+1][0])k++;const [u,a]=knots[k],[v,z]=knots[k+1],c=a+(z-a)*(i-u)/(v-u);Object.assign(bars[i],{o:c,h:c+.1,l:c-.1,c});}
 const r=compare(bars,{config:{...manifest.config,swing:0,maxRet:1}}),u=pick(r,'H0','unfilled');
 equal([u.reason,u.sourceKind,u.attemptSource,u.signalSource.index,u.index],['invalid_plan','closed_bar',null,87,87]);equal(u.sourceHash,digest(bars[87]));equal(u.eventAt,88*ms);
 // The semantic no-attempt rejection is correct. Separately report literal nullability promised by CAUSAL-CONTRACT.
 return {payload:u.payload,entryFieldsAbsent:['entryIndex','entryTime','entryOpen','entryFill'].filter(k=>!Object.hasOwn(u.payload,k)),classification:'shape limitation: absent rather than explicit null; not a fill or PnL error'};
});
test('ledger v2 durable roundtrip and explicit v1 rejection',()=>{
 const r=compare(fixture.bars),bytes=r.events.map(e=>JSON.stringify(e)+'\n').join('');equal(L.parseJSONL(bytes,{runId:r.manifest.runId,configHashes:Object.values(r.manifest.armConfigHashes)}),r.events);
 const v1=clone(r.events[0]);v1.schema='trendline-ledger/1';throws(()=>L.parseJSONL(JSON.stringify(v1)+'\n'),/schema_mismatch/);
 const open=pick(r,'T1','fill'),bad=clone(open);bad.barClose=bad.barOpen+ms;throws(()=>L.validateEvent(bad),/source_contract/);
 const out=path.join(tmp,'journal.jsonl'),settings={runId:r.manifest.runId,configHashes:Object.values(r.manifest.armConfigHashes)};const j=L.openLedger(out,settings);for(const e of r.events)equal(j.append(e),true);j.close();yes(j.complete);const resumed=L.openLedger(out,{...settings,resume:true});equal(resumed.append(r.events[0]),false);equal(resumed.events,r.events);resumed.close();
});
test('independent native lifecycle geometry and every-prefix availability',()=>{
 // Hand geometry: p0=(24,89.9),p1=(40,150.1),p2=(64,109.9), confirmed67.
 // close86=148.5 <=150.1; close87=150.25>150.1. No internal high B.
 const native=N.loadNativeObserver(path.join(repo,'bybit-012-scanner-v1.3.0.html')),cfg={...manifest.originalConfig,swing:0,buffer:0,riskEnabled:false};
 const cases=[{name:'clean',signals:[87],obs:[['native_candidate',null,67,64]]},{name:'expiry',config:{expiry:4},signals:[],obs:[['native_candidate',null,67,64],['setup_cancelled','expiry',68,64]]},{name:'p0 breach',mutate:b=>b[68].l=89,signals:[],obs:[['native_candidate',null,67,64],['setup_cancelled','native_p0_violation',68,64]]},{name:'gap',mutate:b=>{for(let i=68;i<b.length;i++)b[i].t+=ms;},signals:[],obs:[['native_candidate',null,67,64],['setup_cancelled','data_gap',68,64]]}];
 for(const c of cases){const bars=wave();c.mutate?.(bars);for(let n=1;n<=bars.length;n++){const r=native(bars.slice(0,n),{...cfg,...c.config});equal(r.signals.filter(e=>e.d===1).map(e=>e.index),c.signals.filter(i=>i<n));equal(r.observations.filter(e=>e.d===1).map(e=>[e.type,e.reason??null,e.index,e.p2.i]),c.obs.filter(e=>e[2]<n));}}
 return {cases:cases.map(c=>c.name),prefixesPerCase:105};
});
fs.rmSync(tmp,{recursive:true,force:true});const output={reviewedDocumentationHead:'8429fe0e0668ebb1186bb0d5dadfae2e4724db9a',reviewedCodeHead:'135d85084ebb8bf0fc608c843e22f22a0bad109a',node:process.version,scope:'independent offline synthetic causal acceptance only',assertions,passed:results.every(r=>r.status==='PASS'),results};console.log(JSON.stringify(output,null,2));if(!output.passed)process.exitCode=1;
