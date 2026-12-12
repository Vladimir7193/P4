'use strict';
// New causal oracle: explicitly NOT the historical full-OHLC attempted-source oracle.
const a=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..'),{executeTrade}=require(path.join(root,'research-execution')),L=require(path.join(root,'event-ledger')),{compare}=require(path.join(root,'compare.cjs'));
let checks=0;const eq=(x,y)=>{a.deepEqual(x,y);checks++;},ok=x=>{a.ok(x);checks++;};
// Oracle serializes known {t,o} independently of ledger helpers.
const sha=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
const ms=1000,plan={atr:10,sl:90,target:120},costs={spreadBps:0,entrySlippageBps:0,exitSlippageBps:0,entryFeeBps:0,exitFeeBps:0,funding:'excluded'},b=(t,o=100,h=110,l=95,c=100)=>({t,o,h,l,c}),run=bars=>executeTrade(bars,{signalIndex:0,ms,plan,costs});
for(const [open,reason] of [[80,'outside_plan'],[90,'outside_plan'],[120,'outside_plan'],[130,'outside_plan']]){
 const x=run([b(0),b(ms,open,Math.max(open,140),Math.min(open,70))]);eq([x.status,x.reason,x.attemptIndex,x.attemptTime,x.attemptOpen,x.attemptFill,x.entryIndex,x.entryOpen],['unfilled',reason,1,ms,open,open,null,null]);
 for(const h of [150,200])eq(run([b(0),b(ms,open,h,60,110)]),x);
}
const missing=run([b(0)]);eq([missing.attemptIndex,missing.attemptTime,missing.entryIndex,missing.reason],[null,null,null,'missing']);
for(const bar of [b(2000),b(0)]){const x=run([b(0),bar]);eq([x.attemptIndex,x.attemptTime,x.entryIndex,x.reason],[1,bar.t,null,'data_gap']);}
for(const bar of [{...b(ms),o:NaN},{...b(ms),t:NaN}]){const x=run([b(0),bar]);eq([x.attemptIndex,x.entryIndex,x.reason],[1,null,'invalid_bar']);}
// Invalid future HLC does not retract an open-time fill; later observation is unknown.
for(const patch of [{h:90},{l:105},{c:0},{h:Infinity}]){const x=run([b(0),{...b(ms),...patch}]);eq([x.status,x.reason,x.entryIndex,x.entryTime,x.entryOpen,x.netPnl],['unknown','invalid_bar',1,ms,100,null]);}
const adverse=executeTrade([b(0),b(ms,119,125,95)],{signalIndex:0,ms,plan,costs:{...costs,entrySlippageBps:100}});eq([adverse.reason,adverse.attemptOpen,adverse.attemptFill,adverse.entryFill],['outside_plan',119,120.19,null]);
const fixture=require(path.join(root,'fixtures/default-4-3.json')),manifest=require(path.join(root,'fixtures/g2-manifest.json')),tmp=fs.mkdtempSync(path.join(os.tmpdir(),'p4-causal-'));
function comparison(bars){const m=structuredClone(manifest),p=path.join(tmp,'bars.json');fs.writeFileSync(p,JSON.stringify(bars));m.datasets[0]={...m.datasets[0],path:p,sha256:L.hash(fs.readFileSync(p,'utf8')),asOf:bars.at(-1).t+m.config.ms};return compare(m);}
function event(r,type){return r.events.find(e=>e.arm==='T1'&&e.type===type);}
const bars=structuredClone(fixture.bars);bars[65]={...bars[65],o:250,h:270,l:110,c:125};const r=comparison(bars),u=event(r,'unfilled'),s=event(r,'signal');
eq([u.index,u.eventAt,u.barOpen,u.barClose,u.sourceKind,u.payload.signalIndex,u.payload.entryIndex],[65,bars[65].t,bars[65].t,null,'bar_open',64,null]);
// stable canonical key order o,t, independent sha helper above.
eq(u.sourceHash,sha({o:250,t:bars[65].t}));eq(u.attemptSource,{index:65,barOpen:bars[65].t,projection:'bar_open',sourceHash:u.sourceHash});eq(u.signalSource,{index:64,barOpen:bars[64].t,projection:'closed_bar',sourceHash:s.sourceHash});
const changed=structuredClone(bars);changed[65].o=260;const r2=comparison(changed),u2=event(r2,'unfilled');ok(u.eventId!==u2.eventId);ok(u.sourceHash!==u2.sourceHash);eq(u.signalSource,u2.signalSource);eq(u.payload.reason,u2.payload.reason);eq(event(r2,'signal').eventId,s.eventId);
const hlc=structuredClone(bars);hlc[65]={...hlc[65],h:400,l:105,c:200};const r3=comparison(hlc),u3=event(r3,'unfilled');const strip=e=>{const {runId,seq,...rest}=e;return rest;};eq(strip(u3),strip(u));ok(r3.manifest.runId!==r.manifest.runId);
// Filled events are likewise open-projected even when later outcome changes.
const normal=comparison(fixture.bars),fill=event(normal,'fill'),stop=structuredClone(fixture.bars);stop[65].l=98;const sr=comparison(stop);eq(strip(event(sr,'fill')),strip(fill));eq(event(sr,'outcome').reason,'stop');eq(fill.barClose,null);eq(fill.sourceHash,sha({o:fixture.bars[65].o,t:fixture.bars[65].t}));
const end=event(comparison(fixture.bars.slice(0,65)),'unfilled');eq([end.index,end.sourceKind,end.attemptSource,end.payload.attemptIndex,end.eventAt],[64,'closed_bar',null,null,fixture.bars[64].t+60000]);
// Version separation: never silently parse/reinterpret a v1 ledger.
eq([L.SCHEMA,L.VERSION],['trendline-ledger/2','trendline-offline/0.1-g2.2']);a.throws(()=>L.validateEvent({...u,schema:'trendline-ledger/1'}),/schema_mismatch/);checks++;
for(const arm of ['T1','H1','H0'])for(const e of normal.events.filter(e=>e.arm===arm&&['fill','unfilled','outcome','unknown','right_censored'].includes(e.type))){ok(e.signalSource!==null);eq(e.payload.signalIndex,e.signalSource.index);if(e.type==='fill')eq(e.sourceKind,'bar_open');}
// H1/H0 use the same explicit causal contract, independently fixed no-B signal79/attempt80.
function build(knots){return Array.from({length:knots.at(-1)[0]+1},(_,i)=>{let k=0;while(k<knots.length-2&&i>knots[k+1][0])k++;const [u,c]=knots[k],[v,d]=knots[k+1],p=c+(d-c)*(i-u)/(v-u);return {t:i*60000,o:p,h:p+.1,l:p-.1,c:p};});}
const noB=build([[0,100],[20,80],[32,140],[56,100],[90,160]]);noB[80]={...noB[80],o:250,h:270};const n=comparison(noB),noB2=structuredClone(noB);noB2[80].o=260;const n2=comparison(noB2);const noB3=structuredClone(noB);noB3[80]={...noB3[80],h:400,l:105,c:200};const n3=comparison(noB3);
for(const arm of ['H1','H0']){const find=r=>r.events.find(e=>e.arm===arm&&e.type==='unfilled');const x=find(n),y=find(n2),z=find(n3);eq([x.index,x.payload.signalIndex,x.sourceKind,x.payload.entryIndex],[80,79,'bar_open',null]);eq(x.sourceHash,sha({o:250,t:noB[80].t}));ok(x.eventId!==y.eventId);eq(strip(x),strip(z));eq(x.signalSource,y.signalSource);const miss=comparison(noB.slice(0,80)).events.find(e=>e.arm===arm&&e.type==='unfilled');eq([miss.attemptSource,miss.payload.attemptIndex,miss.payload.entryIndex],[null,null,null]);}
const invalid=build([[0,1000],[20,1],[32,10000],[36,9500],[40,9700],[44,9000],[48,9400],[56,2],[65,11000],[80,12000]]);const im=structuredClone(manifest),ip=path.join(tmp,'invalid.json');fs.writeFileSync(ip,JSON.stringify(invalid));Object.assign(im.config,{maxRet:1,swing:5});im.datasets[0]={...im.datasets[0],path:ip,sha256:L.hash(fs.readFileSync(ip,'utf8')),asOf:81*60000};const ir=compare(im),iu=ir.events.find(e=>e.arm==='H0'&&e.type==='unfilled');eq([iu.reason,iu.index,iu.sourceKind,iu.attemptSource,iu.signalSource.index,iu.payload.signalIndex],['invalid_plan',65,'closed_bar',null,65,65]);eq(iu.signalSource.sourceHash,iu.sourceHash);
fs.rmSync(tmp,{recursive:true});console.log(`PASS new causal source oracle: ${checks} checks; synthetic only; no full G2 acceptance`);
