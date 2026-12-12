'use strict';
// Candidate-only offline contract, NOT the historical D1 regression script.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto'),path=require('node:path');
const {readPinnedBlock,EXPECTED}=require('./baseline-loader.cjs');
const file=process.argv[2]||path.resolve(__dirname,'../../bybit-012-scanner-v1.3.0.html');
readPinnedBlock(file);const bytes=fs.readFileSync(file),html=bytes.toString(),hash=x=>crypto.createHash('sha256').update(x).digest('hex');assert.equal(hash(bytes),EXPECTED);
function block(name){const marker='const '+name+'=(()=>{';assert.equal(html.split(marker).length,2);const start=html.indexOf(marker),end=html.indexOf('\n})();',start);assert.ok(end>start);return html.slice(start,end+6);}
const names=['Engine','Safety','CCIFilter','EntryCore'],blocks=Object.fromEntries(names.map(n=>[n,block(n)]));
const pure=vm.runInNewContext(names.map(n=>blocks[n]).join('\n')+'\n({Engine,Safety,CCIFilter,EntryCore});',Object.create(null),{timeout:1000});
const plain=x=>JSON.parse(JSON.stringify(x));
const fixture=require('./fixtures/default-4-3.json');
const cfg={...fixture.config,buffer:0,expiry:80,riskEnabled:false,maxEntryATR:0,zoneWidth:.1,zoneTouches:2,zoneLife:80,zoneGap:1,stopBuffer:.1,stopBasis:'p2',targetMult:1.618,maxAgeMin:10,maxAgeBars:3,maxSpreadPct:.2,minRR:0};
const histories=[fixture.bars,fixture.bars.map(v=>({t:v.t,o:300-v.o,h:300-v.l,l:300-v.h,c:300-v.c}))];
const before=histories.map(b=>plain(pure.Engine.analyze(b,cfg)));assert.ok(before[0].early.some(v=>v.d===1));assert.ok(before[1].early.some(v=>v.d===-1));
const inputBefore=JSON.stringify(histories);
const {replay}=require('./trendline-core');const {createCollector}=require('./incremental-replay');
for(const arm of ['T1','H1'])for(const b of histories){replay(b,fixture.config,{asOf:fixture.asOf,arm});const c=createCollector(fixture.config,{arm});c.ingest(b,{asOf:fixture.asOf});createCollector(fixture.config,{arm,snapshot:c.snapshot()});}
assert.deepEqual(histories.map(b=>plain(pure.Engine.analyze(b,cfg))),before);assert.equal(JSON.stringify(histories),inputBefore);
// Safety stays horizontal, with closed freshness/quotes; Entry keeps horizontal p1 and cancel priority.
const signal={id:'baseline',symbol:'TEST',tf:'1',d:1,closeTime:1000000,level:100,p0:{p:80},p1:{p:100},p2:{p:90},plan:{atr:2,sl:89,target:130},bar:{t:940000},rules:cfg};
assert.equal(pure.Safety.assess(signal,{bid1Price:'101',ask1Price:'101.01'},1000000).ok,true);
assert.equal(pure.Safety.assess(signal,{bid1Price:'99',ask1Price:'99.01'},1000000).ok,false);
assert.equal(pure.Safety.assess(signal,{bid1Price:'101',ask1Price:'101.01'},1000000+11*60000).ok,false);
const retest=pure.EntryCore.create(signal,{failATR:1,bandATR:.1,confirmATR:.1,waitBars:10});assert.equal(retest.level,100);assert.equal(pure.EntryCore.step(retest,{t:1000000,o:100,h:105,l:90,c:104},60000),'invalid');
// CCI aggregates only complete closed 7m groups; no future/unclosed partial group can leak.
const minute=Array.from({length:14},(_,i)=>({t:i*60000,o:100,h:101,l:99,c:100}));assert.equal(pure.CCIFilter.aggregate(minute,7*60000).length,1);assert.equal(pure.CCIFilter.aggregate(minute,14*60000-1).length,1);assert.equal(pure.CCIFilter.aggregate(minute.filter((_,i)=>i!==2),14*60000).length,1);
// D1 explicit candidate-only checks: never pass current HTML as old defective baseline.
const flow={flowWindow:120,freshSec:10,minTrades:1,minNotional:0,minDelta:.15,flowSpread:.1,requireFlow:true},end=1000000,start=end-120000;
const row=(t,i,S='Buy')=>({T:t,p:'1',v:'1',i:String(i),S});
function tape(windowMs){const t=new pure.EntryCore.Tape();for(let i=0;i<=120;i++)t.trade([row(start+i*1000,i,i<75?'Sell':'Buy')],start+i*1000,windowMs);t.book({b:[['1','10']],a:[['1.0001','10']]},end,end);return t;}
const d1=tape(30000).snapshot(end,flow,1,end);assert.equal(d1.count,46);assert.equal(d1.deltaRatio,1);assert.equal(d1.pass,false);assert.ok(d1.reasonCodes.includes('incomplete_window'));assert.equal(tape(30000).snapshot(end,{...flow,requireFlow:false},1,end).pass,false);
const healthy=tape(120000).snapshot(end,{...flow,minDelta:0},-1,end);assert.equal(healthy.count,121);assert.equal(healthy.coverage.complete,true);assert.equal(healthy.pass,true);
assert.equal(hash(fs.readFileSync(file)),EXPECTED);
for(const name of names)assert.equal(block(name),blocks[name]);
// Whole file parsed only, never executed. New modules have no DOM/network/Entry/Telegram imports.
for(const match of html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g))new vm.Script(match[1]);
for(const file of ['context-adapter.js','trendline-core.js','incremental-replay.js']){const src=fs.readFileSync(path.join(__dirname,file),'utf8');assert.ok(!/\b(fetch|WebSocket|XMLHttpRequest|localStorage|document|telegram|EntryCore)\b/i.test(src));}
console.log('PASS baseline invariance: exact pinned HTML SHA256, Engine LONG/SHORT off/T1/H1 outputs and inputs identical, Safety/retest/CCI candidate contracts, D1 fail-closed/healthy, pure-only networkless imports');
