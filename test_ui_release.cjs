/* Offline v1.2.2 diagnostics regression tests. node test_ui_release.cjs
 * No dependencies, browser, server, settings, private preset or network access.
 * Exercises the production functions with a minimal DOM; test_ui.cjs remains
 * the separate, full Playwright rendering/interaction regression suite.
 */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
new vm.Script(script); // Validate the entire production script, not only excerpts.
const elements = new Map();
function element(id) {
  if (!elements.has(id)) {
    const classes = new Set();
    elements.set(id, {
      textContent:'', innerHTML:'', className:'', disabled:false,
      classList:{add:k=>classes.add(k), remove:k=>classes.delete(k),
        contains:k=>classes.has(k), toggle(k, force) {
          const add = force === undefined ? !classes.has(k) : force;
          add ? classes.add(k) : classes.delete(k);return add;
        }}
    });
  }
  return elements.get(id);
}
let wallNow = 1800000000000;
class Clock extends Date { static now() { return wallNow; } }
const context = vm.createContext({document:{getElementById:element,querySelectorAll:()=>[]}, Date:Clock, console});
vm.runInContext(script.slice(script.indexOf("'use strict';"),script.indexOf('function toast(')),context);
const statusStart=script.indexOf('async function fetchStatus(');
vm.runInContext(script.slice(statusStart,script.indexOf('async function fetchCharts(',statusStart)),context);
vm.runInContext(`renderPairs=()=>{};function renderSignals(){};function fetchCharts(){};function selectSymbol(){};chartData={};`,context);
const run = s=>vm.runInContext(s,context);
const hidden = ()=>element('diagnosticsWarning').classList.contains('hidden');
let passed=0;
const test = async(name,fn)=>{await fn();passed++;console.log('PASS',name)};
function fresh(overrides={}) {
  const d = {reason_counts:{'Нет волн':25,'Прогрев 15с':10},blocked_now:{'Прогрев 15с':2},
    finalizer_heartbeat_ms:wallNow-1000,worker_heartbeat_ms:wallNow-2000,scan_queue:0,
    finalizer_ok:true,scan_worker_ok:true,runtime_errors:0,trades_late:3,process_resets:1,...overrides};
  context.payload={now:wallNow,diagnostics:d,clock_ok:true,streams:1,stream_total:1,scan_enabled:true,
    ready:1,last_scan:wallNow,boot:'test',signals:[],events:[],symbols:[{symbol:'BTCUSDT',reason:'Причина <без HTML>',last15:wallNow}]};
  run('state=payload;lastStatusAt=Date.now();offline=false;renderDiagnostics()');
}
(async()=>{
  await test('release title, labels, warmup and settings disclaimer',()=>{
    assert.match(html,/<title>[^<]*v1\.3\.1/);assert.match(html,/Проверок с момента запуска/);
    assert.match(html,/50 непрерывных закрытых свечей 15с — 12,5 минуты/);
    assert.match(html,/только отображение; вход — по regular/);
    const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
    assert.equal(ids.length,new Set(ids).size,'unique element IDs');
    for(const id of ['connection','reason','charts','hiddenDiv','settingsForm','pause','showDiv'])assert(ids.includes(id));
  });
  await test('healthy loops and distinct accumulated/current counters',()=>{
    fresh();assert(hidden());assert.match(element('diagnosticsSummary').textContent,/работают/);
    assert.match(element('reasonCounts').innerHTML,/>25</);assert.match(element('blockedNow').innerHTML,/>2</);
    assert.match(element('diagnosticsCounters').textContent,/Поздние сделки: 3/);
  });
  await test('finalizer threshold is strictly greater than ten seconds',()=>{
    fresh({finalizer_heartbeat_ms:wallNow-10000});assert(hidden());
    fresh({finalizer_heartbeat_ms:wallNow-10001});assert(!hidden());
    assert.match(element('diagnosticsWarning').textContent,/старше 10 с/);
    assert.equal(element('connection').className,'warn');
  });
  await test('worker heartbeat is checked only with pending queue',()=>{
    fresh({worker_heartbeat_ms:wallNow-999999});assert(hidden());
    fresh({scan_queue:1,worker_heartbeat_ms:wallNow-120000});assert(hidden());
    fresh({scan_queue:1,worker_heartbeat_ms:wallNow-120001});assert(!hidden());
    assert.match(element('diagnosticsWarning').textContent,/120 с/);
  });
  await test('stopped loops warn even when worker queue is empty',()=>{
    fresh({finalizer_ok:false,scan_worker_ok:false});assert(!hidden());
    assert.match(element('diagnosticsWarning').textContent,/финализатор 15с не работает/);
    assert.match(element('diagnosticsWarning').textContent,/воркер сканирования не работает/);
  });
  await test('missing heartbeat is not interpreted as healthy',()=>{
    fresh({finalizer_heartbeat_ms:null});assert(!hidden());
    fresh({scan_queue:1,worker_heartbeat_ms:null});assert(!hidden());
    fresh({worker_heartbeat_ms:null});assert(hidden());
    fresh({finalizer_ok:undefined});assert(!hidden());
  });
  await test('server time is used despite browser clock offset',()=>{
    fresh();run('state.now-=3600000;state.diagnostics.finalizer_heartbeat_ms-=3600000;state.diagnostics.worker_heartbeat_ms-=3600000;renderDiagnostics()');
    assert(hidden());
  });
  await test('heartbeat ages between status polls',()=>{
    fresh({finalizer_heartbeat_ms:wallNow-9500});assert(hidden());
    wallNow+=501;run('checkFreshness()');assert(!hidden());
  });
  await test('reason dictionaries and counters reject HTML injection',()=>{
    fresh({reason_counts:{'<img src=x onerror=alert(1)>':4},blocked_now:{'"<svg/onload=1>':2},runtime_errors:'<script>'});
    const output=element('reasonCounts').innerHTML+element('blockedNow').innerHTML;
    assert(!output.includes('<img'));assert(!output.includes('<svg'));assert.match(output,/&lt;img/);
    assert.match(element('diagnosticsCounters').textContent,/Ошибки выполнения: —/);
  });
  await test('empty dictionaries, zero counts and optional diagnostics are explicit',()=>{
    fresh({reason_counts:{},blocked_now:{},runtime_errors:0});
    assert.match(element('reasonCounts').innerHTML,/Проверок пока нет/);
    assert.match(element('blockedNow').innerHTML,/Нет текущих блокировок/);
    assert.match(element('diagnosticsCounters').textContent,/Ошибки выполнения: 0/);
    run('delete state.diagnostics;renderDiagnostics()');
    assert.match(element('diagnosticsHealth').textContent,/неизвестно/);
    assert.equal(element('reasonCounts').textContent,'Нет данных');
  });
  await test('fresh status renders diagnostics immediately and keeps exact symbol reason',async()=>{
    fresh({scan_worker_ok:false});run('api=async()=>payload');await run('fetchStatus()');
    assert(!hidden());assert.match(element('reason').textContent,/Причина <без HTML>/);
    assert.equal(element('pause').disabled,false);
    fresh();await run('fetchStatus()');assert(hidden());assert.equal(element('connection').className,'good');
  });
  await test('paused scanning still warns if background loops stop',async()=>{
    fresh({finalizer_ok:false});context.payload.scan_enabled=false;
    await run('fetchStatus()');assert(!hidden());assert.match(element('pause').textContent,/Возобновить/);
  });
  await test('lost service is not overwritten by cached diagnostic health',async()=>{
    fresh();run('api=async()=>{throw Error("offline")}');await run('fetchStatus()');
    assert.equal(element('connection').className,'bad');assert.equal(element('pause').disabled,true);
    assert.match(element('diagnosticsSummary').textContent,/устарели/);
    assert.match(element('diagnosticsWarning').textContent,/нет связи/);
  });
  console.log(`\n${passed} offline release UI checks passed (no network).`);
})().catch(error=>{console.error(error);process.exitCode=1});
