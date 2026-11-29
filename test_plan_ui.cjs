/* Offline only. Run test_ui_server.py --port 8877 before this script. */
'use strict';
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 const page=await browser.newPage({viewport:{width:1440,height:1100},acceptDownloads:true});
 // Deterministic snapshots below; disable periodic market/status polling in this test only.
 await page.addInitScript(()=>{window.setInterval=()=>0});
 const errors=[];page.on('pageerror',e=>errors.push(String(e)));
 let count=0;const test=async(name,fn)=>{await fn();count++;console.log('PASS',name)};
 try{
  await page.goto('http://127.0.0.1:8877');
  await page.waitForFunction(()=>chartData?.analysis&&charts.every(c=>c.visible?.length));
  await page.waitForTimeout(400);
  const box=page.locator('.wave-box').nth(2);
  await box.locator('details').first().evaluate(el=>el.open=true);
  await test('explicit start freezes draft and selected model',async()=>{
   await page.evaluate(()=>{
    const c=charts[2],t=Date.now();state.now=t;lastStatusAt=t;lastChartAt=t;offline=false;
    const bars=c.data(),m={id:'plan-model',type:'zigzag',direction:'up',status:'structural_only',degree:'test',confirmed_at:bars.at(-1).t,points:[],evidence:{}};
    chartData.analysis[c.tf]={patterns:[m],levels:[],zones:[],summary:{main_candidate_id:m.id,as_of:t}};
    c.waveRenderKey=null;c.draw();
   });
   await box.locator('[data-plan="direction"]').selectOption('up');
   for(const [k,v] of Object.entries({low:'100',high:'110',cancel:'90',confirm:'108',hours:'24'})){
    await box.locator(`[data-plan="${k}"]`).fill(v);await box.locator(`[data-plan="${k}"]`).dispatchEvent('change');
   }
   await box.locator('[data-plan-action="start"]').click();
   const p=await page.evaluate(()=>waveLoad(waveTrackKey('1'),null));
   assert(p);assert.equal(p.terms.cancel,90);assert.equal(p.model.id,'plan-model');
   assert.equal(await box.locator('[data-plan-action="start"]').isDisabled(),true);
  });
  await test('editing draft does not silently change running conditions',async()=>{
   await box.locator('[data-plan="cancel"]').fill('1');await box.locator('[data-plan="cancel"]').dispatchEvent('change');
   assert.equal(await page.evaluate(()=>waveLoad(waveTrackKey('1'),null).terms.cancel),90);
  });
  await test('snapshot polling catches earlier breach, not just last candle',async()=>{
   await page.evaluate(()=>{
    const p=waveLoad(waveTrackKey('1'),null),t=p.nextT;
    chartData.series['1']=[{t,o:100,h:105,l:89,c:100,v:1},{t:t+60000,o:100,h:109,l:99,c:105,v:1}];
    state.now=t+120000;lastStatusAt=Date.now();waveMonitorSnapshot();charts[2].draw();
   });
   assert.match(await box.locator('.wave-plan-journal').innerText(),/ОТМЕНЁН/);
   assert.equal(await page.evaluate(()=>waveLoad(waveTrackKey('1'),null).events.filter(e=>e.type==='invalidated').length),1);
  });
  await test('reload preserves terminal cancellation and edited draft separately',async()=>{
   await page.reload();await page.waitForFunction(()=>chartData?.analysis&&charts[2].visible?.length);await page.waitForTimeout(400);
   await box.locator('details').first().evaluate(el=>el.open=true);
   assert.match(await box.locator('.wave-plan-journal').innerText(),/ОТМЕНЁН/);
   assert.equal(await box.locator('[data-plan="cancel"]').inputValue(),'1');
  });
  await test('export is valid JSON with fixed model and conditions',async()=>{
   const pending=page.waitForEvent('download');await box.locator('[data-plan-action="export"]').click();
   const download=await pending,p=JSON.parse(fs.readFileSync(await download.path(),'utf8'));
   assert.equal(p.current.status,'invalidated');assert.equal(p.current.terms.cancel,90);assert.equal(p.current.model.id,'plan-model');
  });
  await test('monitor covers all five timeframes even when not displayed',async()=>{
   const statuses=await page.evaluate(()=>{
    const start=Math.floor(Date.now()/30000)*30000-60000;
    for(const tf of ['120','7','1','15s','30s']){
     const step=waveStep(tf),p=PlanTracker.create({direction:'down',cancel:110,hours:24},{now:start,step,lastT:start-step,symbol,tf});
     waveStore(waveTrackKey(tf),p);
     if(tf!=='30s')chartData.series[tf]=[{t:start,o:100,h:111,l:99,c:100,v:1}];
    }
    // Two aligned 15s candles also form the independently observed 30s candle.
    chartData.series['15s'].push({t:start+15000,o:100,h:105,l:99,c:100,v:1});
    state.now=start+7200000;lastStatusAt=Date.now();waveMonitorSnapshot();
    return ['120','7','1','15s','30s'].map(tf=>waveLoad(waveTrackKey(tf),null).status);
   });
   assert.deepEqual(statuses,Array(5).fill('invalidated'));
  });
  await test('missing candles leave a sticky visible coverage warning',async()=>{
   await page.evaluate(()=>{
    const start=Math.floor(Date.now()/60000)*60000,tf='1',step=60000;
    const p=PlanTracker.create({direction:'up',cancel:90,hours:24},{now:start,step,lastT:start-step,symbol,tf});
    waveStore(waveTrackKey(tf),p);
    chartData.series[tf]=[{t:start+2*step,o:100,h:105,l:95,c:100,v:1}];state.now=start+3*step;lastStatusAt=Date.now();waveMonitorSnapshot();charts[2].draw();
   });
   assert.match(await box.locator('.wave-plan-journal').innerText(),/Есть пропуски/);
  });
  await test('draft preview treats an exact touch as cancellation too',async()=>{
   await page.evaluate(()=>{
    const c=charts[2];c.waveBox.querySelector('[data-plan="cancel"]').value=String(c.data().at(-1).l);wavePlanStatus(c);
   });
   assert.match(await box.locator('.wave-plan-status').innerText(),/Уровень отмены нарушен/);
   await page.evaluate(()=>{charts[2].waveBox.querySelector('[data-plan="cancel"]').value='1';wavePlanStatus(charts[2])});
  });
  await test('event list stays expanded while chart redraws',async()=>{
   await box.locator('.wave-plan-journal details').evaluate(el=>el.open=true);
   await page.evaluate(()=>charts[2].draw());
   assert.equal(await box.locator('.wave-plan-journal details').evaluate(el=>el.open),true);
  });
  await test('manual stop and restart preserve previous plan in export history',async()=>{
   await box.locator('[data-plan-action="stop"]').click();
   assert.equal(await page.evaluate(()=>waveLoad(waveTrackKey('1'),null).status),'stopped');
   await page.evaluate(()=>{lastChartAt=Date.now();lastStatusAt=Date.now();offline=false});
   await box.locator('[data-plan-action="start"]').click();
   const result=await page.evaluate(()=>({p:waveLoad(waveTrackKey('1'),null),h:waveLoad(waveTrackKey('1')+':history',[])}));
   assert.equal(result.p.status,'watching');assert.equal(result.h.at(-1).status,'stopped');
  });
  await test('archive disables lifecycle actions and never advances journal',async()=>{
   const before=await page.evaluate(()=>{focusSignal=state.signals[0];charts[2].draw();return localStorage.getItem(waveTrackKey('1'))});
   assert.equal(await box.locator('[data-plan-action="start"]').isDisabled(),true);
   assert.equal(await box.locator('[data-plan-action="stop"]').isDisabled(),true);
   assert.equal(await box.locator('.wave-plan-journal').isHidden(),true);
   assert.equal(await page.evaluate(()=>{waveMonitorSnapshot();return localStorage.getItem(waveTrackKey('1'))}),before);
   await page.evaluate(()=>{focusSignal=null;charts[2].draw()});
  });
  await test('storage failure is reported without claiming a successful start',async()=>{
   await page.evaluate(()=>{
    const key=waveTrackKey('1');localStorage.removeItem(key);
    window.__oldSet=Storage.prototype.setItem;
    Storage.prototype.setItem=function(k,v){if(k===key)throw Error('quota');return window.__oldSet.call(this,k,v)};
    lastChartAt=Date.now();lastStatusAt=Date.now();offline=false;charts[2].draw();
   });
   await box.locator('[data-plan-action="start"]').click();
   assert.equal(await page.evaluate(()=>waveLoad(waveTrackKey('1'),null)),null);
   assert.match(await page.locator('#toast').innerText(),/не сохранён/);
   await page.evaluate(()=>{Storage.prototype.setItem=window.__oldSet});
  });
  await test('narrow layout and runtime errors',async()=>{
   await page.setViewportSize({width:390,height:900});await page.waitForTimeout(100);
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));assert.deepEqual(errors,[]);
  });
  const out=process.env.UI_TEST_OUTPUT||path.join(__dirname,'ui-test-results');fs.mkdirSync(out,{recursive:true});
  await page.setViewportSize({width:1440,height:1100});
  await page.screenshot({path:path.join(out,'plan-ui-wide.png'),fullPage:true});
  console.log(`\n${count} plan browser checks passed (offline).`);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
