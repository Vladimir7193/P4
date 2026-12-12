// Offline synthetic contract checks, NOT a market/profitability backtest.
// Run: node flow-coverage-regression.cjs BASELINE_HTML CANDIDATE_HTML OUTPUT_JSON
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),crypto=require('node:crypto');
function load(path){const html=fs.readFileSync(path,'utf8'),start=html.indexOf('const EntryCore='),end=html.indexOf('\n})();',start)+6,ctx=vm.createContext({});assert(start>=0&&end>start);vm.runInContext(html.slice(start,end)+';globalThis.EntryCore=EntryCore',ctx);return {html,Tape:ctx.EntryCore.Tape};}
const c={flowWindow:120,freshSec:10,minTrades:1,minNotional:0,minDelta:.15,flowSpread:.1,requireFlow:true},end=1000000,start=end-120000;
const row=(t,i,S='Buy')=>({T:t,p:'1',v:'1',i:String(i),S});
function quote(t,now=end){t.book({b:[['1','10']],a:[['1.0001','10']]},now,now);}
function d1(Tape){const t=new Tape();for(let i=0;i<=120;i++)t.trade([row(start+i*1000,i,i<75?'Sell':'Buy')],start+i*1000,30000);quote(t);return t.snapshot(end,c,1,end);}
const baseline=load(process.argv[2]),candidate=load(process.argv[3]),before=d1(baseline.Tape),after=d1(candidate.Tape),checks=[];
assert.equal(before.pass,true);assert.equal(before.count,46);
function check(name,fn){fn();checks.push({name,pass:true});}
check('D1 truncated positive delta cannot pass',()=>{assert.equal(after.count,46);assert.equal(after.deltaRatio,1);assert.equal(after.available,false);assert.equal(after.pass,false);assert.equal(after.coverage.complete,false);assert(after.reasonCodes.includes('incomplete_window'));});
function populated(windowMs=120000){const t=new candidate.Tape();for(let i=0;i<=120;i++)t.trade([row(start+i*1000,i)],start+i*1000,windowMs);quote(t);return t;}
check('full 120s healthy control still passes',()=>{const e=populated().snapshot(end,c,1,end);assert.equal(e.count,121);assert.equal(e.coverage.complete,true);assert.equal(e.pass,true);});
check('120 to 30 collector with frozen 120 request fails',()=>{const t=populated();t.trade([row(end+1000,121)],end+1000,30000);quote(t,end+1000);assert.equal(t.snapshot(end+1000,c,1,end+1000).pass,false);});
check('30 to 120 cannot restore discarded events; rewarm works',()=>{const t=populated(30000);t.trade([row(end+1000,121)],end+1000,120000);quote(t,end+1000);assert.equal(t.snapshot(end+1000,c,1,end+1000).pass,false);for(let i=2;i<=120;i++)t.trade([row(end+i*1000,120+i)],end+i*1000,120000);quote(t,end+120000);assert.equal(t.snapshot(end+120000,c,1,end+120000).pass,true);});
check('requested 30s remains complete after shrink',()=>{const e=populated(30000).snapshot(end,{...c,flowWindow:30},1,end);assert.equal(e.count,31);assert.equal(e.pass,true);});
check('cutoff requested before retention floor fails',()=>{const t=populated(30000);assert.equal(t.snapshot(end-60000,{...c,flowWindow:10},1,end-60000).pass,false);});
check('gap resets epoch and coverage',()=>{const t=populated(),epoch=t.epoch;t.trade([row(end+16000,999)],end+16000,120000);quote(t,end+16000);const e=t.snapshot(end+16000,c,1,end+16000);assert.equal(t.epoch,epoch+1);assert.equal(e.coverage.resetReason,'trade_receive_gap');assert.equal(e.pass,false);});
check('explicit reconnect/reset has no inherited coverage',()=>{const t=populated(),epoch=t.epoch;t.reset('reconnect');assert.equal(t.epoch,epoch+1);assert.equal(t.snapshot(end,c,1,end).pass,false);});
check('new Tape subscription has no inherited coverage',()=>{assert.equal(new candidate.Tape().snapshot(end,c,1,end).pass,false);});
check('overflow fails closed and records reason',()=>{const t=populated();t.trade(Array.from({length:20001},(_,i)=>row(end,100000+i)),end,120000);const e=t.snapshot(end,c,1,end);assert.equal(e.pass,false);assert.equal(e.coverage.resetReason,'buffer_overflow');assert.equal(e.count,0);});
check('sparse stream remains unavailable',()=>{const t=new candidate.Tape();for(let i=0;i<=120;i+=10)t.trade(i===0||i===120?[row(start+i*1000,i)]:[],start+i*1000,120000);quote(t);assert.equal(t.snapshot(end,{...c,minTrades:3},1,end).pass,false);});
check('duplicate and out-of-order events preserve full-window totals',()=>{const t=populated();t.trade([row(end-1000,119),row(end-500,999)],end,120000);const e=t.snapshot(end,c,1,end);assert.equal(e.count,122);assert.equal(e.pass,true);});
check('out-of-order receive time resets conservatively',()=>{const t=populated(),epoch=t.epoch;t.trade([row(end-1000,999)],end-1000,120000);const e=t.snapshot(end-1000,c,1,end-1000);assert.equal(t.epoch,epoch+1);assert.equal(e.coverage.resetReason,'receive_clock_regression');assert.equal(e.pass,false);});
check('incomplete cannot pass with requireFlow disabled',()=>{const t=populated(30000);assert.equal(t.snapshot(end,{...c,requireFlow:false},1,end).pass,false);});
check('threshold and stale event gates unchanged',()=>{const t=populated();assert.equal(t.snapshot(end,c,-1,end).pass,false);assert.equal(t.snapshot(end,c,1,end+11000).pass,false);});
check('Engine Safety and retest state machine unchanged',()=>{for(const [start,end] of [['const Engine=','const Safety='],['const Safety=','// Early notices'],['const EntryCore=',' class Tape{']]){const block=html=>html.slice(html.indexOf(start),html.indexOf(end,html.indexOf(start)+1));assert.equal(block(candidate.html),block(baseline.html));}});
const scripts=[...candidate.html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
check('all inline scripts parse',()=>{assert(scripts.length>0);scripts.forEach(s=>new vm.Script(s));});
const out={scope:'offline synthetic regression, not trading backtest',baselineSha256:crypto.createHash('sha256').update(baseline.html).digest('hex'),candidateSha256:crypto.createHash('sha256').update(candidate.html).digest('hex'),runtime:process.version,checks,summary:{passed:checks.length,total:checks.length},D1:{trueCount:121,trueDelta:(46-75)/121,before,after}};
fs.writeFileSync(process.argv[4],JSON.stringify(out,null,2)+'\n');console.log(out.summary);
