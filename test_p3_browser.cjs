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
  const row=JSON.parse(execFileSync(process.env.PYTHON||'python',['-c','import json; from test_p2_grammar import candle_fixture,STEP; from wave_analysis import analyze; print(json.dumps(analyze(candle_fixture("triple_three"),STEP)))'],{cwd:__dirname,encoding:'utf8',maxBuffer:16*1024*1024}));
  const p=row.patterns.find(p=>p.type==='triple_three');assert(p);
  await page.evaluate(({row,id})=>{chartData.analysis['1']=row;charts[2].waveChoice=id;charts[2].waveRenderKey=null;charts[2].draw()},{row,id:p.id});
  const box=page.locator('.wave-box').nth(2);
  await box.locator(':scope > details').evaluate(e=>e.open=true);
  await box.locator('.wave-conditions').evaluate(e=>e.open=true);
  await box.locator('.wave-level-details').evaluate(e=>e.open=true);
  await test('P3 production data exposes arithmetic comparisons and unknown confirmation',async()=>{
   const text=await box.locator('.wave-conditions').innerText();
   for(const s of ['combination','Y/W','Z/Y','abs(P1 - P0)','подтверждение не установлено','касание не отменяет'])assert(text.includes(s),s);
  });
  await test('P3 level provenance and publication time visible',async()=>{
   const text=await box.locator('.wave-level-details').innerText();
   for(const s of ['инженерная политика','измеренный ориентир','Доступно:','автором по видео не проверено'])assert(text.includes(s),s);
  });
  const output=process.env.UI_TEST_OUTPUT;
  if(output){fs.mkdirSync(output,{recursive:true});await box.screenshot({path:path.join(output,'p3-desktop.png')})}
  await test('P3 expanded conditions fit mobile viewport',async()=>{
   await page.setViewportSize({width:390,height:844});
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
   if(output)await box.screenshot({path:path.join(output,'p3-mobile.png')});
  });
  await test('P3 browser has no runtime errors',async()=>assert.deepEqual(errors,[]));
  console.log(`${passed} P3 Chromium checks passed (offline).`);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
