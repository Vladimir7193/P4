"""Offline mechanism benchmark, not detector/market performance. No Scanner startup."""
import ast,asyncio,collections,csv,hashlib,json,pathlib,socket,statistics,time,types
BASE=pathlib.Path(__file__).resolve().parents[2]
OUT=pathlib.Path(__file__).resolve().parent
INPUT=BASE/'review-input/implementation'
def forbidden(*a,**k):raise RuntimeError('network forbidden')
socket.socket.connect=forbidden;socket.socket.connect_ex=forbidden;socket.socket.sendto=forbidden;socket.create_connection=forbidden;socket.getaddrinfo=forbidden
# Execute only reviewed stdlib-only telemetry module and two reviewed methods.
g={};exec(compile(ast.parse((INPUT/'scan_observation.py').read_text()),'reviewed_scan_observation','exec'),g);Observation=g['ScanObservation']
tree=ast.parse((INPUT/'server.py').read_text());scanner=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='Scanner')
methods=[x for x in scanner.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name in ('queue_symbol','scan_worker')]
assert len(methods)==2
ns={'asyncio':asyncio,'time':time};exec(compile(ast.fix_missing_locations(ast.Module(body=[ast.ClassDef(name='Selected',bases=[],keywords=[],body=methods,decorator_list=[])],type_ignores=[])),'reviewed_selected_methods','exec'),ns)
Selected=ns['Selected']
def pct(x,p):
 x=sorted(x);return x[min(len(x)-1,int((len(x)-1)*p))] if x else None
async def arm(n,pattern,on,rep):
 s=Selected();s.symbols={f'S{i}' for i in range(n)};s.scan_queued=set();s.scan_queue=asyncio.Queue();s.latest={};s.rows={};s.history=collections.defaultdict(list);s.obs=Observation() if on else None;s.obs_ns=0;s.accepted=[]
 def observe(stage,symbol=None,**kw):
  if not on:return
  t=time.perf_counter_ns();key=s.obs.register(symbol,s.history[symbol],{'fixed':1},0,'run',s.latest[symbol]*15000+15000)
  if stage=='start':s.obs.mark(key,'started',s.latest[symbol]*15000+15000)
  s.obs_ns+=time.perf_counter_ns()-t;return key
 s.scan_observe=observe;s.reason=lambda *a:None;s.runtime_error=lambda *a:None
 async def evaluate(symbol):
  key=observe('start',symbol);i=s.latest[symbol];r=s.rows[(symbol,i)];r['start_ns']=time.perf_counter_ns();r['accepted']=1;s.accepted.append((symbol,i))
  if on:
   t=time.perf_counter_ns();s.obs.mark(key,'computed',i*15000+15000,positive=i%3==1);s.obs.mark(key,'accepted_current',i*15000+15000);s.obs_ns+=time.perf_counter_ns()-t
 s.evaluate_async=evaluate
 task=asyncio.create_task(s.scan_worker());t0=time.perf_counter_ns();cpu0=time.process_time_ns()
 # Fixed 90 rounds: 9000 independent closes at 100 symbols exceeds 2*4096.
 for first in range(0,90,1 if pattern=='distributed' else 3):
  for i in range(first,first+(1 if pattern=='distributed' else 3)):
   for symbol in sorted(s.symbols):
    now=time.perf_counter_ns();s.latest[symbol]=i;s.history[symbol].append(types.SimpleNamespace(t=i*15000));s.history[symbol]=s.history[symbol][-240:]
    s.rows[(symbol,i)]={'symbol':symbol,'round':i,'available_ns':now,'schedule_ns':now,'start_ns':None,'accepted':0,'synthetic_positive':int(i%3==1)}
    s.queue_symbol(symbol)
    if pattern=='distributed':await s.scan_queue.join()
  if pattern!='distributed':await s.scan_queue.join()
 elapsed=time.perf_counter_ns()-t0;cpu=time.process_time_ns()-cpu0;task.cancel()
 try:await task
 except asyncio.CancelledError:pass
 assert len(s.accepted)==len(set(s.accepted))
 rows=list(s.rows.values());delays=[(r['start_ns']-r['available_ns'])/1e6 for r in rows if r['accepted']]
 name=f'n{n}-{pattern}-obs{int(on)}-r{rep}';file=OUT/(name+'.csv')
 with file.open('w') as f:
  w=csv.writer(f);w.writerow(['symbol','round','available_rel_ns','start_rel_ns','accepted','synthetic_positive'])
  for r in rows:w.writerow([r['symbol'],r['round'],r['available_ns']-t0,'' if r['start_ns'] is None else r['start_ns']-t0,r['accepted'],r['synthetic_positive']])
 return {'name':name,'symbols':n,'pattern':pattern,'telemetry':on,'repeat':rep,'generated':len(rows),'accepted':len(s.accepted),'not_evaluated':len(rows)-len(s.accepted),'synthetic_positive_total':sum(r['synthetic_positive'] for r in rows),'synthetic_positive_accepted':sum(r['synthetic_positive'] for r in rows if r['accepted']),'elapsed_ms':elapsed/1e6,'cpu_ms':cpu/1e6,'telemetry_calls_ms':s.obs_ns/1e6,'conditional_start_delay_ms':{'p50':pct(delays,.5),'p95':pct(delays,.95),'p99':pct(delays,.99),'max':max(delays)},'telemetry_retained':len(s.obs.rows) if on else None,'telemetry_counters':dict(s.obs.totals) if on else None,'accepted_identity_sha256':hashlib.sha256(json.dumps(sorted(s.accepted)).encode()).hexdigest(),'raw_csv':file.name}
async def main():
 results=[]
 for n in (1,25,100):
  for pattern in ('distributed','coalesced3'):
   for rep in range(3):
    pair=[]
    for on in ((False,True) if rep%2==0 else (True,False)):
     r=await arm(n,pattern,on,rep);results.append(r);pair.append(r)
    assert pair[0]['accepted_identity_sha256']==pair[1]['accepted_identity_sha256']
 data={'scope':'Actual AST-extracted queue_symbol/scan_worker + actual ScanObservation; mocked instant evaluate callback; no actual detector/gate/DB/enrichment/transport','preregistered':{'symbols':[1,25,100],'patterns':['distributed await-join after each close','coalesced3 three closes per symbol before yielding'],'rounds':90,'repeats':3,'order':'OFF/ON alternating by repeat','synthetic_positive':'round mod3==1; deliberately adversarial, not market label','warmup':'none; first registration and retention included','no_external_network':True},'environment':{'python':__import__('sys').version,'platform':__import__('platform').platform()},'source_sha256':{n:hashlib.sha256((INPUT/n).read_bytes()).hexdigest() for n in ('server.py','scan_observation.py')},'results':results,'limitations':['Not full planned detector/gate/ACK workload; narrowed for remaining budget','No actual market/reference detector recall or production SLA','Controlled three-close coalescing is deliberate not empirical arrival frequency','Conditional timing excludes unevaluated closes; denominator reports them separately','No restart/churn/fault matrix, no warmup/steady-state timing claim']}
 (OUT/'results.json').write_text(json.dumps(data,indent=2)+'\n')
 for n in (1,25,100):
  for pattern in ('distributed','coalesced3'):
   rs=[r for r in results if r['symbols']==n and r['pattern']==pattern];a=rs[0];off=[r['cpu_ms'] for r in rs if not r['telemetry']];on=[r['cpu_ms'] for r in rs if r['telemetry']];print(n,pattern,'generated',a['generated'],'accepted',a['accepted'],'positive',a['synthetic_positive_accepted'],'/',a['synthetic_positive_total'],'CPU median OFF/ON ms',round(statistics.median(off),2),round(statistics.median(on),2))
asyncio.run(main())
