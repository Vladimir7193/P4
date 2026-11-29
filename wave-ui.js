'use strict';
// Separate research overlay. Never participates in entry/Telegram rules.
const waveNames={impulse:'Импульс 1–2–3–4–5',zigzag:'Зигзаг ABC',double_zigzag:'Двойной зигзаг W–X–Y',triple_zigzag:'Тройной зигзаг W–X–Y–X–Z',flat:'Плоскость ABC',expanded_flat:'Расширенная плоскость',running_flat:'Бегущая плоскость',triangle:'Треугольник ABCDE',diagonal:'Возможная диагональ',wedge:'Клин · геометрия',flag:'Флаг · геометрия',sweep:'Прокол и возврат',liquidity_sweep:'Прокол и возврат'};
waveNames.ending_diagonal='Конечная диагональ · частичная проверка';
waveNames.leading_diagonal='Начальная диагональ · частичная проверка';
Object.assign(waveNames,{double_three:'Двойная тройка W–X–Y',triple_three:'Тройная тройка W–X–Y–X–Z',barrier_triangle:'Барьерный треугольник ABCDE',expanding_triangle:'Расширяющийся треугольник ABCDE'});
const waveStatuses={candidate:'кандидат',structural_only:'структура · есть непроверенные части',invalidated:'сценарий отменён',disconnected:'история прервана',observed:'ценовой признак'};
function waveLoad(key,fallback){try{return JSON.parse(localStorage.getItem(key))??fallback}catch{return fallback}}
function waveSave(key,value){try{localStorage.setItem(key,JSON.stringify(value))}catch{}}
const waveView=Object.assign({waves:true,levels:true,zones:true,subwaves:false,sweeps:true},waveLoad('scanner-wave-view-v1',{}));
function waveCreate(chart){
 const box=document.createElement('div');box.className='wave-box';
 box.innerHTML=`<div class="wave-switches">${Object.entries({waves:'Волны',levels:'Уровни',zones:'Гэпы / FVG',subwaves:'Субволны',sweeps:'Проколы'}).map(([k,v])=>`<label><input type="checkbox" data-layer="${k}" ${waveView[k]?'checked':''}>${v}</label>`).join('')}</div><details><summary class="wave-title">Аналитика · ожидание данных</summary><div class="wave-content"><select class="wave-choice" aria-label="Волновой сценарий"></select><div class="wave-evidence"></div><div class="wave-plan"><b>Мой план · наблюдение, не сигнал</b><select data-plan="direction" aria-label="Направление плана"><option value="">Без плана</option><option value="up">Рост</option><option value="down">Снижение</option></select><label>Зона от <input data-plan="low" type="number" step="any"></label><label>до <input data-plan="high" type="number" step="any"></label><label>Отмена · касание <input data-plan="cancel" type="number" step="any"></label><label>Подтверждение закрытием <input data-plan="confirm" type="number" step="any"></label><label>Срок, часов <input data-plan="hours" type="number" min="0.01" max="8760" step="any" value="24"></label><div class="wave-plan-status"></div><button type="button" data-plan-action="start">Начать новый план</button><button type="button" data-plan-action="stop">Остановить план</button><button type="button" data-plan-action="export">Скачать журнал JSON</button><div class="wave-plan-journal"></div><div class="fine wave-plan-notice">Поля — черновик. Запуск фиксирует условия и выбранную модель. Только полные свечи, начавшиеся после запуска; касание отменяет план. Наблюдение — в этом браузере при открытом сканере, только для выбранной пары. После перерыва проверяется доступная история (до 500 свечей); пропуски отмечаются, а не считаются безопасными. Не использовать несколько вкладок для одного плана.</div></div><div class="wave-analogs"></div><div class="fine">Разметка — гипотеза, не торговый сигнал. Счёт пивотов не доказывает внутреннюю структуру Эллиотта. Корреляция не равна вероятности.</div></div></details>`;
 chart.el.append(box);chart.waveBox=box;chart.waveChoice='auto';
 box.querySelector('.wave-choice').onchange=e=>{chart.waveChoice=e.target.value;chart.waveRenderKey=null;chart.draw()};
 box.querySelectorAll('[data-layer]').forEach(input=>input.onchange=()=>{waveView[input.dataset.layer]=input.checked;waveSave('scanner-wave-view-v1',waveView);charts.forEach(c=>{c.waveBox.querySelectorAll('[data-layer]').forEach(i=>i.checked=!!waveView[i.dataset.layer]);c.draw()})});
 box.querySelectorAll('[data-plan]').forEach(input=>input.onchange=()=>{const plan={};box.querySelectorAll('[data-plan]').forEach(i=>plan[i.dataset.plan]=i.value);waveSave('scanner-plan:'+symbol+':'+chart.tf,plan);wavePlanStatus(chart)});
 box.querySelector('[data-plan-action="start"]').onclick=()=>waveStartPlan(chart);
 box.querySelector('[data-plan-action="stop"]').onclick=()=>{try{if(focusSignal)return;const p=waveLoad(waveTrackKey(chart.tf),null);if(p)waveStore(waveTrackKey(chart.tf),PlanTracker.stop(p,waveNow()));wavePlanStatus(chart)}catch(e){toast(e.message)}};
 box.querySelector('[data-plan-action="export"]').onclick=()=>waveExportPlan(chart);
}
function waveSelected(chart,analysis){const ps=analysis?.patterns||[];return ps.find(p=>p.id===chart.waveChoice)||ps.find(p=>p.id===analysis?.summary?.main_candidate_id)||null}
function waveTreeHtml(tree){
 if(!tree)return '<p>Дерево внутренних моделей отсутствует в этом снимке.</p>';
 const names={partial:'частичная проверка',supported_partial:'внутренняя модель найдена · не полная проверка',not_supported:'нет поддержки в проверяемом наборе моделей',unresolved:'не проверено'};
 const reasons={no_finer_pivot_scale:'нет меньшего масштаба',exact_endpoints_unavailable:'не подтверждены точные границы',insufficient_internal_resolution:'масштаб не разрешает внутреннюю структуру',tree_node_budget:'достигнут предел дерева',geometry_only_model_not_implemented:'геометрия; внутренняя модель пока не реализована',diagonal_internals_not_implemented:'возможная диагональ пока не проверяется',no_supported_sampled_model:'данные повороты не образуют допустимую модель поддерживаемого типа',descendant_not_supported:'не поддерживается одна из вложенных частей',constituent_detail_unresolved:'недостаточно детализации компонентов',constituent_model_missing:'нет поддерживаемой внутренней модели компонента',constituent_assignment_budget:'достигнут предел сочетаний компонентов',whole_constituent_constraint:'целый набор компонентов не входит в поддерживаемую грамматику',triangle_position_not_allowed:'положение треугольника не входит в поддерживаемую грамматику',ending_position_not_allowed:'не конечное положение диагонали',leading_position_not_allowed:'не начальное положение диагонали',ending_outline_not_supported:'контур конечной диагонали не поддержан',leading_outline_not_supported:'контур начальной диагонали не поддержан'};
 const status=x=>esc(names[x.status]||x.status||'не проверено')+(x.reason?' · '+esc(reasons[x.reason]||x.reason):'');
 const budget={left:128};
 function render(node){
  if(--budget.left<0)return '<p>Показ дерева ограничен.</p>';
  const position=node.type==='ending_diagonal'?'конечное':node.type==='leading_diagonal'?'начальное':null;
  const forms={contracting:'сужающийся вариант',expanding:'расширяющийся вариант'};
  const subdivision=node.diagonal_subdivision||'3-3-3-3-3';
  const scheme=subdivision==='5-3-5-3-5'?'со схемой 5–3–5–3–5 (импульс / зигзаг / импульс / зигзаг / импульс); альтернативная трактовка источника, строгое определение не установлено':'с пятью зигзагами (3–3–3–3–3)';
  const boundary=node.diagonal_boundary;
  const boundaryNames={beyond:'за линией 1–3',touch:'на линии 1–3',short_of:'не достигает линии 1–3'};
  const context=(position?(node.parent_context?.position_supported?` · ${position} положение в непосредственном родителе поддержано; старший контекст не доказан`:` · ${position} положение в родителе не подтверждено`):'')+(node.type==='leading_diagonal'?` · ${forms[node.diagonal_form]||'форма не сохранена в снимке'} ${scheme}; ограниченное подмножество`:'')+(node.type==='ending_diagonal'?` · ${forms[node.diagonal_form]||'форма не сохранена в снимке'} с пятью зигзагами; ограниченное подмножество${node.diagonal_form==='expanding'?' · спорная трактовка расширяющейся ending':''}${boundary?.truncated_fifth?' · усечённая пятая; граница допустимого усечения источником не установлена':''}${boundary?' · P5 '+(boundaryNames[boundary.endpoint_vs_line13]||'не сопоставлена с линией 1–3')+'; измерение, не подтверждение разворота':''}`:'')+(['triangle','barrier_triangle','expanding_triangle'].includes(node.type)?` · положение в непосредственном родителе ${node.parent_context?.position_supported?'поддержано':'не подтверждено'}; ограничение сложных частей — консервативное подмножество`:'')+(node.constituent_assignment?.selected_types?' · целый набор: '+node.constituent_assignment.selected_types.map(x=>waveNames[x]||x).join(' / '):'');
  return `<details class="wave-tree-node"><summary>${esc(waveNames[node.type]||node.type)} · ${esc(node.degree||'')} · ${status(node)}${esc(context)}</summary>${(node.legs||[]).map(leg=>`<div><b>${esc(leg.label||'')}</b> · ${leg.direction==='up'?'вверх':'вниз'} · ${status(leg)}${(leg.models||[]).map(render).join('')}</div>`).join('')}</details>`;
 }
 return '<p><b>Вложенные модели</b> · исследовательская проверка выбранных поворотов. Непроверенные листья не считаются доказанными; отсутствие модели не исключает другую разметку. Старший контекст не проверен.</p>'+render(tree);
}
function waveLevelsHtml(pattern,levels){
 const own=(levels||[]).filter(l=>l.pattern_id===pattern.id&&Number.isFinite(l.price));
 if(!own.length)return '<p>Уровней этой модели в снимке нет.</p>';
 const roles={reference:'ориентир',continuation_invalidation:'отмена гипотезы продолжения · не торговый стоп',confirmation:'подтверждение'};
 const origins={measured_reference:'измеренный ориентир',research_assumption:'исследовательское допущение',engineering_policy:'инженерная политика'};
 return '<details class="wave-level-details"><summary>Уровни · формулы и исходные точки</summary><p>Измерения опубликованной модели, не готовые входы. wing — масштаб поворотов, не доказанная степень Эллиотта. Уровень мог быть достигнут ещё до публикации. Коэффициенты с пометкой research assumption — исследовательские допущения, не правила автора.</p>'+own.map(l=>`<div><b>${esc(l.label||l.kind)} · ${esc(fmt(l.price))}</b><br>${esc(roles[l.role]||l.role||'роль не сохранена в старом снимке')} · ${esc(l.degree||pattern.degree||'')}<br><code>${esc(l.formula||'формула не сохранена в старом снимке')}</code><br>${(l.source_points||[]).map(p=>`P${esc(String(p.index))} (${esc(p.label||'')}) · ${esc(date(p.t))} UTC · ${esc(fmt(p.p))}`).join('<br>')}<br>${esc(l.basis||'происхождение не сохранено в старом снимке')}<br>Основание: ${esc(origins[l.basis_status]||l.basis_status||'не сохранено в старом снимке')} · ${l.author_verified===false?'автором по видео не проверено':'статус авторской сверки не установлен'}<br>Доступно: ${Number.isFinite(l.available_at)?esc(date(l.available_at))+' UTC':'время не сохранено в старом снимке'}</div>`).join('')+'</details>';
}
function waveConditionsHtml(pattern){
 const policy=pattern.evidence?.condition_policy,m=pattern.evidence?.wave_measurements;
 if(!policy)return '<p class="wave-conditions">Условия не сохранены в старом снимке; автоматическое подтверждение не восстанавливается.</p>';
 const c=policy.continuation_cancellation||{};
 return '<details class="wave-conditions"><summary>Измерения и условия · не торговые команды</summary><p>Распознавание структуры не равно подтверждению сделки. Авторские anchors и условия по видео не проверены. Автоматическое торговое подтверждение не установлено. Правило входа по наклонной не установлено.</p>'+`<p>Семейство: ${esc(policy.model_family)} · доступно ${esc(date(policy.available_at))} UTC.<br>Отмена гипотезы продолжения: <code>${esc(c.operator||'не сохранено')}</code> · только строгий выход тенью закрытой свечи, касание не отменяет. Инженерная политика, не торговый стоп и не удаление исторической фигуры. Нарушение за время подтверждения пивота известно только при публикации.</p>`+(m?'<p>Арифметические длины · не прогноз и не условие валидации; допуск равенства не установлен.</p>'+m.lengths.map(x=>`<div>${esc(x.wave)}: ${esc(fmt(x.value))} · <code>${esc(x.formula)}</code><br>${(x.source_points||[]).map(p=>`P${esc(String(p.index))} (${esc(p.label||'')}) · ${esc(date(p.t))} UTC · ${esc(fmt(p.p))}`).join('<br>')}</div>`).join('')+'<p>'+m.ratios.map(x=>`${esc(x.comparison)}: ${Number.isFinite(x.value)?esc(fmt(x.value)):'не определено'} · ${esc(x.formula)}`).join('<br>')+'</p>':'<p>Волновые сравнения для этой геометрии не назначены.</p>')+'</details>';
}
function waveZonesHtml(analysis){
 if(!analysis)return '<p class="wave-zone-evidence">Данные зон ещё не получены.</p>';
 const policy=analysis.zone_policy,zones=analysis.zones||[],sweeps=(analysis.patterns||[]).filter(p=>p.type==='sweep');
 const statuses={open:'дальняя граница не достигнута',partial:'частичное достижение по тени',filled:'дальняя граница достигнута / пройдена',disconnected:'наблюдение прервано разрывом истории'};
 const when=t=>Number.isFinite(t)?esc(date(t))+' UTC':'не установлено';
 const source=x=>`${esc(x.label||'')} · ${when(x.t)} · O ${esc(fmt(x.o))} / H ${esc(fmt(x.h))} / L ${esc(fmt(x.l))} / C ${esc(fmt(x.c))}`;
 return '<details class="wave-zone-evidence"><summary>Баланс, гэпы и проколы · ценовые признаки</summary><p>Авторский баланс: '+(policy?.author_balance?.status==='unresolved'?'формула не установлена; зоны баланса не строятся.':'статус не сохранён / не подтверждён.')+'</p><p>FVG — неперекрытие теней первой и третьей из трёх соседних свечей. Средняя свеча может проходить через всю зону. Ценовой гэп — неперекрытие теней двух соседних свечей, не пропуск данных. Ни то ни другое не доказывает отсутствие сделок.</p><p>Свечной прокол — первый строгий выход за ранее подтверждённый экстремум с закрытием обратно за уровень на той же свече. Это не доказанные заявки, стопы или ликвидации. Для заявок нужны данные книги, для исполнений — лента сделок; скрытые стопы по OHLC не определяются. Такие данные здесь не подключены.</p><p>Заполнение — только глубина достижения цены тенью, не доля проторгованного объёма. Перескок цены через зону может достичь дальней границы без наблюдаемого пересечения диапазона свечой. Касание края даёт 0% глубины.</p>'+(!policy?'<p>Старый снимок: политика зон не сохранена; неизвестное не восстанавливается.</p>':'')+`<p>Сохранено зон: ${zones.length}; предел 50 зон / 500 свечей. Исчезновение из окна не означает заполнения.</p>`+zones.map(z=>{
  const d=z.definition;
  return `<details><summary>${esc(z.type==='fvg'?'FVG':z.type==='price_gap'?'Ценовой гэп':z.type)} · ${esc(fmt(z.low))}–${esc(fmt(z.high))} · ${esc(statuses[z.status]||z.status)}</summary><p>Доступно: ${when(z.confirmed_at)}. ${z.direction==='up'?'Восходящий':'Нисходящий'} ценовой разрыв.<br>Глубина достижения: ${Number.isFinite(z.filled_fraction)?esc((z.filled_fraction*100).toFixed(1))+'%':'не сохранена'} · не вероятность.<br>Первое пересечение диапазона: ${when(z.first_touch_at)}.<br>Первое достижение / проход: ${when(z.first_reach_at)}.<br>Перескок без пересечения: ${when(z.gap_through_at)}.<br>Дальняя граница: ${when(z.filled_at)}; разрыв истории: ${when(z.disconnected_at)}.</p>`+(d?`<p>Основание: построение по OHLC, не проверенное правило автора.<br><code>${esc(d.condition)}</code> · <code>${esc(d.bounds_formula)}</code><br>${(d.source_candles||[]).map(source).join('<br>')}<br>Метрика: <code>${esc(z.fill_policy?.formula||'не сохранена')}</code></p>`:'<p>Определение и исходные свечи не сохранены в старом снимке.</p>')+'</details>';
 }).join('')+(zones.length?'':'<p>Ценовых зон в доступной истории нет.</p>')+`<p>Свечные проколы: ${sweeps.length} в сохранённом окне; ниже последние 10.</p>`+sweeps.slice(-10).map(p=>{
  const d=p.evidence?.definition;
  return `<details><summary>Ценовой прокол · ${when(p.confirmed_at)}</summary>`+(d?`<p><code>${esc(d.condition)}</code>; P = ${esc(fmt(d.reference?.p))}. Экстремум известен ${when(d.reference?.available_at)}.<br>${source(d.event_candle||{})}<br>Это OHLC-признак, не факт сбора ликвидности.</p>`:'<p>Определение не сохранено в старом снимке; факт ликвидности не установлен.</p>')+'</details>';
 }).join('')+'</details>';
}
function waveContextHtml(pattern,analysis){
 const c=pattern.context_policy,h=pattern.higher_context;
 if(!c)return '<p class="wave-context">Контекст и сортировка не сохранены в этом снимке.</p>';
 const life={active:'активная публикация',cancelled_by_invalidation:'отменена по ценовому условию',gap_disconnected:'история прервана',unpublished_or_missing_detail:'нет подтверждённой публикации или точных границ',unresolved_status:'состояние не установлено'};
 const states={compatible:'совместим по инженерным признакам',conflict:'расхождение инженерных признаков',unresolved:'не установлен'};
 const reasons={missing_sampled_wing:'нет масштаба поворотов',higher_tf_not_coarser_in_sampled_duration:'длительность старшего sampled wing не больше младшего',no_full_anchor_time_price_containment:'нет полного временного и ценового вложения якорей',missing_direction:'направление не установлено',direction_agrees:'направления совпадают',direction_differs_not_elliott_contradiction:'направления различаются; это не нарушение правил Эллиотта',containment_and_direction_never_prove_parent_position:'вложение и направление не доказывают родителя',lower_not_live_or_missing_detail:'младшая публикация не активна либо недостаточно данных',engineering_context_not_parent_validation:'сопоставление не подтверждает родительскую модель',no_eligible_higher_publication_or_missing_step:'нет доступной старшей публикации или длительности интервала'};
 const why=xs=>(xs||[]).map(x=>esc(reasons[x]||x)).join('; ');
 const b=c.rank_basis||{};
 const ids=analysis?.ranking?.ordered_ids||[];
 const alternatives=c.alternative_ids||[];
 const links=(analysis?.evolution?.links||[]).filter(l=>l.from===pattern.id||l.to===pattern.id);
 const events=(analysis?.evolution?.events||[]).filter(e=>e.id===pattern.id);
 const eventNames={publication:'публикация',invalidation:'отмена',gap:'разрыв истории'};
 return `<details class="wave-context"><summary>Альтернативы, сортировка и старший контекст</summary><p><b>${esc(life[c.lifecycle]||c.lifecycle)}</b>. Место в сортировке: ${c.rank?esc(String(c.rank))+' / '+ids.length:'вне активных моделей'}. Это порядок показа, не вероятность успеха.</p><p>Приоритет по порядку: поддержка внутренних моделей (${b.internal_support?'есть':'нет'}), статус candidate (${b.candidate_status?'да':'нет'}), число якорей (${esc(String(b.anchor_count??'—'))}), новизна публикации, ID. Статусы не повышаются.</p><p>Альтернативы общего начала / сегмента / sampled wing: ${alternatives.length?alternatives.slice(0,12).map(esc).join(', '):'не найдены в сохранённом окне'}${alternatives.length>12?' · показаны первые 12':''}. Это исторические варианты, не обязательно одновременно активные.</p>${links.length?'<p>'+links.slice(0,12).map(l=>`${esc(l.from)} → ${esc(l.to)} · ${esc(date(l.at))} UTC · развитие показа, не отмена старого`).join('<br>')+'</p>':''}<p>${events.map(e=>`${esc(eventNames[e.kind]||e.kind)} · ${esc(date(e.at))} UTC`).join('<br>')}</p><p>История ограничена последними 60 публикациями в окне до 500 свечей, без постоянного архива. Исчезновение из окна не означает отмены.</p><b>Межинтервальный контекст: ${esc(h?states[h.state]||h.state:'не сохранён')}</b><p>${h?why(h.reasons):'Старший контекст не проверен в этом снимке.'}</p>${h?'<details><summary>Сопоставления · '+(h.comparisons||[]).length+'</summary>'+(h.comparisons||[]).map(x=>`<p>${esc(labels[x.higher_timeframe]||x.higher_timeframe)} · ${esc(x.higher_id)} · ${esc(states[x.state]||x.state)}<br>Опубликован: ${esc(date(x.published_at))} UTC<br>${why(x.reasons)}</p>`).join('')+'</details>':''}<p>wing × интервал — только масштаб выборки, не установленная степень Эллиотта. Временное вложение и направление не доказывают родителя; расхождение не отменяет модель. Используются только старшие публикации, известные к моменту младшего снимка.</p></details>`;
}
function waveStep(tf){return tf==='15s'?15000:tf==='30s'?30000:Number(tf)*60000}
function waveNow(){return state?.now+Math.max(0,Date.now()-lastStatusAt)}
function waveTrackKey(tf){return 'scanner-plan-track-v1:'+symbol+':'+tf}
function waveStore(key,value){try{localStorage.setItem(key,JSON.stringify(value))}catch{throw Error('Журнал не сохранён: хранилище браузера недоступно или заполнено. Скачайте журнал и освободите место.')}}
function waveStartPlan(chart){
 try{
  if(focusSignal)throw Error('Нельзя запускать план по архивному снимку.');
  if(offline||!lastStatusAt||Date.now()-lastStatusAt>15000||!lastChartAt||Date.now()-lastChartAt>20000)throw Error('Для запуска нужны свежие данные сервера.');
  const key=waveTrackKey(chart.tf),previous=waveLoad(key,null);
  if(previous&&!PlanTracker.isTerminal(previous))throw Error('Сначала остановите действующий план. Изменение черновика не меняет его условия.');
  const input={};chart.waveBox.querySelectorAll('[data-plan]').forEach(i=>input[i.dataset.plan]=i.value);
  const model=waveSelected(chart,chartData?.analysis?.[chart.tf]);
  if(model&&['invalidated','disconnected'].includes(model.status))throw Error('Выбранная модель отменена или её история прервана. Выберите другую модель.');
  const plan=PlanTracker.create(input,{now:waveNow(),step:waveStep(chart.tf),lastT:chart.data().at(-1)?.t,symbol,tf:chart.tf,model});
  if(previous){const history=waveLoad(key+':history',[]);history.push(previous);waveStore(key+':history',history.slice(-10))}
  waveStore(key,plan);wavePlanStatus(chart);toast('План запущен. Условия зафиксированы; это не торговый сигнал.');
 }catch(e){toast(e.message)}
}
function waveMonitorSnapshot(){
 if(focusSignal||!chartData||chartData.symbol!==symbol)return;
 for(const tf of ['120','7','1','15s','30s']){
  const key=waveTrackKey(tf),p=waveLoad(key,null);if(!p||PlanTracker.isTerminal(p))continue;
  const bars=tf==='30s'?thirty(chartData.series['15s']||[]):chartData.series[tf]||[];
  const next=PlanTracker.advance(p,bars,waveNow());
  if(JSON.stringify(next)!==JSON.stringify(p))try{waveStore(key,next)}catch(e){toast(e.message)}
 }
}
function waveExportPlan(chart){
 const key=waveTrackKey(chart.tf),blob=new Blob([JSON.stringify({schema:1,symbol,tf:chart.tf,current:waveLoad(key,null),previous:waveLoad(key+':history',[]),disclaimer:'Локальные наблюдения, не сигналы и не полный аудит рынка.'},null,2)],{type:'application/json'});
 const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`plan-${symbol}-${chart.tf}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function wavePlanStatus(chart){
 const box=chart.waveBox,plan={};box.querySelectorAll('[data-plan]').forEach(i=>plan[i.dataset.plan]=i.value);
 const out=box.querySelector('.wave-plan-status'),last=chart.data().at(-1),model=waveSelected(chart,chartData?.analysis?.[chart.tf]);
 const tracked=waveLoad(waveTrackKey(chart.tf),null),journal=box.querySelector('.wave-plan-journal');
 const names={watching:'Наблюдение',confirmed:'Условие подтверждения выполнено',invalidated:'ОТМЕНЁН · касание уровня',expired:'Срок истёк',stopped:'Остановлен вручную'};
 const events={created:'План создан',invalidated:'Касание отмены',confirmed:'Подтверждение закрытием',zone_enter:'Закрытие в зоне',zone_exit:'Закрытие вне зоны',gap:'ПРОПУСК ИСТОРИИ',expired:'Срок истёк',stopped:'Остановлен вручную'};
 box.querySelector('[data-plan-action="start"]').disabled=!!focusSignal||!!tracked&&!PlanTracker.isTerminal(tracked);
 box.querySelector('[data-plan-action="stop"]').disabled=!!focusSignal||!tracked||PlanTracker.isTerminal(tracked);
 const journalHtml=tracked?`<b>${esc(names[tracked.status]||tracked.status)}</b><p>Создан: ${esc(date(tracked.createdAt))} UTC · до ${esc(date(tracked.expiresAt))} UTC<br>Зафиксировано: ${tracked.terms.direction==='up'?'рост':'снижение'} · зона ${esc(String(tracked.terms.low??'—'))}–${esc(String(tracked.terms.high??'—'))} · отмена ${esc(String(tracked.terms.cancel??'не задана'))} · подтверждение ${esc(String(tracked.terms.confirm??'не задано'))}<br>Модель: ${esc(tracked.model?(waveNames[tracked.model.type]||tracked.model.label||tracked.model.id):'не выбрана')}<br>Последняя проверенная свеча закрылась: ${tracked.lastChecked?esc(date(tracked.lastChecked))+' UTC':'ещё нет полных свечей после запуска'}</p>${tracked.coverageIncomplete?'<p class="warntext">Есть пропуски: отмена или подтверждение могли произойти в недоступных свечах. Отсутствие зарегистрированной отмены не означает, что план действителен.</p>':''}<details><summary>События · ${tracked.events.length}${tracked.droppedEvents?' · ранние сокращены: '+tracked.droppedEvents:''}</summary>${tracked.events.slice().reverse().map(e=>`<div>${esc(date(e.at))} UTC · ${esc(events[e.type]||e.type)}${e.price!==undefined?' · '+esc(fmt(e.price)):''}${e.type==='gap'?' · '+esc(date(e.from))+' — '+esc(date(e.to))+' UTC':''}</div>`).join('')}</details><p class="fine">Хранятся до 200 последних событий плана и 10 предыдущих планов этой пары/интервала. Перед заменой важного плана скачайте журнал. Снимок модели не обновляется задним числом.</p>`:'Наблюдение ещё не запущено. Старые поля 1.3.0 сохранены как черновик.';
 if(chart.waveJournalHtml!==journalHtml){const opened=journal.querySelector('details')?.open;journal.innerHTML=journalHtml;const details=journal.querySelector('details');if(details&&opened)details.open=true;chart.waveJournalHtml=journalHtml}
 if(focusSignal){out.textContent='В архивном снимке текущий план не оценивается.';journal.hidden=true;return}journal.hidden=false;
 if(!plan.direction||!last){out.textContent='Задайте направление и, при необходимости, зону и цену отмены. План хранится в этом браузере для пары и интервала.';return}
 const low=plan.low===''?null:Number(plan.low),high=plan.high===''?null:Number(plan.high),cancel=plan.cancel===''?null:Number(plan.cancel);
 try{PlanTracker.validate(plan)}catch(e){out.textContent=e.message;return}
 // Draft preview only; use the same inclusive touch rule as the journal.
 const cancelNow=cancel!==null&&(plan.direction==='up'?last.l<=cancel:last.h>=cancel);
 out.textContent=[`Черновик · последняя закрытая цена: ${fmt(last.c)}`,model?`Направление модели ${model.direction===plan.direction?'совпадает':'не совпадает'} с черновиком`:'Допустимой модели нет',low===null&&high===null?'Зона не задана':((low===null||last.c>=low)&&(high===null||last.c<=high)?'Цена в зоне':'Цена вне зоны'),cancel===null?'Отмена не задана':cancelNow?'Уровень отмены нарушен последней свечой':'Последняя свеча не нарушает отмену','Изменение полей не меняет запущенный план. Не разрешение на вход.'].join(' · ');
}
function wavePanel(chart){
 const box=chart.waveBox;if(!box)return;
 const analysis=chartData?.analysis?.[chart.tf],pattern=waveSelected(chart,analysis);
 const key=[symbol,chart.tf,chart.waveChoice,analysis?.summary?.as_of,pattern?.id,pattern?.status,!!focusSignal,JSON.stringify([analysis?.ranking,pattern?.context_policy,pattern?.higher_context,analysis?.zone_policy,analysis?.zones,(analysis?.patterns||[]).filter(p=>p.type==='sweep')])].join('|');
 if(chart.waveRenderKey===key){wavePlanStatus(chart);return}chart.waveRenderKey=key;
 box.querySelector('.wave-title').textContent=focusSignal?'Архив: текущая аналитика скрыта':pattern?`${waveNames[pattern.type]||pattern.label} · ${waveStatuses[pattern.status]||pattern.status}`:'Нет допустимой модели · разметка не придумана';
 const select=box.querySelector('.wave-choice');
 const rank=new Map((analysis?.ranking?.ordered_ids||[]).map((id,i)=>[id,i]));
 const choices=(analysis?.patterns||[]).filter(p=>!['sweep','liquidity_sweep'].includes(p.type)).slice().sort((a,b)=>(rank.get(a.id)??1000)-(rank.get(b.id)??1000)||b.confirmed_at-a.confirmed_at||String(a.id).localeCompare(String(b.id)));
 select.innerHTML='<option value="auto">Основная модель · автоматически</option>'+choices.map(p=>`<option value="${esc(p.id)}">${rank.has(p.id)?String(rank.get(p.id)+1)+'. ':''}${esc(waveNames[p.type]||p.label)} · ${esc(p.degree)} · ${esc(waveStatuses[p.status]||p.status)}</option>`).join('');
 select.value=[...select.options].some(o=>o.value===chart.waveChoice)?chart.waveChoice:'auto';
 const evidence=box.querySelector('.wave-evidence');
 evidence.innerHTML=focusSignal?'Слои нового рынка не накладываются на старый сигнал.':pattern?`<p>Структура опубликована не раньше ${esc(date(pattern.confirmed_at))} UTC; это не подтверждение сделки. Масштаб: ${esc(pattern.degree)}. ${pattern.direction==='up'?'Вверх':'Вниз'}.</p>${waveContextHtml(pattern,analysis)}<pre>${esc(JSON.stringify(pattern.evidence||{},null,2))}</pre>${waveTreeHtml(pattern.model_tree)}${waveConditionsHtml(pattern)}${waveLevelsHtml(pattern,analysis?.levels)}<p>Числовые пороги — исследовательские допущения. Клин/флаг по геометрии не доказывает волновую модель. Уровни — условные сценарии, не гарантированные цели.</p>`:'Подтверждённых точек недостаточно либо сценарии отменены. Нужна история закрытых свечей.';
 if(!focusSignal)evidence.innerHTML+=waveZonesHtml(analysis);
 const planKey=symbol+':'+chart.tf;if(chart.wavePlanKey!==planKey){chart.wavePlanKey=planKey;const plan=waveLoad('scanner-plan:'+planKey,{});box.querySelectorAll('[data-plan]').forEach(i=>i.value=plan[i.dataset.plan]??(i.dataset.plan==='hours'?'24':''))}
 const matches=analysis?.analogs||[];
 box.querySelector('.wave-analogs').innerHTML=focusSignal?'':`<b>Исторические аналоги · ${labels[chart.tf]}</b>`+(matches.length?matches.map(a=>`<div>${esc(date(a.end))} UTC · корреляция ${(a.correlation*100).toFixed(1)}% · затем <span class="${a.return_pct>=0?'long':'short'}">${a.return_pct>=0?'+':''}${a.return_pct.toFixed(2)}%</span> за ${a.horizon_bars} свечей</div>`).join(''):'<p>Недостаточно непрерывной истории.</p>');
 wavePlanStatus(chart);
}
function drawWaveAnalysis(chart,ctx,shown,x,y,left,top,pw,bottom){
 wavePanel(chart);if(focusSignal||!shown.length)return;
 const analysis=chartData?.analysis?.[chart.tf];if(!analysis)return;
 const model=waveSelected(chart,analysis),step=chart.tf==='15s'?15000:chart.tf==='30s'?30000:Number(chart.tf)*60000;
 const tx=t=>{let index=shown.findIndex(c=>c.t===t);if(index>=0)return x(index);if(t<shown[0].t)return left-10;if(t>shown.at(-1).t)return left+pw+10;return null};
 ctx.save();ctx.beginPath();ctx.rect(left,top,pw,bottom-top);ctx.clip();ctx.font='10px system-ui';ctx.textAlign='left';ctx.lineWidth=1.3;
 function path(points,color,dash=[],text=true){ctx.strokeStyle=color;ctx.fillStyle=color;ctx.setLineDash(dash);ctx.beginPath();let active=false;for(const p of points||[]){const xx=tx(p.t);if(xx===null){active=false;continue}if(!active)ctx.moveTo(xx,y(p.p));else ctx.lineTo(xx,y(p.p));active=true}ctx.stroke();if(text)for(const p of points||[]){const xx=tx(p.t);if(xx!==null&&xx>=left&&xx<=left+pw)ctx.fillText(p.label||'',xx+3,y(p.p)-6)}ctx.setLineDash([])}
 if(waveView.zones)for(const z of analysis.zones||[]){if(z.status==='filled'||z.status==='disconnected')continue;const low=z.remaining_low??z.low,high=z.remaining_high??z.high,t=z.t??z.start??z.created_at??z.confirmed_at;if(!Number.isFinite(low)||!Number.isFinite(high)||!Number.isFinite(t))continue;const xx=tx(t);if(xx===null)continue;const start=Math.max(left,xx);ctx.fillStyle=z.type==='fvg'?'#76a7ff20':'#eec87922';ctx.fillRect(start,y(high),left+pw-start,y(low)-y(high));ctx.fillStyle='#93a7ba';ctx.fillText(z.type==='fvg'?'FVG':'Ценовой гэп',start+3,y(high)+11)}
 if(model&&waveView.waves)path(model.points,model.status==='invalidated'?'#a4757a':'#eec879',model.status==='structural_only'?[5,4]:[]);
 if(model&&waveView.subwaves)for(const leg of model.subwaves||[]){const pts=Array.isArray(leg)?leg:leg.points;if(pts)path(pts,'#76a7ff',[2,3],true)}
 if(model&&waveView.levels)for(const l of analysis.levels||[]){if(l.pattern_id!==model.id||!Number.isFinite(l.price))continue;const yy=y(l.price);if(yy<top||yy>bottom)continue;ctx.strokeStyle=l.kind==='invalidation'?'#f27e8880':'#76a7ff70';ctx.fillStyle='#9fb8d7';ctx.setLineDash([4,5]);ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(left+pw,yy);ctx.stroke();ctx.fillText(l.label||l.kind,left+5,yy-3)}
 if(waveView.sweeps)for(const p of analysis.patterns||[])if(['sweep','liquidity_sweep'].includes(p.type)&&p.status!=='disconnected')path(p.points,'#c4a4f4',[2,4]);
 ctx.restore();
}
