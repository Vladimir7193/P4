'use strict';
// Instrument ONLY the hash-checked pure block, never HTML/UI/network.
// Probe observes context just BEFORE native horizontal gates; native chain code unchanged.
const assert=require('node:assert/strict'),vm=require('node:vm'),path=require('node:path');
const {readPinnedBlock}=require('./baseline-loader.cjs');
const {collectContextEvents}=require('./context-adapter');
let block=readPinnedBlock(process.argv[2]||path.resolve(__dirname,'../../bybit-012-scanner-v1.3.0.html'));
function insert(marker,prefix){assert.equal(block.split(marker).length,2,'unique probe marker');block=block.replace(marker,prefix+marker);}
insert('if(contiguous&&hi){',`if(contiguous&&hi)probe.raw.push({i:j,t:b[j].t,p:b[j].h,k:1,confirmedAt:b[i].t+cfg.ms,dual:lo});\n    `);
insert('if(len>0&&d*(p2.p-p0.p)>0',`if(d===1&&len>0&&p2.p>p0.p&&p1.p>p2.p&&ret>=cfg.minRet&&ret<=cfg.maxRet&&p2.i-p0.i<=cfg.span){
 let valid=true;for(let x=p2.i+1;x<=i;x++)if(b[x].l<=p0.p)valid=false;
 const stats=quality(b,p0,p1,a[p1.i]);
 if(valid&&(!cfg.qualityEnabled||(stats.impulseATR>=cfg.minImpulseATR&&stats.efficiency>=cfg.minEfficiency))&&!probe.used.has(key)){
 probe.used.add(key);probe.eligible.push({key,index:i,eventAt:b[i].t+cfg.ms,p0:{...p0},p1:{...p1},p2:{...p2},atr:a[i],ret,quality:stats});}}
     `);
const probe={raw:[],eligible:[],used:new Set()};
const engine=vm.runInNewContext(block+'\nEngine;',{probe},{timeout:1000});
let seed=7193;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
for(let run=0;run<48;run++){
 const cfg={ms:60000,left:1+run%4,right:1+run%3,swing:(run%5)*.3,span:20+run%50,minRet:.1,maxRet:.9,qualityEnabled:run%2===0,minImpulseATR:1,minEfficiency:.1,buffer:0,expiry:80,riskEnabled:false,maxEntryATR:0,zoneWidth:.1,zoneTouches:2,zoneLife:80,zoneGap:1,stopBuffer:.1,stopBasis:'p2',targetMult:1.618};
 let price=100,t=0;const bars=Array.from({length:160},(_,i)=>{
  t+=cfg.ms+(i===80&&run%3===0?cfg.ms:0);const o=price;price=Math.max(30,price+(rand()-.48)*10);return {t,o,h:Math.max(o,price)+rand()*4,l:Math.min(o,price)-rand()*4,c:price};
 });
 probe.raw.length=0;probe.eligible.length=0;probe.used.clear();engine.analyze(bars,cfg);
 const r=collectContextEvents(bars,cfg,{asOf:bars.at(-1).t+cfg.ms});
 const plain=x=>JSON.parse(JSON.stringify(x));
 assert.deepEqual(r.events.filter(e=>e.type==='raw_high').map(e=>e.pivot),plain(probe.raw),'raw parity '+run);
 const comparable=e=>({key:e.key,index:e.index,eventAt:e.eventAt,p0:{p:e.p0.p,k:e.p0.k,i:e.p0.i,t:e.p0.t},p1:{p:e.p1.p,k:e.p1.k,i:e.p1.i,t:e.p1.t},p2:{p:e.p2.p,k:e.p2.k,i:e.p2.i,t:e.p2.t},atr:e.atr,ret:e.ret,quality:e.quality});
 assert.deepEqual(r.events.filter(e=>e.type==='context_eligible').map(comparable),plain(probe.eligible).map(comparable),'first eligible parity '+run);
}
console.log('PASS parity: 48 seeded histories x 160 bars, native alternating chain/raw highs/geometry/quality/p0-validity before horizontal gates');
