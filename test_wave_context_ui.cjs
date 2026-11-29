'use strict';
// Production context renderer: offline, escaped, backwards-compatible.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const ctx=vm.createContext({esc,labels:{'7':'7м'},date:t=>String(t)});
vm.runInContext(fs.readFileSync(path.join(__dirname,'wave-ui.js'),'utf8'),ctx);
const render=(p,a={})=>{ctx.p=p;ctx.a=a;return vm.runInContext('waveContextHtml(p,a)',ctx)};
const model={id:'a',context_policy:{lifecycle:'active',rank:1,rank_basis:{internal_support:true,candidate_status:false,anchor_count:6},alternative_ids:['b']},higher_context:{state:'conflict',reasons:['engineering_context_not_parent_validation'],comparisons:[{higher_timeframe:'7',higher_id:'h',published_at:90,state:'conflict',reasons:['direction_differs_not_elliott_contradiction']}]}};
let passed=0;
function test(name,fn){fn();passed++;console.log('PASS',name)}
test('old snapshots explicitly lack context',()=>assert.match(render({}),/не сохранены/));
test('rank is display preference not chance',()=>{const s=render(model,{ranking:{ordered_ids:['a','b']}});assert.match(s,/1 \/ 2/);assert.match(s,/не вероятность/);assert.match(s,/Статусы не повышаются/);assert.match(s,/ID/)});
test('higher disagreement is not Elliott invalidation',()=>{const s=render(model);assert.match(s,/расхождение/);assert.match(s,/не нарушение правил Эллиотта/);assert.match(s,/не отменяет модель/);assert.match(s,/не доказывают родителя/)});
test('time and degree limitations are visible',()=>{const s=render(model);assert.match(s,/wing × интервал/);assert.match(s,/60 публикациями/);assert.match(s,/500 свечей/);assert.match(s,/не означает отмены/);assert.match(s,/моменту младшего снимка/)});
test('evolution does not cancel the prior publication',()=>{const s=render(model,{evolution:{links:[{from:'a',to:'b',at:50}],events:[{id:'a',kind:'gap',at:70}]}});assert.match(s,/не отмена старого/);assert.match(s,/разрыв истории/)});
test('render does not mutate inputs',()=>{const s=JSON.stringify(model);render(model);assert.equal(JSON.stringify(model),s)});
test('all dynamic context fields are escaped',()=>{const p=JSON.parse(JSON.stringify(model));p.context_policy.lifecycle='<img src=x>';p.context_policy.alternative_ids=['<script>'];p.higher_context.comparisons[0].higher_id='<svg>';p.higher_context.reasons=['<iframe>'];const s=render(p);for(const x of ['img','script','svg','iframe']){assert(!s.includes('<'+x));assert(s.includes('&lt;'+x))}});
test('new grammar families have Russian names',()=>{const s=vm.runInContext("['double_three','triple_three','barrier_triangle','expanding_triangle'].map(k=>waveNames[k]).join('|')",ctx);assert.match(s,/Двойная тройка/);assert.match(s,/Тройная тройка/);assert.match(s,/Барьерный/);assert.match(s,/Расширяющийся/)});
test('ending caveats and boundary are rendered',()=>{ctx.tree={type:'ending_diagonal',status:'partial',diagonal_form:'expanding',diagonal_boundary:{truncated_fifth:true,endpoint_vs_line13:'short_of'}};const s=vm.runInContext('waveTreeHtml(tree)',ctx);assert.match(s,/спорная трактовка/);assert.match(s,/граница допустимого усечения/);assert.match(s,/не достигает линии/);assert.match(s,/не подтверждение разворота/)});
test('triangle parent remains unproven at root',()=>{ctx.tree={type:'barrier_triangle',status:'partial'};assert.match(vm.runInContext('waveTreeHtml(tree)',ctx),/положение в непосредственном родителе не подтверждено/)});
console.log(`${passed} wave-context UI checks passed (offline).`);
