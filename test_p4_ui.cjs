'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const ctx=vm.createContext({esc,fmt:String,date:String});
vm.runInContext(fs.readFileSync(__dirname+'/wave-ui.js','utf8'),ctx);
const zone={type:'fvg',low:11,high:14,status:'filled',direction:'up',confirmed_at:42,filled_fraction:1,first_touch_at:null,first_reach_at:50,gap_through_at:50,filled_at:50,
 definition:{condition:'C.low > A.high',bounds_formula:'[A.high, C.low]',source_candles:[{label:'A',t:1,o:10,h:11,l:9,c:10}]},fill_policy:{formula:'reach formula'}};
function render(a){ctx.a=a;return vm.runInContext('waveZonesHtml(a)',ctx)}
let passed=0;
function test(name,fn){fn();passed++;console.log('PASS',name)}
test('missing analysis is explicit',()=>assert.match(render(),/ещё не получены/));
test('balance and liquidity cannot be inferred from prices',()=>{
 const out=render({zone_policy:{author_balance:{status:'unresolved'}},zones:[]});
 for(const s of ['формула не установлена','Средняя свеча может','не доказывает отсутствие сделок','скрытые стопы по OHLC не определяются','не пропуск данных'])assert(out.includes(s));
});
test('zone formula source and availability visible',()=>{
 const out=render({zones:[zone]});
 for(const s of ['C.low &gt; A.high','[A.high, C.low]','42 UTC','O 10 / H 11 / L 9 / C 10','reach formula'])assert(out.includes(s));
});
test('jump through is not labeled traded fill',()=>{
 const out=render({zones:[zone]});
 for(const s of ['дальняя граница достигнута / пройдена','Первое пересечение диапазона: не установлено','Перескок без пересечения: 50 UTC','не доля проторгованного объёма'])assert(out.includes(s));
});
test('old zones do not get invented definitions',()=>{
 const out=render({zones:[{type:'price_gap',low:1,high:2,status:'open'}]});
 assert.match(out,/политика зон не сохранена/);assert.match(out,/исходные свечи не сохранены/);
});
test('all dynamic strings escaped and data not mutated',()=>{
 const a={zones:[{...zone,type:'<img>',definition:{condition:'<script>',bounds_formula:'<svg>',source_candles:[{label:'<iframe>'}]} }]};
 const before=JSON.stringify(a),out=render(a);
 for(const s of ['img','script','svg','iframe'])assert(out.includes('&lt;'+s+'&gt;'));
 assert.equal(JSON.stringify(a),before);
});
test('sweep explains previously confirmed reference without liquidity claim',()=>{
 const out=render({patterns:[{type:'sweep',confirmed_at:50,evidence:{definition:{condition:'H > P and C < P',reference:{p:12,available_at:40},event_candle:{t:45,o:11,h:13,l:10,c:11}}}}]});
 for(const s of ['H &gt; P and C &lt; P','Экстремум известен 40 UTC','не факт сбора ликвидности'])assert(out.includes(s));
});
console.log(`${passed} P4 UI checks passed (offline).`);
