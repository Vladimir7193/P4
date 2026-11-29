'use strict';
// Production renderer, offline: no server, network, secrets or browser needed.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const ctx=vm.createContext({esc});
vm.runInContext(fs.readFileSync(path.join(__dirname,'wave-ui.js'),'utf8'),ctx);
const render=tree=>{ctx.tree=tree;return vm.runInContext('waveTreeHtml(tree)',ctx)};
let passed=0;
function test(name,fn){fn();passed++;console.log('PASS',name)}
test('old snapshots have an explicit fallback',()=>assert.match(render(null),/отсутствует/));
const tree={type:'zigzag',degree:'wing_4',status:'partial',legs:[{label:'A',direction:'up',status:'supported_partial',models:[{type:'impulse',degree:'wing_2',status:'unresolved',reason:'no_finer_pivot_scale',legs:[]}]}]};
test('nested models and partial status are visible',()=>{
 const out=render(tree);assert.match(out,/Зигзаг ABC/);assert.match(out,/Импульс/);assert.match(out,/wing_2/);assert.match(out,/не полная проверка/);assert.match(out,/нет меньшего масштаба/);
});
test('higher context and research limitations are visible',()=>{
 const out=render(tree);assert.match(out,/Старший контекст не проверен/);assert.match(out,/не исключает другую разметку/);
});
test('all dynamic labels are escaped',()=>{
 const out=render({type:'<img src=x>',degree:'<svg>',status:'<script>',reason:'<iframe>',legs:[{label:'<b>',status:'<input>'}]});
 for(const tag of ['img','svg','script','iframe','input'])assert(!out.includes('<'+tag+'>'));
 assert.match(out,/&lt;b&gt;/);
 assert(!out.includes('<img'));assert.match(out,/&lt;img/);assert.match(out,/&lt;input/);
});
test('renderer does not mutate the snapshot',()=>{const before=JSON.stringify(tree);render(tree);assert.equal(JSON.stringify(tree),before)});
test('unsupported is not presented as a globally invalid wave',()=>{
 const out=render({type:'impulse',status:'not_supported',reason:'no_supported_sampled_model'});
 assert.match(out,/проверяемом наборе моделей/);assert.match(out,/данные повороты/);
});
test('rendering limit is explicit',()=>{
 const large={type:'impulse',status:'partial',legs:[{models:Array(140).fill({type:'zigzag',status:'unresolved'})}]};
 assert.match(render(large),/Показ дерева ограничен/);
});
test('double and triple zigzags have distinct user-facing names',()=>{
 assert.match(render({type:'double_zigzag',status:'partial'}),/Двойной зигзаг W–X–Y/);
 assert.match(render({type:'triple_zigzag',status:'partial'}),/Тройной зигзаг W–X–Y–X–Z/);
});
test('insufficient resolution is explicitly unresolved',()=>{
 const out=render({type:'zigzag',status:'unresolved',reason:'insufficient_internal_resolution'});
 assert.match(out,/не проверено/);assert.match(out,/масштаб не разрешает внутреннюю структуру/);
});
test('ending diagonal distinguishes supported local position from unknown root',()=>{
 const root=render({type:'ending_diagonal',status:'partial',parent_context:{position_supported:false}});
 assert.match(root,/Конечная диагональ/);assert.match(root,/положение в родителе не подтверждено/);
 const child=render({type:'ending_diagonal',status:'partial',parent_context:{position_supported:true}});
 assert.match(child,/положение в непосредственном родителе поддержано/);
 assert.match(child,/старший контекст не доказан/);
});
test('leading diagonal distinguishes local initial position from unknown root',()=>{
 const root=render({type:'leading_diagonal',status:'partial',parent_context:{position_supported:false}});
 assert.match(root,/Начальная диагональ/);assert.match(root,/начальное положение в родителе не подтверждено/);
 assert.match(root,/форма не сохранена в снимке с пятью зигзагами/);
 assert.match(root,/ограниченное подмножество/);
 const child=render({type:'leading_diagonal',status:'partial',parent_context:{position_supported:true}});
 assert.match(child,/начальное положение в непосредственном родителе поддержано/);
 assert.match(child,/старший контекст не доказан/);
});
test('expanding leading 33333 is named without claiming full validation',()=>{
 const out=render({type:'leading_diagonal',status:'partial',diagonal_form:'expanding',diagonal_subdivision:'3-3-3-3-3'});
 assert.match(out,/расширяющийся вариант с пятью зигзагами/);
 assert.match(out,/3–3–3–3–3/);assert.match(out,/начальное положение в родителе не подтверждено/);
 assert(!out.includes('варианты не проверяются'));
});
test('53535 shows the source caveat for either outline',()=>{
 for(const form of ['contracting','expanding']){
  const out=render({type:'leading_diagonal',status:'partial',diagonal_form:form,diagonal_subdivision:'5-3-5-3-5'});
  assert.match(out,/со схемой 5–3–5–3–5/);
  assert.match(out,/альтернативная трактовка источника, строгое определение не установлено/);
  assert(!out.includes('с пятью зигзагами'));
 }
});
test('untrusted form text cannot become markup',()=>{
 const out=render({type:'leading_diagonal',status:'partial',diagonal_form:'<img src=x>',diagonal_subdivision:'<script>'});
 assert(!out.includes('<img'));assert(!out.includes('<script>'));
});
console.log(`${passed} wave-tree UI checks passed (offline).`);
