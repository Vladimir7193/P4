// Run: node html-independent-probes.cjs PATH_TO_HTML OUTPUT_JSON
// Executes only inspected pure Engine/EntryCore/Safety blocks in a VM.
// No DOM, fetch, WebSocket, Telegram or application startup. Synthetic != backtest.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const html=fs.readFileSync(process.argv[2],'utf8'),ctx=vm.createContext({});
for(const [name,end] of [['Engine','const Safety='],['Safety','// Early notices'],['EntryCore','const Research=']]){
 const start=html.indexOf('const '+name+'=');
 let stop=html.indexOf(end,start+1);
 if(name==='EntryCore')stop=html.indexOf('\n})();',start)+6;
 assert(start>=0&&stop>start,'pure block located: '+name);
 vm.runInContext(html.slice(start,stop)+`;globalThis.${name}=${name};`,ctx);
}
const {Engine,EntryCore}=ctx,checks=[];
function check(name,fn){fn();checks.push({name,pass:true});}
const cfg={ms:300000,left:2,right:2,swing:.3,buffer:0,expiry:80,span:100,minRet:.1,maxRet:.9,qualityEnabled:false,riskEnabled:false,stopBasis:'p2',minImpulseATR:1,minEfficiency:.2,stopBuffer:.15,minRR:1.5,targetMult:1,maxEntryATR:0,zoneWidth:.2,zoneTouches:2,zoneGap:3,zoneLife:200,maxAgeMin:30,maxAgeBars:2,maxSpreadPct:.1};
let prefixes=0,signals=0,mirrored=0;
for(let seed=1;seed<=8;seed++){
 let state=seed,p=100,bars=[];
 const rnd=()=>((state=(Math.imul(state,1664525)+1013904223)>>>0)/4294967296);
 for(let i=0;i<240;i++){let o=p;p+=Math.sin(i*.19+seed)*.35+(rnd()-.5)*1.2;bars.push({t:i*cfg.ms,o,h:Math.max(o,p)+.05+rnd()*.2,l:Math.min(o,p)-.05-rnd()*.2,c:p});}
 const full=Engine.analyze(bars,cfg);signals+=full.signals.length;
 check('causal closed-bar prefixes seed '+seed,()=>{
  for(let k=40;k<=bars.length;k+=11){
   const actual=Engine.analyze(bars.slice(0,k),cfg).signals;
   const expected=full.signals.filter(s=>s.index<k);
   assert.equal(JSON.stringify(actual),JSON.stringify(expected));prefixes++;
  }
 });
 check('LONG SHORT reflection seed '+seed,()=>{
  const reflected=bars.map(b=>({t:b.t,o:300-b.o,h:300-b.l,l:300-b.h,c:300-b.c}));
  const result=Engine.analyze(reflected,cfg).signals;
  assert.equal(result.length,full.signals.length);
  for(let i=0;i<result.length;i++){assert.equal(result[i].index,full.signals[i].index);assert.equal(result[i].d,-full.signals[i].d);assert(Math.abs(result[i].level+full.signals[i].level-300)<1e-8);mirrored++;}
 });
}
for(const d of [1,-1]){
 const reflect=p=>d===1?p:200-p;
 const bar=(t,l,h,c)=>({t,l:d===1?l:200-h,h:d===1?h:200-l,c:reflect(c),o:reflect(c)});
 const source={id:'synthetic',symbol:'TEST',tf:'5',d,p1:{p:reflect(100)},p0:{p:reflect(80)},p2:{p:reflect(90)},plan:{atr:10},closeTime:300000,bar:{t:0}};
 const c={bandATR:.1,confirmATR:.1,failATR:.2,waitBars:6};
 check('retest separate confirmation, side '+d,()=>{const r=EntryCore.create(source,c);assert.equal(EntryCore.step(r,bar(300000,99.5,103,102),300000),null);assert.equal(r.state,'touched');assert.equal(EntryCore.step(r,bar(600000,100,103,102),300000),'confirmed');});
 check('point2 invalidation wins over reclaim, side '+d,()=>{const r=EntryCore.create(source,c);assert.equal(EntryCore.step(r,bar(300000,89,104,103),300000),'invalid');});
 check('missing candle fails closed, side '+d,()=>{const r=EntryCore.create(source,c);assert.equal(EntryCore.step(r,bar(600000,99,103,102),300000),'gap');});
}
let d1;
check('D1 current HTML reproduces incomplete-window false pass',()=>{
 const tape=new EntryCore.Tape(),end=1000000,start=end-120000;
 for(let i=0;i<=120;i++){const now=start+i*1000;tape.trade([{T:now,p:'1',v:'1',i:String(i),S:i<75?'Sell':'Buy'}],now,30000);}
 tape.book({b:[['1','10']],a:[['1.0001','10']]},end,end);
 const c={flowWindow:120,freshSec:10,minTrades:1,minNotional:0,minDelta:.15,flowSpread:.1,requireFlow:true};
 d1=JSON.parse(JSON.stringify(tape.snapshot(end,c,1,end)));
 assert.equal(d1.count,46);assert.equal(d1.available,true);assert.equal(d1.pass,true);
 assert.equal(d1.deltaRatio,1); // retained final 46 buys; omitted 75 sells
});
const out={baseline_commit:'36490e0ca904cd28798080a1f08597e1d8bd4eee',html_sha256:crypto.createHash('sha256').update(html).digest('hex'),runtime:process.version,scope:'standalone HTML only; synthetic offline checks, NOT trading validation',checks,summary:{groups:checks.length,passed:checks.length,prefix_comparisons:prefixes,synthetic_signals:signals,mirrored_signals:mirrored},D1:{true_count:121,true_delta:(46-75)/121,returned:d1}};
fs.writeFileSync(process.argv[3],JSON.stringify(out,null,2)+'\n');console.log(JSON.stringify(out.summary));
