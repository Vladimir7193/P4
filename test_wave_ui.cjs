/* Offline browser checks. Start test_ui_server.py --port 8877 first. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {execFileSync}=require('node:child_process');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 const page=await browser.newPage({viewport:{width:1440,height:1100}});
 const errors=[],passed=[];page.on('pageerror',e=>errors.push(String(e)));
 const test=async(name,fn)=>{await fn();passed.push(name);console.log('PASS',name)};
 try{
  await page.goto('http://127.0.0.1:8877');
  await page.waitForFunction(()=>chartData?.analysis&&charts.every(c=>c.visible?.length));
  // Snapshot-driven rendering checks must not race the fixture's refresh timer.
  await page.waitForFunction(()=>!chartBusy&&!contextBusy);
  await page.evaluate(()=>{chartBusy=true});
  await test('five interval analyses and four separate research panels',async()=>{
   assert.equal(await page.locator('.wave-box').count(),4);
   assert.deepEqual(await page.evaluate(()=>Object.keys(chartData.analysis).sort()),['1','120','15s','30s','7']);
   assert.equal(await page.evaluate(()=>chartData.analysis_is_signal),false);
  });
  await test('real analyzer double/triple zigzags display their component tree',async()=>{
   const samples=JSON.parse(execFileSync(process.env.PYTHON||'python',['-c',
    'import json; from test_wave_complex import candle_fixture,STEP; from wave_analysis import analyze; print(json.dumps([analyze(candle_fixture(t),STEP) for t in (False,True)]))'],{cwd:__dirname,encoding:'utf8'}));
   for(let i=0;i<samples.length;i++){
    const kind=i?'triple_zigzag':'double_zigzag';
    const model=samples[i].patterns.find(p=>p.type===kind);
    assert(model,'synthetic candles must produce the actual model');
    await page.evaluate(({sample,id})=>{
     const c=charts[2];window.__savedAnalysis=chartData.analysis['1'];
     chartData.analysis['1']=sample;c.waveChoice=id;c.waveRenderKey=null;c.draw();
    },{sample:samples[i],id:model.id});
    const box=page.locator('.wave-box').nth(2);
    await box.locator(':scope > details').evaluate(e=>e.open=true);
    assert.match(await box.locator('.wave-title').innerText(),i?/Тройной зигзаг/:/Двойной зигзаг/);
    const evidence=box.locator('.wave-evidence');
    await evidence.locator('.wave-tree-node').first().locator('summary').first().click();
    assert.match(await evidence.innerText(),i?/X2/:/W/);
    assert.match(await evidence.innerText(),/не полная проверка/);
    assert.match(await evidence.innerText(),/Старший контекст не проверен/);
    const levels=evidence.locator('.wave-level-details');
    await levels.locator('summary').click();
    assert.match(await levels.innerText(),/P2 \+ \(P1 - P0\)|P4 \+ \(P1 - P0\)/);
    assert.match(await levels.innerText(),/не торговый стоп/);
    assert.match(await levels.innerText(),/UTC/);
    await page.evaluate(()=>{
     chartData.analysis['1']=window.__savedAnalysis;delete window.__savedAnalysis;
     charts[2].waveChoice='auto';charts[2].waveRenderKey=null;charts[2].draw();
    });
   }
  });
  await test('real ending diagonal shows unresolved root context and measured levels',async()=>{
   const sample=JSON.parse(execFileSync(process.env.PYTHON||'python',['-c',
    'import json; from test_wave_ending import candle_fixture,STEP; from wave_analysis import analyze; print(json.dumps(analyze(candle_fixture(),STEP)))'],{cwd:__dirname,encoding:'utf8'}));
   const model=sample.patterns.find(p=>p.type==='ending_diagonal');assert(model);
   assert.equal(model.status,'structural_only');assert.equal(model.evidence.elliott_fully_validated,false);
   await page.evaluate(({sample,id})=>{window.__endingSaved=chartData.analysis['1'];chartData.analysis['1']=sample;charts[2].waveChoice=id;charts[2].waveRenderKey=null;charts[2].draw()},{sample,id:model.id});
   const box=page.locator('.wave-box').nth(2);await box.locator(':scope > details').evaluate(e=>e.open=true);
   assert.match(await box.locator('.wave-title').innerText(),/Конечная диагональ/);
   const evidence=box.locator('.wave-evidence');
   assert.match(await evidence.innerText(),/положение в родителе не подтверждено/);
   await evidence.locator('.wave-level-details summary').click();
   assert.match(await evidence.innerText(),/partial_ending_diagonal_measured_boundary/);
   await page.evaluate(()=>{chartData.analysis['1']=window.__endingSaved;delete window.__endingSaved;charts[2].waveChoice='auto';charts[2].waveRenderKey=null;charts[2].draw()});
  });
  await test('real leading diagonal shows initial context, subset and measured levels',async()=>{
   const sample=JSON.parse(execFileSync(process.env.PYTHON||'python',['-c',
    'import json; from test_wave_leading import candle_fixture,STEP; from wave_analysis import analyze; print(json.dumps(analyze(candle_fixture(),STEP)))'],{cwd:__dirname,encoding:'utf8'}));
   const model=sample.patterns.find(p=>p.type==='leading_diagonal');assert(model);
   assert.equal(model.status,'structural_only');assert.equal(model.evidence.elliott_fully_validated,false);
   await page.evaluate(({sample,id})=>{window.__leadingSaved=chartData.analysis['1'];chartData.analysis['1']=sample;charts[2].waveChoice=id;charts[2].waveRenderKey=null;charts[2].draw()},{sample,id:model.id});
   const box=page.locator('.wave-box').nth(2);await box.locator(':scope > details').evaluate(e=>e.open=true);
   assert.match(await box.locator('.wave-title').innerText(),/Начальная диагональ/);
   const evidence=box.locator('.wave-evidence');
   assert.match(await evidence.innerText(),/начальное положение в родителе не подтверждено/);
   assert.match(await evidence.innerText(),/сужающийся вариант с пятью зигзагами/);
   assert.match(await evidence.innerText(),/ограниченное подмножество/);
   await evidence.locator('.wave-level-details summary').click();
   assert.match(await evidence.innerText(),/partial_leading_diagonal_measured_boundary/);
   assert.match(await evidence.innerText(),/не торговый стоп/);
   await page.evaluate(()=>{chartData.analysis['1']=window.__leadingSaved;delete window.__leadingSaved;charts[2].waveChoice='auto';charts[2].waveRenderKey=null;charts[2].draw()});
  });
  await test('real expanding leading 33333 shows its form and unresolved root',async()=>{
   const sample=JSON.parse(execFileSync(process.env.PYTHON||'python',['-c',
    'import json; from test_wave_expanding_leading import candle_fixture,STEP; from wave_analysis import analyze; print(json.dumps(analyze(candle_fixture(),STEP)))'],{cwd:__dirname,encoding:'utf8'}));
   const model=sample.patterns.find(p=>p.type==='leading_diagonal'&&p.evidence.diagonal_form==='expanding');assert(model);
   assert.equal(model.status,'structural_only');
   await page.evaluate(({sample,id})=>{window.__savedStep6=chartData.analysis['1'];chartData.analysis['1']=sample;charts[2].waveChoice=id;charts[2].waveRenderKey=null;charts[2].draw()},{sample,id:model.id});
   const box=page.locator('.wave-box').nth(2);await box.locator(':scope > details').evaluate(e=>e.open=true);
   const evidence=box.locator('.wave-evidence');
   assert.match(await evidence.innerText(),/расширяющийся вариант с пятью зигзагами/);
   assert.match(await evidence.innerText(),/начальное положение в родителе не подтверждено/);
   await evidence.locator('.wave-level-details summary').click();
   assert.match(await evidence.innerText(),/partial_leading_diagonal_measured_boundary/);
   await page.evaluate(()=>{chartData.analysis['1']=window.__savedStep6;delete window.__savedStep6;charts[2].waveChoice='auto';charts[2].waveRenderKey=null;charts[2].draw()});
  });
  await test('real leading 53535 shows selected scheme and unsettled source definition',async()=>{
   const samples=JSON.parse(execFileSync(process.env.PYTHON||'python',['-c',
    'import json; from test_wave_leading_53535 import candle_fixture,STEP; from wave_analysis import analyze; print(json.dumps([analyze(candle_fixture(expanding=e),STEP) for e in (False,True)]))'],{cwd:__dirname,encoding:'utf8'}));
   for(let i=0;i<samples.length;i++){
    const sample=samples[i],model=sample.patterns.find(p=>p.type==='leading_diagonal'&&p.evidence.diagonal_subdivision==='5-3-5-3-5');assert(model);
    assert.equal(model.status,'structural_only');assert.equal(model.evidence.elliott_fully_validated,false);
    await page.evaluate(({sample,id})=>{window.__saved53535=chartData.analysis['1'];chartData.analysis['1']=sample;charts[2].waveChoice=id;charts[2].waveRenderKey=null;charts[2].draw()},{sample,id:model.id});
    const box=page.locator('.wave-box').nth(2);await box.locator(':scope > details').evaluate(e=>e.open=true);
    const evidence=box.locator('.wave-evidence');
    assert.match(await evidence.innerText(),i?/расширяющийся вариант со схемой 5–3–5–3–5/:/сужающийся вариант со схемой 5–3–5–3–5/);
    assert.match(await evidence.innerText(),/строгое определение не установлено/);
    assert.match(await evidence.innerText(),/начальное положение в родителе не подтверждено/);
    await page.evaluate(()=>{chartData.analysis['1']=window.__saved53535;delete window.__saved53535;charts[2].waveChoice='auto';charts[2].waveRenderKey=null;charts[2].draw()});
   }
  });
  await test('model selection renders only its own levels and changes labels',async()=>{
   const labels=await page.evaluate(()=>{
    const c=charts[2],bars=c.data(),pts=[bars.at(-40),bars.at(-30),bars.at(-20),bars.at(-10)].map((b,i)=>({t:b.t,p:b.c,label:String(i)}));
    const mk=(id,type,status)=>({id,type,label:type,status,points:pts,direction:'up',confirmed_at:bars.at(-8).t+60000,degree:'swing:2',evidence:{},warnings:[],model_tree:{type,degree:'wing_4',status:'partial',legs:[{label:'C',direction:'up',status:'supported_partial',models:[{type:'impulse',degree:'wing_2',status:'unresolved',reason:'no_finer_pivot_scale',legs:[]}]}]}});
    chartData.analysis['1']={patterns:[mk('test-a','zigzag','structural_only'),mk('test-b','flat','invalidated')],levels:[{pattern_id:'test-a',price:bars.at(-10).c,kind:'projection',label:'LEVEL_A_ONLY'},{pattern_id:'test-b',price:bars.at(-10).c,kind:'projection',label:'LEVEL_B_ONLY'}],zones:[],analogs:[],summary:{as_of:bars.at(-1).t+60000,main_candidate_id:'test-a'}};
    window.__drawn=[];const context=c.canvas.getContext('2d'),old=context.fillText.bind(context);context.fillText=(...args)=>{window.__drawn.push(args[0]);return old(...args)};
    c.waveRenderKey=null;c.draw();return window.__drawn;
   });
   assert(labels.includes('LEVEL_A_ONLY'));assert(!labels.includes('LEVEL_B_ONLY'));
   await page.locator('.wave-box > details').nth(2).evaluate(e=>e.open=true);
   await page.evaluate(()=>window.__drawn=[]);
   await page.locator('.wave-choice').nth(2).selectOption('test-b');
   const next=await page.evaluate(()=>window.__drawn);
   assert(next.includes('LEVEL_B_ONLY'));assert(!next.includes('LEVEL_A_ONLY'));
   assert.match(await page.locator('.wave-title').nth(2).innerText(),/сценарий отменён/);
  });
  await test('nested model tree expands and keeps unresolved leaves explicit',async()=>{
   const evidence=page.locator('.wave-evidence').nth(2);
   assert.match(await evidence.innerText(),/Старший контекст не проверен/);
   await evidence.locator('details').first().locator('summary').first().click();
   assert.match(await evidence.innerText(),/нет меньшего масштаба/);
   // Count tree nodes only; independent zone/level panels are not tree nodes.
   assert.equal(await evidence.locator('details.wave-tree-node').count(),2);
   assert.match(await evidence.innerText(),/не полная проверка/);
  });
  await test('layer switches synchronize and persist browser preference',async()=>{
   await page.locator('.wave-box [data-layer="zones"]').nth(2).uncheck();
   assert.equal(await page.locator('.wave-box [data-layer="zones"]:checked').count(),0);
   assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('scanner-wave-view-v1')).zones),false);
  });
  await test('per-symbol timeframe plan persists and detects invalid zone',async()=>{
   const box=page.locator('.wave-box').nth(2);
   await box.locator('[data-plan="direction"]').selectOption('up');
   await box.locator('[data-plan="low"]').fill('200');await box.locator('[data-plan="low"]').dispatchEvent('change');
   await box.locator('[data-plan="high"]').fill('100');await box.locator('[data-plan="high"]').dispatchEvent('change');
   assert.match(await box.locator('.wave-plan-status').innerText(),/Проверьте границы/);
   const plan=await page.evaluate(()=>JSON.parse(localStorage.getItem('scanner-plan:BTCUSDT:1')));
   assert.equal(plan.direction,'up');assert.equal(plan.low,'200');
   await page.evaluate(()=>{chartBusy=false;selectSymbol('ETHUSDT')});
   await page.waitForFunction(()=>chartData?.symbol==='ETHUSDT');
   assert.equal(await box.locator('[data-plan="low"]').inputValue(),'');
   await page.evaluate(()=>selectSymbol('BTCUSDT'));
   await page.waitForFunction(()=>chartData?.symbol==='BTCUSDT');
   assert.equal(await box.locator('[data-plan="low"]').inputValue(),'200');
  });
  await test('archive explicitly suppresses current overlays and plan evaluation',async()=>{
   await page.evaluate(()=>{focusSignal=state.signals[0];charts.forEach(c=>c.draw())});
   for(const text of await page.locator('.wave-title').allTextContents())assert.match(text,/Архив/);
   assert.match(await page.locator('.wave-plan-status').nth(2).innerText(),/не оценивается/);
   await page.evaluate(()=>{focusSignal=null;charts.forEach(c=>c.draw())});
  });
  await test('all selectable intervals, narrow layout and no runtime errors',async()=>{
   for(const tf of ['30s','15s','120','7','1']){
    await page.locator('.chart-head select').nth(2).selectOption(tf);
    assert.equal(await page.evaluate(()=>charts[2].tf),tf);
   }
   await page.setViewportSize({width:390,height:900});await page.waitForTimeout(200);
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   assert.deepEqual(errors,[]);
  });
  const out=process.env.UI_TEST_OUTPUT||path.join(__dirname,'ui-test-results');fs.mkdirSync(out,{recursive:true});
  await page.setViewportSize({width:1440,height:1100});await page.screenshot({path:path.join(out,'wave-ui-wide.png'),fullPage:true});
  console.log(`\n${passed.length} wave browser checks passed.`);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
