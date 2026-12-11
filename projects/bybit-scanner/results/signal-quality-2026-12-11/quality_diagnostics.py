"""Test-only diagnostics; invoke with isolated ZIP+overlay; no product changes."""
import asyncio, copy, json, socket, sys, time
from dataclasses import replace
from unittest.mock import AsyncMock, patch

def deny(*a,**k): raise AssertionError('diagnostic forbids all network')
socket.socket.connect=deny;socket.socket.connect_ex=deny;socket.create_connection=deny;socket.getaddrinfo=deny
import server
from engine import Candle, entry_15s
from test_engine import entry_fixture
from test_manual_candidates import ManualCandidateTests
from test_mtf_snapshot import IntegrationTests
import mtf_snapshot as snap

async def fallback(valid,inject):
    case=IntegrationTests();await case.asyncSetUp()
    try:
        ident,data=case.create()
        old=case.s.minutes['EULUSDT'][-1]
        stale_age=case.clock-(old.t+60000)
        if valid:
            case.s.minutes['EULUSDT']=[Candle(case.clock//60000*60000-60000,100,110,90,100)]
        if inject:
            case.s.db.execute("CREATE TRIGGER inject_evidence_failure BEFORE INSERT ON mtf_assessment_inputs BEGIN SELECT RAISE(ABORT,'injected evidence only'); END;")
        with patch('server.asyncio.sleep',new=AsyncMock()):await case.s.notify_manual_candidate()
        payload,delivery,detail=case.s.db.execute('SELECT payload,delivery,detail FROM manual_candidates WHERE id=?',(ident,)).fetchone()
        capture=json.loads(payload).get('mtf_assessment',{}).get('capture')
        out=dict(valid_minutes=valid,injection=inject,original_minute_age_ms=stale_age,delivery=delivery,detail=detail,capture=capture,telegram_calls=case.s.telegram.await_count,evidence_rows=len(snap.export_rows(case.s.db)))
        assert delivery==('sent' if valid else 'revoked'),out
        assert case.s.telegram.await_count==(1 if valid else 0),out
        if valid and inject:assert capture=='not_stored_observation_failure' and not snap.export_rows(case.s.db),out
        if not valid:assert capture is None,out
        return out
    finally:await case.asyncTearDown()

class StopDiagnostic(Exception):pass
async def stale_signal():
    case=ManualCandidateTests();await case.asyncSetUp()
    try:
        s=case.s;s.config['manual_candidates_enabled']=False
        s.evaluate('EULUSDT')
        ident,payload=s.db.execute('SELECT id,payload FROM signals').fetchone();data=json.loads(payload)
        last=s.seconds['EULUSDT'][-1]
        # A normal new trade candle, not history repair/reconnect; stop already traversed.
        new=Candle(last.t+15000,data['entry'],data['entry']+.05,data['stop']-1,data['stop']-.5,1)
        s.put('EULUSDT',15,[new]);s.db.commit();case.clock=new.t+18000
        async def stop_after_send(*args):
            if s.telegram.await_count:raise StopDiagnostic()
        with patch('server.asyncio.sleep',new=stop_after_send):
            try:await s.notifier()
            except StopDiagnostic:pass
        delivery=s.db.execute('SELECT delivery FROM signals WHERE id=?',(ident,)).fetchone()[0]
        assert new.l<data['stop'] and delivery=='sent' and s.telegram.await_count==1
        return dict(delivery=delivery,telegram_calls=s.telegram.await_count,trigger_close=data['entry'],stop=data['stop'],latest_closed_low=new.l,latest_closed_close=new.c,age_from_trigger_ms=case.clock-data['time'],policy='current notifier sends historical event; no current stop/target recheck')
    finally:await case.asyncTearDown()

def pure():
    bars,setup,rules=entry_fixture();first,reason=entry_15s(bars,setup,rules);assert first
    nextbar=replace(bars[-1],t=bars[-1].t+15000,o=bars[-1].c,h=bars[-1].c+.05,l=bars[-1].c-.05)
    later,later_reason=entry_15s(bars+[nextbar],setup,rules);assert later is None
    a,b=first['line_15s'];slope=(b['p']-a['p'])/(b['t']-a['t']);line=lambda t:a['p']+slope*(t-a['t'])
    # Compare same closed price to bar-open versus bar-close line, no different pivots.
    previous=bars[-2];last=bars[-1];mid=(line(last.t)+line(last.t+15000))/2
    previous=replace(previous,c=line(previous.t+15000)-.1,l=min(previous.l,line(previous.t+15000)-.1))
    adjusted=bars[:-2]+[previous,replace(last,c=mid,h=max(last.h,mid),l=min(last.l,mid))]
    current,why=entry_15s(adjusted,setup,rules)
    open_cross=previous.c<=line(previous.t) and mid>line(last.t)
    close_cross=previous.c<=line(previous.t+15000) and mid>line(last.t+15000)
    assert not open_cross and close_cross and current is None
    return dict(skipped_prefix=dict(on_time_trigger=True,next_prefix_trigger=False,next_prefix_reason=later_reason),projection=dict(slope_per_ms=slope,bar_open_line=line(last.t),bar_close_line=line(last.t+15000),close=mid,open_cross=open_cross,close_cross=close_cross,actual_reason=why))

async def main():
    result=dict(runtime=sys.version,fallback=[await fallback(v,i) for v in (False,True) for i in (False,True)],pending_signal=await stale_signal(),pure=pure())
    print(json.dumps(result,ensure_ascii=False,indent=2))
asyncio.run(main())
