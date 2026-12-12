from pathlib import Path
import hashlib
R=Path(__file__).resolve().parent
src=R/'source/bybit-012-scanner-v1.3.0.html'
s=src.read_text();basehash=hashlib.sha256(s.encode()).hexdigest()
assert basehash=='6df3c025097f59119ac61200aba9d8abe2bc83f0f096358b54adee6b4e28c75e','Unexpected baseline bytes'
def rep(a,b):
 global s
 assert s.count(a)==1,(a[:100],s.count(a));s=s.replace(a,b)
# Keep storage compatibility and existing entry observation schema; no secret migration.
rep('<title>WAVE / 012 — Bybit scanner v1.3.0</title>','<title>WAVE / 012 — Bybit scanner v1.4.0</title>')
rep('Пробой точки 1 · фильтры качества и риска · v1.3.0','Пробой точки 1 · проверка данных · v1.4.0')
rep('<div class="notice">v1.3.0:', '<div class="notice"><strong>v1.4.0 · инженерная модель, не точная стратегия автора.</strong> Строгие закрытые свечи, контроль времени, полное окно потока 120с и необязательные фильтры пробоя. Доходность не проверена. <br>Основа v1.3.0:')
rep('<div class="fields"><label class="field">Мин. 0→1, ATR', '<div class="fields"><label class="field">Мин. тело пробоя / диапазон (0 — выкл.)<input id="minBreakoutBody" type="number" min="0" max="1" step="0.05" value="0"></label><label class="field">Макс. диапазон пробоя, ATR (0 — выкл.)<input id="maxBreakoutRange" type="number" min="0" max="20" step="0.25" value="0"></label></div><p class="muted">Опции проекта, не правила Андреева: тело требует свечу по направлению; лимит диапазона отсекает резкие расширения. Пропуск первого пробоя не переносит вход на более позднюю свечу.</p><div class="fields"><label class="field">Мин. 0→1, ATR')
rep("'minImpulseATR','minEfficiency','stopBasis'", "'minImpulseATR','minEfficiency','minBreakoutBody','maxBreakoutRange','stopBasis'")
rep("minEfficiency:num('minEfficiency',0,1),", "minEfficiency:num('minEfficiency',0,1),minBreakoutBody:num('minBreakoutBody',0,1),maxBreakoutRange:num('maxBreakoutRange',0,20),")
start=s.index(' function closed(');end=s.index('\n function quality(',start)
s=s[:start]+''' function closed(rows,tf,now){
  const ms=duration(tf);if(!Array.isArray(rows)||!Number.isFinite(now)||!(ms>0))return [];
  const byTime=new Map(),conflicts=new Set();
  for(const r of rows){if(!Array.isArray(r)||r.length<5||r.slice(0,5).some(v=>v===null||v===''||typeof v==='boolean'))continue;
   const b={t:+r[0],o:+r[1],h:+r[2],l:+r[3],c:+r[4]};
   if(![b.t,b.o,b.h,b.l,b.c].every(Number.isFinite)||!Number.isSafeInteger(b.t)||b.t<0||b.t%ms||b.t+ms>now-1500||b.h<Math.max(b.o,b.c)||b.l>Math.min(b.o,b.c)||b.l<=0)continue;
   const prior=byTime.get(b.t);if(prior&&['o','h','l','c'].some(k=>prior[k]!==b[k]))conflicts.add(b.t);else byTime.set(b.t,b);
  }
  return [...byTime.values()].filter(b=>!conflicts.has(b.t)).sort((a,b)=>a.t-b.t);
 }
 function breakoutQuality(b,d,atr,cfg){
  const range=b.h-b.l,body=range>0?d*(b.c-b.o)/range:0,rangeATR=atr>0?range/atr:Infinity;
  const reasonCodes=[];if((cfg.minBreakoutBody||0)>0&&body<cfg.minBreakoutBody)reasonCodes.push('breakout_body');
  if((cfg.maxBreakoutRange||0)>0&&rangeATR>cfg.maxBreakoutRange)reasonCodes.push('breakout_range');
  return {bodyFraction:body,rangeATR,reasonCodes,pass:reasonCodes.length===0};
 }
''' +s[end:]
rep('rejected={quality:0,distance:0,zone:0,rr:0}', 'rejected={quality:0,distance:0,zone:0,rr:0,breakout:0}')
rep('const p={p:b[j].h,k:1,i:j,t:b[j].t}', 'const p={p:b[j].h,k:1,i:j,t:b[j].t,confirmedAt:b[i].t+cfg.ms}')
rep('const p={p:b[j].l,k:-1,i:j,t:b[j].t}', 'const p={p:b[j].l,k:-1,i:j,t:b[j].t,confirmedAt:b[i].t+cfg.ms}')
rep('if(plan.reject)rejected[plan.reject]++;\n      else signals.push({...q,plan,', 'const breakout=breakoutQuality(b[i],q.d,q.atr,cfg);\n      if(plan.reject)rejected[plan.reject]++;\n      else if(!breakout.pass)rejected.breakout++;\n      else signals.push({...q,plan,breakout,')
rep('return {duration,atr,closed,analyze,quality,tradePlan};','return {duration,atr,closed,analyze,quality,tradePlan,breakoutQuality};')
rep('const min=now-windowMs-15000;', '// Retain maximum supported 120s + 15s independently of current UI settings.\n   const min=now-135000;')
rep('const reasons=[],reasonCodes=[];', "const reasons=[],reasonCodes=[];\n   if(!Number.isFinite(windowMs)||windowMs<10000||windowMs>120000){reasons.push('неподдерживаемое окно');reasonCodes.push('unsupported_window');}")
# server clock cannot remain trusted indefinitely in a slow or suspended cycle.
rep('async function serverTime(signal){', "let clockCheckedMono=null,clockCheckedWall=null;\nfunction assertClockFresh(){if(clockCheckedMono===null||performance.now()-clockCheckedMono>120000||Math.abs((Date.now()-clockCheckedWall)-(performance.now()-clockCheckedMono))>2000)throw Error('Биржевое время устарело; нужен новый проход');}\nasync function serverTime(signal){")
rep("const r=await request('/v5/market/time',{},signal);const t=", "const started=performance.now();const r=await request('/v5/market/time',{},signal);if(performance.now()-started>5000)throw Error('Слишком медленная синхронизация времени; повторите проход');clockCheckedMono=performance.now();clockCheckedWall=Date.now();const t=")
rep('const bars=Engine.closed(r.result.list,t.tf,now);', 'assertClockFresh();const bars=Engine.closed(r.result.list,t.tf,now);')
rep("function attach(q,b,symbol,tf){", "function attach(q,b,symbol,tf){") if False else None
rep("ctx.fillText(String(k),xx+5,yy+(p.k===1?-9:17));", "ctx.fillText(String(k),xx+5,yy+(p.k===1?-9:17));") if False else None
rep('<h3>Что взято из Pine</h3>', '<h3>Дополнения v1.4.0 и происхождение правил</h3><p>0–1–2 ниже — формальная инженерная модель, а не подтверждённый полный метод Игоря Андреева. Опоры рисуются на свече экстремума, но поле confirmedAt означает закрытие свечи, когда опора стала известна. До этого момента вход невозможен. Два новых фильтра пробоя выключены (0) по умолчанию: направленное тело / полный диапазон и максимальный диапазон / ATR на подтверждении 2. Они проверяют только первое закрытие за 1: отклонённый пробой не ждёт следующей удобной свечи. Повышение доходности этими фильтрами не доказано. Конфликтующие дубликаты и несеточные свечи исключаются, разрывы сбрасывают формацию. Поток хранит 120с+15с независимо от текущего окна; это локальная наблюдаемая лента, не гарантия полноты всех сделок биржи. Синхронизация времени старше 120с блокирует новые оценки до следующего прохода. Telegram остаётся выключенным после загрузки; хранение токена в браузере необязательно.</p><h3>Что взято из Pine</h3>')
(R/'bybit-012-scanner-v1.4.0.html').write_text(s)
(R/'base-sha256.txt').write_text(basehash+'\n')
print('Built',len(s.encode()),'base SHA256',basehash)
