'use strict';
// Browser-local observation journal. Does not submit trades or affect signals.
const PlanTracker = (() => {
 const terminal = new Set(['invalidated','expired','stopped']);
 function number(value) { return value === '' || value == null ? null : Number(value); }
 function validate(input) {
  if (!['up','down'].includes(input.direction)) throw Error('Выберите направление плана.');
  const p = {direction:input.direction};
  for (const k of ['low','high','cancel','confirm']) {
   p[k] = number(input[k]);
   if (p[k] !== null && (!Number.isFinite(p[k]) || p[k] <= 0)) throw Error('Цены плана должны быть положительными числами.');
  }
  if (p.low !== null && p.high !== null && p.low > p.high) throw Error('Проверьте границы плана: нижняя должна быть не выше верхней.');
  p.hours = Number(input.hours || 24);
  if (!Number.isFinite(p.hours) || p.hours <= 0 || p.hours > 8760) throw Error('Срок плана: больше 0 и не более 8760 часов.');
  return p;
 }
 function event(p,type,at,extra={}) {
  p.events.push({type,at,...extra});
  if (p.events.length > 200) { p.events.shift(); p.droppedEvents++; }
 }
 function create(input,context) {
  const terms=validate(input),{now,step,lastT,symbol,tf,model}=context;
  if (![now,step,lastT].every(Number.isFinite) || step<=0 || lastT+step>now) throw Error('Нужны серверное время и закрытые свечи.');
  const p={version:1,id:context.id || `${now}-${Math.random().toString(36).slice(2,10)}`,symbol,tf,step,terms,
   createdAt:now,expiresAt:now+terms.hours*3600000,status:'watching',confirmedAt:null,
   nextT:lastT+Math.max(1,Math.ceil((now-lastT)/step))*step,
   lastChecked:null,coverageIncomplete:false,gapCount:0,inZone:false,droppedEvents:0,events:[],
   model:model ? JSON.parse(JSON.stringify(model)) : null};
  event(p,'created',now);
  return p;
 }
 function gap(p,from,to,at) {
  if (to<from) return;
  p.coverageIncomplete=true;p.gapCount++;
  event(p,'gap',at,{from,to});
 }
 function advance(original,candles,now) {
  const p=JSON.parse(JSON.stringify(original));
  if (terminal.has(p.status) || !Number.isFinite(now) || now<p.createdAt) return p;
  const bars=[...candles].filter(c=>c && [c.t,c.h,c.l,c.c].every(Number.isFinite) && c.h>=c.l && c.c>=c.l && c.c<=c.h)
   .sort((a,b)=>a.t-b.t);
  for (const c of bars) {
   const closeAt=c.t+p.step;
   if (c.t<p.nextT || c.t<p.createdAt || closeAt>now || closeAt>p.expiresAt) continue;
   if ((c.t-p.nextT)%p.step!==0) continue; // Wrong candle grid is not continuous history.
   if (c.t>p.nextT) gap(p,p.nextT,c.t-p.step,closeAt);
   p.nextT=c.t+p.step;p.lastChecked=closeAt;
   const q=p.terms;
   // A touch cancels. Cancellation takes precedence over confirmation on the same bar.
   if (q.cancel!==null && (q.direction==='up'?c.l<=q.cancel:c.h>=q.cancel)) {
    p.status='invalidated';p.endedAt=closeAt;event(p,'invalidated',closeAt,{barT:c.t,price:q.cancel});return p;
   }
   if (!p.confirmedAt && q.confirm!==null && (q.direction==='up'?c.c>=q.confirm:c.c<=q.confirm)) {
    p.confirmedAt=closeAt;p.status='confirmed';event(p,'confirmed',closeAt,{barT:c.t,price:c.c});
   }
   const inZone=(q.low!==null || q.high!==null) && (q.low===null || c.c>=q.low) && (q.high===null || c.c<=q.high);
   if (inZone!==p.inZone) {p.inZone=inZone;event(p,inZone?'zone_enter':'zone_exit',closeAt,{barT:c.t,price:c.c});}
  }
  if (now>=p.expiresAt) {
   const lastStart=p.nextT+Math.floor((p.expiresAt-p.step-p.nextT)/p.step)*p.step;
   if (lastStart>=p.nextT) gap(p,p.nextT,lastStart,p.expiresAt);
   p.status='expired';p.endedAt=p.expiresAt;event(p,'expired',p.expiresAt);
  }
  return p;
 }
 function stop(original,now) {
  const p=JSON.parse(JSON.stringify(original));
  if (!terminal.has(p.status)) {p.status='stopped';p.endedAt=now;event(p,'stopped',now);}
  return p;
 }
 return {validate,create,advance,stop,isTerminal:p=>terminal.has(p.status)};
})();
if (typeof module!=='undefined') module.exports=PlanTracker;
