/* Optional development test: npm install --no-save playwright
 * npx playwright install chromium
 * Start python test_ui_server.py in a second terminal, then node test_ui.cjs.
 * Uses ONLY the offline fixture at 127.0.0.1:8877, never the live scanner.
 */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

(async () => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  const page = await browser.newPage({viewport: {width: 1440, height: 1050}});
  const errors = [], passed = [];
  page.on('pageerror', err => errors.push(String(err)));
  const test = async (name, fn) => { await fn(); passed.push(name); console.log('PASS', name); };
  const output = process.env.UI_TEST_OUTPUT || path.join(__dirname, 'ui-test-results');
  fs.mkdirSync(output, {recursive: true});
  try {
    await page.goto('http://127.0.0.1:8877');
    assert.match(await page.locator('body').innerText(), /ОФЛАЙН-ТЕСТ ИНТЕРФЕЙСА/);
    await page.waitForFunction(() => chartData && charts.every(c => c.visible?.length > 0));
    await test('four charts have data, dimensions and rendered candles', async () => {
      const result = await page.evaluate(() => charts.map(c => ({
        tf:c.tf, bars:c.visible.length, width:c.canvas.width, height:c.canvas.height,
        colors:new Set(c.canvas.getContext('2d').getImageData(0,0,c.canvas.width,c.canvas.height).data).size
      })));
      assert.equal(result.length, 4);
      result.forEach(c => {assert(c.bars > 10); assert(c.width > 200); assert(c.height > 200); assert(c.colors > 20);});
      await page.screenshot({path:path.join(output,'desktop.png'), fullPage:true});
    });
    await test('video and entry layouts switch all intervals', async () => {
      await page.locator('#videoLayout').click();
      assert.deepEqual(await page.evaluate(() => charts.map(c => c.tf)), ['120','30s','1','7']);
      await page.locator('#entryLayout').click();
      assert.deepEqual(await page.evaluate(() => charts.map(c => c.tf)), ['120','7','1','15s']);
    });
    await test('drag right reveals older bars and double-click resets', async () => {
      const canvas = page.locator('canvas').nth(3), box = await canvas.boundingBox();
      await page.mouse.move(box.x+120,box.y+100);
      await page.mouse.down(); await page.mouse.move(box.x+200,box.y+100,{steps:5}); await page.mouse.up();
      assert((await page.evaluate(() => charts[3].offset)) > 0);
      await canvas.dblclick();
      assert.equal(await page.evaluate(() => charts[3].offset),0);
    });
    await test('settings save is reflected without a page reload', async () => {
      await page.locator('#settings').click();
      await page.locator('#rule_cci_period').fill('21');
      await page.locator('#settingsForm button[type=submit]').click();
      await page.waitForFunction(() => document.getElementById('saveStatus').textContent.includes('Сохранено'));
      assert.equal(await page.evaluate(async () => (await api('/api/settings')).rules.cci_period),21);
      await page.locator('[data-close=settingsDialog]').click();
    });
    await test('pause and resume change the actual local configuration', async () => {
      await page.locator('#pause').click();
      await page.waitForFunction(() => state.scan_enabled === false);
      await page.locator('#pause').click();
      await page.waitForFunction(() => state.scan_enabled === true);
    });
    await test('yatrader settings persist with explicit mode and source', async () => {
      await page.locator('#settings').click();
      await page.locator('#divMode').selectOption('oscillator_pivots');
      await page.locator('#cciSource').selectOption('ohlc4');
      await page.locator('#rule_div_left').fill('4');
      await page.locator('#hiddenDiv').check();
      await page.locator('#settingsForm button[type=submit]').click();
      await page.waitForFunction(async () => (await api('/api/settings')).rules.div_left === 4);
      await page.locator('[data-close=settingsDialog]').click();
      await page.locator('#settings').click();
      assert.equal(await page.locator('#divMode').inputValue(),'oscillator_pivots');
      assert.equal(await page.locator('#cciSource').inputValue(),'ohlc4');
      assert(await page.locator('#hiddenDiv').isChecked());
      await page.locator('[data-close=settingsDialog]').click();
    });
    await test('independent divergence overlay and confirmation tooltip render without a setup', async () => {
      await page.evaluate(() => {
        const data=chartData.series['7'], a=data.at(-20), b=data.at(-10);
        chartData.setup=null;
        chartData.divergences7=[{a:{t:a.t,p:a.l},b:{t:b.t,p:b.l},cci_a:-150,cci_b:-100,
          direction:'long',type:'regular',confirmed_at:b.t+6*420000}];
        charts[1].draw();
      });
      const withOverlay=await page.evaluate(() => charts[1].canvas.toDataURL());
      await page.locator('#showDiv').uncheck();
      const noOverlay=await page.evaluate(() => charts[1].canvas.toDataURL());
      assert.notEqual(withOverlay,noOverlay);
      await page.locator('#showDiv').check();
      const message=await page.evaluate(() => {
        sharedTime=chartData.divergences7[0].b.t;charts[1].draw();return charts[1].tip.textContent;
      });
      assert.match(message,/подтверждён/);assert.match(message,/не вход/);
      await page.evaluate(() => {sharedTime=null;charts.forEach(c=>c.draw())});
      await page.screenshot({path:path.join(output,'divergence.png'),fullPage:true});
    });
    await test('invalid yatrader range leaves saved settings unchanged', async () => {
      await page.locator('#settings').click();
      await page.locator('#rule_div_range_min').fill('61');
      await page.locator('#rule_div_range_max').fill('60');
      await page.locator('#settingsForm button[type=submit]').click();
      await page.waitForFunction(() => document.getElementById('saveStatus').textContent.length>0);
      assert.equal(await page.evaluate(async () => (await api('/api/settings')).rules.div_range_min),5);
      await page.locator('[data-close=settingsDialog]').click();
    });
    await test('help contains the source and formalization warning', async () => {
      await page.locator('#help').click();
      assert.match(await page.locator('#helpDialog').innerText(),/CCI/);
      assert(await page.locator('#helpDialog a[href*="DnVzKVdBuY0"]').count() > 0);
      await page.locator('[data-close=helpDialog]').click();
    });
    await test('archive outside top-100 stays selected with an honest warning', async () => {
      await page.evaluate(async () => {
        selectSymbol('DELISTEDUSDT', {...state.signals[0], symbol:'DELISTEDUSDT'});
        await fetchStatus();
      });
      assert.match(await page.locator('#symbolTitle').innerText(), /DELISTEDUSDT/);
      assert.match(await page.locator('#reason').innerText(), /вне топ-100/);
      assert(await page.locator('#signalDetail').isVisible());
      await page.evaluate(() => selectSymbol('BTCUSDT'));
      await page.waitForFunction(() => chartData?.symbol === 'BTCUSDT');
    });
    await test('rapid symbol changes never apply another symbol response', async () => {
      await page.route('**/api/charts?symbol=ETHUSDT', async route => {
        await new Promise(resolve => setTimeout(resolve, 400));
        await route.continue();
      });
      await page.evaluate(() => selectSymbol('ETHUSDT'));
      await page.evaluate(() => selectSymbol('BTCUSDT'));
      await page.waitForFunction(() => !chartBusy && chartData?.symbol === 'BTCUSDT');
      assert.equal(await page.evaluate(() => symbol), 'BTCUSDT');
      await page.unroute('**/api/charts?symbol=ETHUSDT');
    });
    await test('connection loss disables controls and removes ready indication', async () => {
      await page.route('**/api/status', route => route.abort());
      await page.evaluate(() => fetchStatus());
      assert(await page.locator('#pause').isDisabled());
      assert.match(await page.locator('#connection').innerText(), /недоступен/);
      assert.equal(await page.locator('#reason').evaluate(el=>el.classList.contains('ready')), false);
      await page.unroute('**/api/status');
      await page.evaluate(() => fetchStatus());
      assert.equal(await page.locator('#pause').isDisabled(), false);
    });
    await test('stale status and chart responses are visibly marked', async () => {
      await page.evaluate(() => {lastStatusAt=Date.now()-16000;checkFreshness()});
      assert.match(await page.locator('#connection').innerText(), /недоступен/);
      await page.evaluate(async () => {while(statusBusy)await new Promise(resolve=>setTimeout(resolve,10));await fetchStatus();lastChartAt=Date.now()-21000;checkFreshness()});
      assert.match(await page.locator('.chart-head .role').first().innerText(), /НЕ ОБНОВЛЁН/);
      await page.evaluate(() => fetchCharts());
    });
    await test('narrow layout keeps four canvases and has no horizontal overflow', async () => {
      await page.setViewportSize({width:390,height:844});
      await page.evaluate(() => charts.forEach(c=>c.draw()));
      assert.equal(await page.locator('canvas').count(),4);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.screenshot({path:path.join(output,'mobile.png'),fullPage:true});
    });
    await test('hung requests stop after 25 seconds with an explicit uncertainty warning', async () => {
      await page.route('**/api/hang', () => {});
      const message = await page.evaluate(() => api('/api/hang', {}).catch(e=>e.message));
      assert.match(message, /25 секунд/);
      assert.match(message, /мог сохраниться/);
      await page.unroute('**/api/hang');
    });
    assert.deepEqual(errors, [], 'browser runtime errors');
    fs.writeFileSync(path.join(output,'results.json'),JSON.stringify({ok:true,passed,errors,fixture:'synthetic, no external requests'},null,2));
    console.log(`\n${passed.length} browser checks passed. Output: ${output}`);
  } catch (error) {
    await page.screenshot({path:path.join(output,'failure.png'),fullPage:true}).catch(()=>{});
    fs.writeFileSync(path.join(output,'results.json'),JSON.stringify({ok:false,passed,errors,failure:String(error)},null,2));
    throw error;
  } finally { await browser.close(); }
})().catch(err => {console.error(err); process.exitCode=1;});
