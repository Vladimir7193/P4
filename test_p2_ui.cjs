'use strict';
// Offline Chromium contract for P2 production API, ranking and context panels.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {execFileSync}=require('node:child_process');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 const page=await browser.newPage({viewport:{width:1440,height:1100}});
 const errors=[],passed=[];
 page.on('pageerror',e=>errors.push(String(e)));
 const test=async(name,fn)=>{await fn();passed.push(name);console.log('PASS',name)};
 try{
  await page.goto('http://127.0.0.1:8877');
  await page.waitForFunction(()=>chartData?.analysis&&charts.every(c=>c.visible?.length));
  await test('production API returns ranking, evolution and bounded higher context',async()=>{
   const rows=await page.evaluate(()=>chartData.analysis);
   assert.equal(Object.keys(rows).length,5);
   for(const row of Object.values(rows)){
    assert.equal(row.ranking.status_promotion,false);
    assert.equal(row.evolution.absence_is_not_cancellation,true);
    for(const p of row.patterns){assert.equal(p.higher_context.parent_proof,false);assert(p.higher_context.comparisons.length<=48)}
   }
  });
  // Hold the UI snapshot while driving controls, not the production server.
  await page.evaluate(()=>{window.__p2Saved=chartData;chartBusy=true});
  const sample=JSON.parse(execFileSync(process.env.PYTHON||'python',['-c',
   'import json; from test_wave_complex import candle_fixture,STEP; from wave_analysis import analyze; print(json.dumps(analyze(candle_fixture(False),STEP)))'],{cwd:__dirname,encoding:'utf8'}));
  const model=sample.patterns.find(p=>p.id===sample.summary.main_candidate_id);assert(model);
  await page.evaluate(({sample,id})=>{chartData.analysis['1']=sample;charts[2].waveChoice=id;charts[2].waveRenderKey=null;charts[2].draw()},{sample,id:model.id});
  const box=page.locator('.wave-box').nth(2);
  await box.locator(':scope > details').evaluate(e=>e.open=true);
  await test('selector uses the explainable production ranking',async()=>{
   const values=await box.locator('.wave-choice option').evaluateAll(os=>os.map(o=>o.value));
   assert.deepEqual(values.slice(1,1+sample.ranking.ordered_ids.length),sample.ranking.ordered_ids);
   await box.locator('.wave-choice').selectOption('auto');
   assert.equal(await page.evaluate(()=>waveSelected(charts[2],chartData.analysis['1']).id),sample.summary.main_candidate_id);
  });
  await test('rank, history limits and no-probability disclaimer are visible',async()=>{
   await box.locator('.wave-context > summary').click();
   const text=await box.locator('.wave-context').innerText();
   assert.match(text,/не вероятность успеха/);assert.match(text,/Статусы не повышаются/);
   assert.match(text,/60 публикациями/);assert.match(text,/не означает отмены/);assert.match(text,/не доказывают родителя/);
  });
  await test('context refreshes even when the lower timestamp and model are unchanged',async()=>{
   await page.evaluate(()=>{const row=chartData.analysis['1'],p=waveSelected(charts[2],row);p.higher_context={state:'conflict',reasons:['engineering_context_not_parent_validation'],comparisons:[{higher_timeframe:'7',higher_id:'p2-higher',published_at:row.summary.as_of,state:'conflict',reasons:['direction_differs_not_elliott_contradiction']}]};charts[2].draw()});
   await box.locator('.wave-context').evaluate(e=>e.open=true);
   assert.match(await box.locator('.wave-context').innerText(),/расхождение инженерных признаков/);
   await box.locator('.wave-context details').evaluate(e=>e.open=true);
   const text=await box.locator('.wave-context').innerText();
   assert.match(text,/p2-higher/);assert.match(text,/не нарушение правил Эллиотта/);
  });
  await test('real OHLC grammar fixtures publish and render new families',async()=>{
   const fixtures=JSON.parse(execFileSync(process.env.PYTHON||'python',['-c',
    'import json; from test_p2_grammar import candle_fixture,STEP; from wave_analysis import analyze; print(json.dumps({k:analyze(candle_fixture(k),STEP) for k in ("double_three","triple_three","barrier_triangle","expanding_triangle","expanding_ending","truncated_ending")}))'],{cwd:__dirname,encoding:'utf8',maxBuffer:16*1024*1024}));
   const expected={double_three:['double_three','Двойная тройка'],triple_three:['triple_three','Тройная тройка'],barrier_triangle:['barrier_triangle','Барьерный'],expanding_triangle:['expanding_triangle','Расширяющийся'],expanding_ending:['ending_diagonal','Конечная диагональ'],truncated_ending:['ending_diagonal','Конечная диагональ']};
   for(const [kind,row] of Object.entries(fixtures)){
    const [type,name]=expected[kind];
    const p=row.patterns.find(p=>p.type===type&&p.evidence.internal_models_supported);assert(p,kind);
    await page.evaluate(({row,id})=>{chartData.analysis['1']=row;charts[2].waveChoice=id;charts[2].waveRenderKey=null;charts[2].draw()},{row,id:p.id});
    assert((await box.locator('.wave-title').innerText()).includes(name));
    const tree=await box.locator('.wave-tree-node').first().locator('summary').first().innerText();
    if(kind==='expanding_ending')assert.match(tree,/спорная трактовка/);
    if(kind==='truncated_ending')assert.match(tree,/граница допустимого усечения/);
    assert.equal(p.evidence.elliott_fully_validated,false);
   }
  });
  await test('archived signal hides current context and model controls still cannot start a plan',async()=>{
   await page.evaluate(()=>{focusSignal={time:1};charts[2].waveRenderKey=null;charts[2].draw()});
   assert.match(await box.locator('.wave-evidence').innerText(),/не накладываются/);
   assert.equal(await box.locator('[data-plan-action="start"]').isDisabled(),true);
   await page.evaluate(()=>{focusSignal=null;charts[2].waveRenderKey=null;charts[2].draw()});
  });
  await test('mobile panel stays inside the viewport',async()=>{
   await page.setViewportSize({width:390,height:844});
   await box.locator('.wave-context').evaluate(e=>e.open=true);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),true);
  });
  const output=process.env.UI_TEST_OUTPUT;
  if(output){fs.mkdirSync(output,{recursive:true});await box.screenshot({path:path.join(output,'p2-context-mobile.png')});}
  await test('no browser errors',async()=>assert.deepEqual(errors,[]));
  if(output)fs.writeFileSync(path.join(output,'p2-results.json'),JSON.stringify({passed,errors},null,2));
  console.log(`${passed.length} P2 Chromium checks passed (offline).`);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
