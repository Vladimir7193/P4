'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const ctx=vm.createContext({esc,fmt:x=>String(x),date:x=>String(x)});
vm.runInContext(fs.readFileSync(path.join(__dirname,'wave-ui.js'),'utf8'),ctx);
function render(p,ls){ctx.p=p;ctx.ls=ls;return vm.runInContext('waveLevelsHtml(p,ls)',ctx)}
const p={id:'a',degree:'wing_4'};
const level={pattern_id:'a',price:145,label:'5 = 1',kind:'equality',degree:'wing_4',role:'reference',formula:'P4 + (P1 - P0)',basis:'wave_length_equality_reference',source_points:[{index:4,label:'4',t:42,p:125}]};
let passed=0;
function test(name,fn){fn();passed++;console.log('PASS',name)}
test('own model only, no nonfinite price',()=>{
 const out=render(p,[level,{...level,pattern_id:'b',label:'OTHER'},{...level,price:NaN,label:'BAD'}]);
 assert.match(out,/5 = 1/);assert(!out.includes('OTHER'));assert(!out.includes('BAD'));
});
test('formula, sources and degree visible',()=>{
 const out=render(p,[level]);for(const s of ['P4 + (P1 - P0)','P4 (4)','125','wing_4','42 UTC','wave_length_equality_reference'])assert(out.includes(s));
});
test('role and research limitations explicit',()=>{
 const out=render(p,[level]);assert.match(out,/ориентир/);assert.match(out,/не доказанная степень/);assert.match(out,/ещё до публикации/);assert.match(out,/не правила автора/);
 assert.match(render(p,[{...level,role:'continuation_invalidation'}]),/не торговый стоп/);
});
test('old snapshot missing metadata remains readable',()=>{
 const out=render(p,[{pattern_id:'a',price:120,kind:'projection'}]);
 assert.match(out,/формула не сохранена/);assert.match(out,/роль не сохранена/);assert.match(out,/происхождение не сохранено/);
});
test('empty and omitted level sets are explicit',()=>{assert.match(render(p,[]),/нет/);assert.match(render(p,undefined),/нет/)});
test('all level strings escaped',()=>{
 const out=render(p,[{...level,label:'<img>',formula:'<script>',basis:'<iframe>',degree:'<svg>',role:'<input>',source_points:[{index:'<x>',label:'<b>',t:42,p:1}]}]);
 for(const s of ['img','script','iframe','svg','input','x','b'])assert(out.includes('&lt;'+s+'&gt;'));
 assert(!/<(?:img|script|iframe|svg|input|x|b)>/.test(out.replaceAll('<b>','')));
});
test('rendering does not mutate model or levels',()=>{
 const ls=[level],before=JSON.stringify([p,ls]);render(p,ls);assert.equal(JSON.stringify([p,ls]),before);
});
console.log(`${passed} level UI checks passed (offline).`);
