'use strict';
const {chromium}=require('playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 const page=await browser.newPage({viewport:{width:1440,height:1100}}),errors=[];
 let passed=0;
 page.on('pageerror',e=>errors.push(String(e)));
 const test=async(name,fn)=>{await fn();passed++;console.log('PASS',name)};
 try{
  await page.goto('http://127.0.0.1:8877');
  await page.waitForFunction(()=>chartData?.analysis&&charts.every(c=>c.visible?.length));
  await page.evaluate(()=>{chartBusy=true});
  const row=JSON.parse(execFileSync(process.env.PYTHON||'python',['-c','import json; from test_p4_zones import fvg_fixture; from engine import Candle; from wave_analysis import analyze; from test_wave_analysis import STEP; print(json.dumps(analyze(fvg_fixture()+[Candle(3*STEP,9,10,8,9)],STEP)))'],{cwd:__dirname,encoding:'utf8'}));
  await page.evaluate(row=>{chartData.analysis['1']=row;charts[2].waveChoice='auto';charts[2].waveRenderKey=null;charts[2].draw()},row);
  const box=page.locator('.wave-box').nth(2);
  await box.locator(':scope > details').evaluate(e=>e.open=true);
  const panel=box.locator('.wave-zone-evidence');
  await panel.evaluate(e=>e.open=true);
  await test('P4 zones remain available with no wave candidate',async()=>{
   assert.equal(row.patterns.length,0);
   const text=await panel.innerText();
   assert.match(text,/формула не установлена/);assert.match(text,/зоны баланса не строятся/);
   assert.match(text,/Средняя свеча может/);assert.match(text,/не доказывает отсутствие сделок/);
  });
  await panel.locator('details').first().evaluate(e=>e.open=true);
  await test('P4 source candles formula and jump-through visible',async()=>{
   const text=await panel.innerText();
   for(const s of ['C.low > A.high','[A.high, C.low]','O 10 / H 11 / L 9 / C 10','Первое пересечение диапазона: не установлено','Перескок без пересечения:','не доля проторгованного объёма'])assert(text.includes(s),s);
  });
  await test('P4 refresh notices changed zone at unchanged analysis time',async()=>{
   await page.evaluate(()=>{chartData.analysis['1'].zones[0].status='disconnected';charts[2].draw()});
   await panel.evaluate(e=>e.open=true);
   assert.match(await panel.innerText(),/наблюдение прервано разрывом истории/);
  });
  await test('P4 handles legacy zone snapshots without guessing sources',async()=>{
   await page.evaluate(()=>{const a=chartData.analysis['1'];delete a.zone_policy;delete a.zones[0].definition;charts[2].draw()});
   await panel.evaluate(e=>e.open=true);
   await panel.locator('details').first().evaluate(e=>e.open=true);
   const text=await panel.innerText();assert.match(text,/политика зон не сохранена/);assert.match(text,/исходные свечи не сохранены/);
  });
  await test('P4 hides current zones on archived signal',async()=>{
   await page.evaluate(()=>{focusSignal={time:1};charts[2].draw()});
   assert.equal(await box.locator('.wave-zone-evidence').count(),0);
   await page.evaluate(()=>{focusSignal=null;charts[2].draw()});
   await panel.evaluate(e=>e.open=true);
  });
  const output=process.env.UI_TEST_OUTPUT;
  // Screenshots show the current full metadata, not the legacy-snapshot test.
  await page.evaluate(row=>{chartData.analysis['1']=row;charts[2].draw()},row);
  await panel.evaluate(e=>e.open=true);
  await panel.locator('details').first().evaluate(e=>e.open=true);
  if(output){fs.mkdirSync(output,{recursive:true});await box.screenshot({path:path.join(output,'p4-desktop.png')})}
  await test('P4 mobile panel fits viewport',async()=>{
   await page.setViewportSize({width:390,height:844});
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
   if(output)await box.screenshot({path:path.join(output,'p4-mobile.png')});
  });
  await test('P4 has no browser runtime errors',async()=>assert.deepEqual(errors,[]));
  console.log(`${passed} P4 Chromium checks passed (offline).`);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
