'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const ctx=vm.createContext({esc,fmt:String,date:String});
vm.runInContext(fs.readFileSync(__dirname+'/wave-ui.js','utf8'),ctx);
const policy={model_family:'triangle',available_at:42,continuation_cancellation:{operator:'low < P0'}};
const m={lengths:[{wave:'A',value:30,formula:'abs(P1 - P0)',source_points:[{index:1,label:'A',p:130,t:40}]}],ratios:[{comparison:'B/A',value:.5,formula:'length(B) / length(A)'}]};
function conditions(p){ctx.p=p;return vm.runInContext('waveConditionsHtml(p)',ctx)}
let passed=0;
function test(name,fn){fn();passed++;console.log('PASS',name)}
test('old snapshot does not infer confirmation',()=>assert.match(conditions({}),/не сохранены.*автоматическое подтверждение не восстанавливается/));
test('policy distinguishes structure, stop and confirmation',()=>{
 const out=conditions({evidence:{condition_policy:policy}});
 for(const s of ['не равно подтверждению сделки','подтверждение не установлено','по наклонной не установлено','касание не отменяет','не торговый стоп','42 UTC','low &lt; P0'])assert(out.includes(s));
});
test('measurements formulas anchors ratios visible',()=>{
 const out=conditions({evidence:{condition_policy:policy,wave_measurements:m}});
 for(const s of ['A: 30','abs(P1 - P0)','P1 (A)','130','B/A: 0.5','допуск равенства не установлен'])assert(out.includes(s));
});
test('missing ratio does not format null as price',()=>{
 const mm={...m,ratios:[{comparison:'B/A',value:null,formula:'length(B) / length(A)'}]};
 assert.match(conditions({evidence:{condition_policy:policy,wave_measurements:mm}}),/B\/A: не определено/);
});
test('policy and measurement output escaped without mutations',()=>{
 const p={evidence:{condition_policy:{...policy,model_family:'<img>',continuation_cancellation:{operator:'<script>'}},wave_measurements:{...m,lengths:[{wave:'<svg>',value:1,formula:'<iframe>',source_points:[]}]}}};
 const before=JSON.stringify(p),out=conditions(p);
 for(const s of ['img','script','svg','iframe'])assert(out.includes('&lt;'+s+'&gt;'));
 assert.equal(JSON.stringify(p),before);
});
test('levels display provenance and availability without verifying old sources',()=>{
 ctx.p={id:'a'};ctx.ls=[{pattern_id:'a',price:100,basis_status:'engineering_policy',author_verified:false,available_at:42}];
 const out=vm.runInContext('waveLevelsHtml(p,ls)',ctx);
 assert.match(out,/инженерная политика/);assert.match(out,/автором по видео не проверено/);assert.match(out,/Доступно: 42 UTC/);
});
console.log(`${passed} P3 UI checks passed (offline).`);
