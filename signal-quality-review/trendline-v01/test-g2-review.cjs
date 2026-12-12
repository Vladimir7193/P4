'use strict';
const a=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawnSync}=require('node:child_process');
const {compare,runCLI,verifyComplete}=require('./compare.cjs'),{report}=require('./reporting.cjs'),L=require('./event-ledger');
const source=require('./fixtures/g2-manifest.json'),fixture=require('./fixtures/default-4-3.json'),dir=fs.mkdtempSync(path.join(os.tmpdir(),'p4-review-'));let checks=0;
function ok(x){a.ok(x);checks++;}function eq(x,y){a.deepEqual(x,y);checks++;}function fails(f,re){a.throws(f,re);checks++;}
function scenario(bars,config={}){const m=structuredClone(source),p=path.join(dir,'data-'+checks+'.json');fs.writeFileSync(p,JSON.stringify(bars));Object.assign(m.config,config);m.datasets[0]={...m.datasets[0],path:p,asOf:bars.at(-1).t+m.config.ms,sha256:L.hash(fs.readFileSync(p,'utf8'))};return m;}
function build(knots){return Array.from({length:knots.at(-1)[0]+1},(_,i)=>{let k=0;while(k<knots.length-2&&i>knots[k+1][0])k++;const [u,c]=knots[k],[v,d]=knots[k+1],p=c+(d-c)*(i-u)/(v-u);return {t:i*60000,o:p,h:p+.1,l:p-.1,c:p};});}
// Independent invalid-plan arithmetic: p2=1.9; ATR~768.493 => SL<0.
const invalid=scenario(build([[0,1000],[20,1],[32,10000],[36,9500],[40,9700],[44,9000],[48,9400],[56,2],[65,11000],[80,12000]]),{maxRet:1,swing:5});const ir=compare(invalid);
for(const arm of ['T1','H1'])ok(ir.events.some(e=>e.arm===arm&&e.type==='setup_rejected'&&e.reason==='invalid_plan'&&e.index===59));
const iu=ir.events.find(e=>e.arm==='H0'&&e.type==='unfilled');eq([iu.reason,iu.index,iu.payload.signalIndex],['invalid_plan',65,65]);eq(ir.summary.arms.H0.denominator.candidateVersions,1);eq(ir.summary.arms.H0.denominator.byState,{signal:1});eq(ir.summary.arms.H0.counts.fill,undefined);
// Gap AFTER fill: unknown observed at first post-gap close, no fabricated zero R.
const gap=structuredClone(fixture.bars);for(let i=67;i<gap.length;i++)gap[i].t+=60000;const gm=scenario(gap),gr=compare(gm),u=gr.events.find(e=>e.arm==='T1'&&e.type==='unknown');eq([u.reason,u.index,u.eventAt,u.payload.netR,u.payload.holdingBars],['data_gap',67,gap[67].t+60000,null,2]);eq(gr.summary.arms.T1.meanNetR,null);eq(gr.summary.arms.T1.excursions.mae,null);eq(gr.summary.arms.T1.excursions.mfe,null);eq(gr.summary.matched.rows[0].arms.T1.status,'unknown');
// Gap BEFORE next open and end-of-data never search for a later entry.
const before=structuredClone(fixture.bars);for(let i=65;i<before.length;i++)before[i].t+=60000;const br=compare(scenario(before));eq(br.events.find(e=>e.arm==='T1'&&e.type==='unfilled').reason,'data_gap');const end=compare(scenario(fixture.bars.slice(0,65)));eq(end.events.find(e=>e.arm==='T1'&&e.type==='unfilled').reason,'missing');
// T1 resolved stop in entry bar; all unknown/missing fields stay distinct.
const stopped=structuredClone(fixture.bars);stopped[65].l=98;const sr=compare(scenario(stopped));ok(sr.events.some(e=>e.arm==='T1'&&e.type==='outcome'&&e.reason==='stop'&&e.index===65));const broken=structuredClone(sr.events);delete broken.find(e=>e.type==='outcome').payload.netR;fails(()=>report(broken,60000),/missing_resolved_metric/);
// Extended no-B fixture: paired rows include unmatched/no-signal legs, full coverage retained.
const nr=compare(scenario(build([[0,100],[20,80],[32,140],[56,100],[90,160]])));eq(nr.summary.arms.T1.denominator.rejected,1);eq(nr.summary.arms.H1.denominator.eligible,1);eq(nr.summary.arms.H0.denominator.uniqueNativeLegs,1);eq(nr.summary.matched.rows[0].arms.T1.status,'no_anchors');eq(nr.summary.matched.pairs['T1-H0'].bothResolved,0);eq(nr.summary.matched.pairs['T1-H0'].netRDifference.mean,null);eq(nr.summary.arms.T1.delays.liveReceiveLatency,null);
// Exact default arming=3 bars after p2 close; signal=5 bars after confirmation close.
const dm=scenario(fixture.bars),dr=compare(dm);eq(dr.summary.arms.T1.delays.armingFromP2Close.mean,3);eq(dr.summary.arms.T1.delays.signalFromArmingClose.mean,5);
// Source/closed/excluded/gap accounting is dataset-wide, never an arm denominator.
const extra=structuredClone(dm);extra.datasets[0].asOf-=60000;eq(compare(extra).manifest.datasets[0].unclosedExcluded,1);
eq(gr.manifest.datasets[0].gapCount,1);eq(gr.manifest.datasets[0].sourceBars,gap.length);
// Both-resolved pair: same target, distinct own signal/fill prices; difference is descriptive.
const extended=structuredClone(fixture.bars);for(let i=extended.length;i<97;i++){const c=125+(i-75)*2;extended.push({t:i*60000,o:c,h:i===96?220:c+1,l:c-1,c});}
const er=compare(scenario(extended)),tp=er.summary.matched.pairs['T1-H0'];eq(tp.bothResolved,1);const row=er.summary.matched.rows.find(r=>r.arms.T1.status==='outcome'&&r.arms.H0.status==='outcome');eq(tp.netRDifference.mean,row.arms.T1.netR-row.arms.H0.netR);eq(tp.uncertainty.interval,null);
// H0 native replacement versions are NOT counted as multiple first-p2 eligible legs.
const repl=build([[0,100],[20,80],[32,140],[36,125],[40,132],[44,115],[48,125],[56,100],[64,115],[72,96],[80,115],[88,170],[100,130],[110,150]]).map(b=>({...b,h:b.c+1,l:b.c-1}));const rr=compare(scenario(repl));ok(rr.summary.arms.H0.denominator.candidateVersions>rr.summary.arms.H0.denominator.uniqueNativeLegs);eq(rr.summary.arms.T1.denominator.eligible,2);eq(Object.values(rr.summary.arms.H0.denominator.byState).reduce((s,n)=>s+n,0),rr.summary.arms.H0.denominator.candidateVersions);
// Seeded integration histories exercise native replacement/reject/lifecycle accounting.
let seed=7193;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
for(let run=0;run<16;run++){let p=100,t=0;const bars=Array.from({length:160},(_,i)=>{t+=60000+(i===80&&run%3===0?60000:0);const o=p;p=Math.max(30,p+(rand()-.48)*10);return {t,o,h:Math.max(o,p)+rand()*4,l:Math.min(o,p)-rand()*4,c:p};});const r=compare(scenario(bars,{left:1+run%4,right:1+run%3,swing:(run%5)*.3,span:20+run%50}));eq(r.events.length,r.summary.eventCount);for(const arm of ['T1','H1','H0']){const x=r.summary.arms[arm].counts;eq(x.signal||0,(x.fill||0)+(x.unfilled||0));eq(x.fill||0,(x.outcome||0)+(x.unknown||0)+(x.right_censored||0));}}
const mp=path.join(dir,'manifest.json');fs.writeFileSync(mp,JSON.stringify(gm));const good=path.join(dir,'good');runCLI(mp,good);eq(verifyComplete(good).events,gr.events.length);
for(const artifact of ['manifest.json','events.jsonl','summary.json','counts.csv']){const p=path.join(good,artifact),old=fs.readFileSync(p);fs.appendFileSync(p,' ');fails(()=>verifyComplete(good),/not_complete/);fs.writeFileSync(p,old);}
fs.writeFileSync(path.join(good,'INCOMPLETE'),'contradictory marker');fails(()=>verifyComplete(good),/not_complete/);fs.unlinkSync(path.join(good,'INCOMPLETE'));
// Real runCLI fault injection: each output artifact open/write/fsync/close, ledger partial write,
// final unlink and output read failures. IO failures never earn a consumable COMPLETE.
for(const file of ['INCOMPLETE','manifest.json','events.jsonl','summary.json','counts.csv','COMPLETE.json'])for(const phase of ['open','write','fsync','close']){
 const out=path.join(dir,'fault-'+checks),fds=new Map();let fired=false;const io={...fs};const fault=()=>{fired=true;throw Error('SECRET_CANARY_STORAGE');};
 io.openSync=(p,...args)=>{if(path.basename(p)===file&&phase==='open')fault();const fd=fs.openSync(p,...args);fds.set(fd,path.basename(p));return fd;};
 for(const [name,pname] of [['writeFileSync','write'],['writeSync','write'],['fsyncSync','fsync']])io[name]=(fd,...args)=>{if(!fired&&fds.get(fd)===file&&phase===pname)fault();return fs[name](fd,...args);};
 io.closeSync=fd=>{const hit=!fired&&fds.get(fd)===file&&phase==='close';fs.closeSync(fd);fds.delete(fd);if(hit)fault();};
 fails(()=>runCLI(mp,out,{io}),/^Error: comparison_write_failed_incomplete$/);ok(fired);fails(()=>verifyComplete(out),/not_complete/);
}
for(const kind of ['unlink','read','mkdir']){const out=path.join(dir,'fault-'+checks);let fired=false;const io={...fs};if(kind==='unlink')io.unlinkSync=p=>{if(path.basename(p)==='INCOMPLETE'){fired=true;throw Error('SECRET_CANARY');}return fs.unlinkSync(p);};if(kind==='read')io.readFileSync=(p,...args)=>{if(String(p).startsWith(out)&&path.basename(p)==='events.jsonl'){fired=true;throw Error('SECRET_CANARY');}return fs.readFileSync(p,...args);};if(kind==='mkdir')io.mkdirSync=()=>{fired=true;throw Error('SECRET_CANARY');};fails(()=>runCLI(mp,out,{io}),/^Error: comparison_write_failed_incomplete$/);ok(fired);fails(()=>verifyComplete(out),/not_complete/);}
const beforeBytes=fs.readFileSync(path.join(good,'COMPLETE.json'),'utf8');fails(()=>runCLI(mp,good),/incomplete/);eq(fs.readFileSync(path.join(good,'COMPLETE.json'),'utf8'),beforeBytes);verifyComplete(good);
const bad=path.join(dir,'bad.json');fs.writeFileSync(bad,'SECRET_CANARY');const child=spawnSync(process.execPath,[path.join(__dirname,'compare.cjs'),'--manifest',bad,'--out',path.join(dir,'bad')],{encoding:'utf8'});eq(child.status,1);eq(child.stderr.trim(),'comparison_input_failed');ok(!fs.existsSync(path.join(dir,'bad')));
fs.rmSync(dir,{recursive:true});console.log(`PASS independent G2 review: ${checks} checks; invalid-plan/all arms, gap/missing/resolved integration, denominator/paired/delay/missing metrics, artifact certificate and CLI IO faults; synthetic only`);
