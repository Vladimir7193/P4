"""Isolated native-core conformance adapter, NOT a live recorder or send pipeline.

Import using candidate checkout on PYTHONPATH. Never call Scanner.start().
Native trade/put/finalizer/queue/evaluate_async remain unchanged. Only research
warmup is stricter. Native notification enrichment/transport are NOT exercised.
"""
import asyncio
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import threading
import time

from engine import aggregate, contiguous
from scan_admission import AdmissionQueue
from server import Scanner
from shadow_economics import executable_rr

ACTIVE = ContextVar('research_ticket', default=None)

def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(',', ':'),
        default=lambda c: vars(c), allow_nan=False).encode()).hexdigest()

@contextmanager
def deny_network():
    """Process-local fail-fast guard, not an OS security sandbox; no live mode."""
    def deny(*a, **kw): raise RuntimeError('research_network_forbidden')
    names = [(socket.socket, 'connect'), (socket.socket, 'connect_ex'),
             (socket.socket, 'sendto'), (socket, 'getaddrinfo'),
             (socket, 'gethostbyname'), (socket, 'gethostbyname_ex')]
    old = [(o, n, getattr(o, n)) for o, n in names]
    try:
        for o, n, _ in old: setattr(o, n, deny)
        yield
    finally:
        for o, n, f in old: setattr(o, n, f)

class Audit:
    def __init__(self, path):
        self.file = open(path, 'x', encoding='utf-8')
        self.lock = threading.Lock()
        self.seq = 0
    def emit(self, kind, **data):
        with self.lock:
            self.seq += 1
            row = dict(seq=self.seq, kind=kind, local_mono_ns=time.monotonic_ns(), **data)
            self.file.write(json.dumps(row, sort_keys=True, allow_nan=False)+'\n')
            self.file.flush()
            os.fsync(self.file.fileno())
            return row
    def close(self): self.file.close()

class TracedQueue(AdmissionQueue):
    def __init__(self, audit, maxsize=100):
        self.audit = audit
        super().__init__(maxsize=maxsize)
    def admit(self, item):
        old = self._queue.get(item.symbol)
        result = super().admit(item)
        context = item.context
        a = context['slice'] if context else None
        # Stable input identity deliberately excludes request decision time D.
        prefix = digest((item.symbol, context['generation'], context['boundary'],
            a.trigger_close_ms, a.minutes, a.seconds, context['rules'])) if a else None
        self.audit.emit('admission', ticket_id=item.identity, symbol=item.symbol,
            prefix_id=prefix, trigger_close_ms=a.trigger_close_ms if a else None,
            outcome=result, replaces_ticket_id=old.identity if result=='superseded_pending' else None)
        if result=='superseded_pending':
            self.audit.emit('terminal', ticket_id=old.identity, state='superseded', reason='new_pending_ticket', successor_ticket_id=item.identity)
        return result

class ResearchScanner(Scanner):
    """Fresh isolated DB only. Caller owns lifecycle and input provenance.

    The virtual now is for conformance: receive/usable monotonic timestamps
    belong to THIS execution, not the historical live process. Never relabel
    these timings as market latency. All production config defaults untouched.
    """
    def __init__(self, data_dir, audit_path, *, symbol, virtual_now_ms):
        root = Path(data_dir)
        if root.exists() and any(root.iterdir()): raise ValueError('fresh research directory required')
        self.audit = Audit(audit_path)
        self.virtual_now_ms = int(virtual_now_ms)
        super().__init__(root)
        self.config.update(telegram_enabled=False, manual_candidates_enabled=False)
        self.config['rules']['p3_strict'] = False
        self.config.update(telegram_token='', telegram_chat_id='', telegram_proxy='')
        self.save_config()
        self.symbols = [symbol]
        self.allowed_from[symbol] = 0
        self.scan_queue = TracedQueue(self.audit)
        self.quote = None
        self.quote_generation = 0
        self.audit.emit('research_started', symbol=symbol,
            profile='candidate_native_core_virtual_now', minute_tail=4500, fine_tail=240,
            native_mtf_enrichment=False, notifications=False, trading=False)
    def now(self): return self.virtual_now_ms
    async def start(self): raise RuntimeError('use_start_core_only')
    async def get(self, *a, **kw): raise RuntimeError('research_http_forbidden')
    async def telegram(self, *a, **kw): raise RuntimeError('research_notification_forbidden')
    async def notifier(self): raise RuntimeError('research_notifier_forbidden')
    async def enrich_notification_liquidity(self, *a, **kw):
        raise RuntimeError('research_live_enrichment_forbidden')
    async def start_core(self):
        if self.tasks: raise RuntimeError('already_started')
        if self.config['telegram_enabled']: raise RuntimeError('unsafe_config')
        self.tasks = [asyncio.create_task(self.finalizer(), name='research-native-finalizer'),
                      asyncio.create_task(self.scan_worker(), name='research-native-worker')]
    def set_clock(self, virtual_now_ms):
        if virtual_now_ms < self.virtual_now_ms: raise ValueError('virtual clock regression')
        self.virtual_now_ms = int(virtual_now_ms)
        # Conformance clock availability, NOT an exchange clock sample.
        self.offset = 0
        self.last_sync = time.monotonic()
    def reset_research(self, cause):
        self.quote = None
        self.quote_generation += 1
        self.invalidate_streams(self.symbols, cause=cause)
        self.audit.emit('research_reset', cause=cause, quote_generation=self.quote_generation)
    def observe_quote(self, bid, ask, *, receive_mono_ns=None):
        at = time.monotonic_ns() if receive_mono_ns is None else receive_mono_ns
        self.quote = None
        if (type(at) is not int or at < 0 or at > time.monotonic_ns()
            or not all(type(x) in (int,float) and math.isfinite(x) and x>0 for x in (bid,ask))
            or bid>ask): return False
        self.quote = dict(bid=bid, ask=ask, receive_mono_ns=at, generation=self.quote_generation)
        return True
    def warmup(self, symbol, context):
        if context is None: return 'unknown_context'
        a=context['slice']; minutes=a.minutes; fine=a.seconds[-240:]
        if len(minutes)<4500: return 'minute_tail_incomplete'
        if (not contiguous(minutes,60000) or minutes[-1].t+60000 != a.trigger_close_ms//60000*60000
            or not all(self._valid_candle(c) for c in minutes)): return 'minute_tail_gap_or_invalid'
        bars=aggregate(list(minutes),7,context['rules']['anchor_7m'])
        if len(bars)<max(60,context['rules']['cci_period']+12): return 'setup_warmup_incomplete'
        if len(fine)<240 or not contiguous(fine,15000): return 'fine_tail_incomplete'
        if fine[0].t<context['boundary'] or fine[-1].t+15000!=a.trigger_close_ms:
            return 'fine_tail_reset_or_stale'
        if not all(self._valid_candle(c) for c in fine): return 'fine_tail_invalid'
        return None
    def calculate_snapshot(self, *args):
        ticket=ACTIVE.get()
        self.audit.emit('detector_start', ticket_id=ticket)
        try: return super().calculate_snapshot(*args)
        finally: self.audit.emit('detector_end', ticket_id=ticket)
    async def evaluate_async(self, symbol, admission=None):
        ticket=admission.identity if admission else None
        token=ACTIVE.set(ticket)
        self.audit.emit('worker_start', ticket_id=ticket, symbol=symbol)
        try:
            if self.config['telegram_enabled'] or self.config['rules']['p3_strict']:
                raise RuntimeError('unsafe_research_config')
            reason=self.warmup(symbol, admission.context if admission else None)
            if reason:
                self.audit.emit('terminal', ticket_id=ticket, state='unknown', reason=reason)
                return
            before={r[0] for r in self.db.execute('SELECT id FROM signals')}
            await super().evaluate_async(symbol, admission)
            created=[]
            for ident,payload in self.db.execute('SELECT id,payload FROM signals').fetchall():
                if ident in before: continue
                created.append(ident)
                self.shadow_pair(ident,json.loads(payload),ticket)
            self.audit.emit('terminal', ticket_id=ticket,
                state='persisted_positive' if created else 'no_new_persisted_signal',
                reason=self.reasons.get(symbol), signal_ids=created)
        except asyncio.CancelledError:
            self.audit.emit('terminal', ticket_id=ticket, state='censored', reason='cancelled')
            raise
        except Exception as exc:
            self.audit.emit('terminal', ticket_id=ticket, state='error', reason=type(exc).__name__)
            raise
        finally:
            self.audit.emit('worker_end', ticket_id=ticket)
            ACTIVE.reset(token)
    def shadow_pair(self, ident, event, ticket):
        # Synchronous final shadow snapshot: no awaits between baseline and quote.
        started=time.monotonic_ns()
        baseline=self.baseline_delivery_gate(ident,event)
        q=self.quote
        at=time.monotonic_ns()
        reason='missing_quote' if q is None else None
        age=(at-q['receive_mono_ns'])/1e6 if q else None
        if q and (q['generation']!=self.quote_generation or not 0<=age<=2000): reason='stale_or_reset_quote'
        costs=[(0,0),(5,2)] # bps per entry/exit, adverse slippage per leg; assumptions
        results=[dict(fee_bps=fee,slippage_bps=slip,result=(dict(state='unknown',reason=reason)
            if reason else executable_rr(event,q['bid'],q['ask'],entry_fee_bps=fee,
            exit_fee_bps=fee,slippage_bps=slip,min_rr=event['rules']['min_rr']))) for fee,slip in costs]
        self.audit.emit('shadow_pair', ticket_id=ticket, signal_id=ident,
            event_uid=event.get('delivery_source',{}).get('event_uid'), frozen_signal_hash=digest(event),
            trigger_close_ms=event['time'], baseline_status=baseline['status'],
            baseline_eligible=baseline['status']=='ELIGIBLE_OBSERVED_PREFIX',
            quote=q,quote_age_ms=age,economics=results,check_started_ns=started,
            check_finished_ns=at,mtf_start_ns=None,mtf_end_ns=None,send_ns=None,
            scope='shadow_core_only_no_notification_authorization_no_fill')
    async def close(self):
        try:
            await super().close()
            # Pending tickets are censored, not silently counted as negative.
            for ticket in self.scan_queue._queue.values():
                self.audit.emit('terminal',ticket_id=ticket.identity,state='censored',reason='shutdown_pending')
            self.audit.emit('research_closed')
        finally: self.audit.close()
