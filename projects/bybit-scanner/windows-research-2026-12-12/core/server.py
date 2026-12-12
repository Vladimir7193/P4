from scan_admission import Admission, AdmissionQueue
from temporal_slice import ObservedRevisions, TemporalUnknown
"""Local-only Bybit research scanner. Python 3.11+, no exchange API key needed."""
import argparse
import asyncio
from collections import Counter, deque
from contextvars import ContextVar
from contextlib import suppress
import copy
import json
import logging
from logging.handlers import RotatingFileHandler
import math
from pathlib import Path
import re
import secrets
import signal
import socket
import sqlite3
import time
import webbrowser

import aiohttp
from aiohttp import web
from yarl import URL
from engine import Candle, DEFAULT_RULES, aggregate, cci, setup_7m, entry_15s, analogs, divergence_events
from p3_assessment import delivery_allowed, unavailable
from wave_analysis import analyze as analyze_waves
from wave_context import enrich_timeframes
from manual_timeframes import ManualTimeframes, TF_LABELS, validate_timeframes
from mtf_liquidity import CLOSE_GRACE_MS, analyze_liquidity, format_liquidity
import mtf_snapshot
from scan_observation import ScanObservation
from stale_delivery import check as stale_check, retry_delay, POLICY
from event_contract import freeze, project, code_hash, digest, percentiles, SCHEMA_VERSION

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DEFAULT_CONFIG = {"scan_enabled": True, "telegram_enabled": False,
                  "manual_candidates_enabled": True,
                  "manual_timeframes": [7, 15, 60, 120, 240],
                  "telegram_token": "", "telegram_chat_id": "", "telegram_proxy": "", "rules": DEFAULT_RULES}
REST = "https://api.bybit.com"
STREAM = "wss://stream.bybit.com/v5/public/linear"
SUBSCRIPTION_ACK_TIMEOUT = 15
TELEGRAM_SEND_INTERVAL = 0.25
TELEGRAM_OBSERVATION = ContextVar("telegram_observation", default=None)
VERSION = "1.3.4-manual-mtf-liquidity-alerts"
CONTINUITY_HISTORY_LIMIT = 20000
CONTINUITY_EXPORT_LIMIT = 2000
CONTINUITY_KINDS = {"run_started", "stream_reset", "continuity_hold",
                    "minute_repaired", "continuity_verified", "late_trade"}
CONTINUITY_CAUSES = {"unspecified", "clock_changed", "proof_timeout",
                     "process_pause", "clock_unsynchronized", "finalizer_error",
                     "late_unretained", "minute_proof", "late_retained",
                     "symbol_added", "subscription_confirmed", "stream_connect",
                     "stream_disconnect", "future_trade"}


def validate_telegram_proxy(value):
    if not isinstance(value, str):
        raise ValueError("telegram_proxy")
    value = value.strip()
    if not value:
        return ""
    try:
        url = URL(value)
        if (len(value) > 2048 or any(c.isspace() or ord(c) < 32 for c in value)
                or url.scheme not in ("http", "https") or not url.host
                or url.port is None or not 1 <= url.port <= 65535
                or url.path not in ("", "/") or url.query_string or url.fragment
                or (url.password is not None and not url.user)):
            raise ValueError("invalid")
    except Exception:
        raise ValueError("telegram_proxy: ожидается http(s)://login:password@host:port") from None
    return value


def load_config(path):
    config = copy.deepcopy(DEFAULT_CONFIG)
    raw = {}
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
        config.update({k: v for k, v in raw.items() if k in config and k != "rules"})
        config["rules"].update(raw.get("rules", {}))
    # Private release preset migrates existing installs once; an explicit empty
    # saved value means disabled and must never be overwritten on restart.
    preset = ROOT / "telegram-proxy.private.json"
    if "telegram_proxy" not in raw and preset.exists():
        config["telegram_proxy"] = json.loads(preset.read_text(encoding="utf-8"))["telegram_proxy"]
    config["telegram_proxy"] = validate_telegram_proxy(config["telegram_proxy"])
    config["manual_timeframes"] = validate_timeframes(config["manual_timeframes"])
    return config


class Scanner(ManualTimeframes):
    def __init__(self, data_dir=DATA):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "settings.json"
        self.config = load_config(self.config_path)
        self.save_config()
        self.db = sqlite3.connect(self.data_dir / "scanner.sqlite3")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.create_function("observation_now", 0, lambda: self.now() if hasattr(self, "offset") else int(time.time()*1000))
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS candles(
            symbol TEXT, tf INTEGER, t INTEGER, o REAL,h REAL,l REAL,c REAL,v REAL,
            PRIMARY KEY(symbol,tf,t));
          CREATE TABLE IF NOT EXISTS signals(
            id INTEGER PRIMARY KEY, symbol TEXT, setup_id TEXT, t INTEGER,
            payload TEXT, delivery TEXT, detail TEXT DEFAULT '',
            UNIQUE(symbol,setup_id));
          CREATE TABLE IF NOT EXISTS manual_candidates(
            id INTEGER PRIMARY KEY, symbol TEXT, setup_id TEXT, t INTEGER,
            payload TEXT, delivery TEXT, detail TEXT DEFAULT '',
            UNIQUE(symbol,setup_id));
          CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY, t INTEGER, level TEXT, message TEXT);
          CREATE TABLE IF NOT EXISTS continuity_events(
            id INTEGER PRIMARY KEY, t INTEGER NOT NULL, run_id TEXT NOT NULL,
            kind TEXT NOT NULL, symbol TEXT, cause TEXT NOT NULL,
            start_t INTEGER, end_t INTEGER, boundary INTEGER, count INTEGER NOT NULL);
        """)
        self.db.execute("CREATE TABLE IF NOT EXISTS observation_journal(id INTEGER PRIMARY KEY, table_name TEXT, record_id INTEGER, kind TEXT, at INTEGER, payload TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS observation_inputs(table_name TEXT, record_id INTEGER, payload TEXT, PRIMARY KEY(table_name,record_id))")
        for table in ("signals", "manual_candidates"):
            self.db.executescript(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_observed_delete AFTER DELETE ON {table}
            BEGIN DELETE FROM observation_journal WHERE table_name='{table}' AND record_id=OLD.id;
                  DELETE FROM observation_inputs WHERE table_name='{table}' AND record_id=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS {table}_observed_insert AFTER INSERT ON {table}
            BEGIN INSERT INTO observation_journal(table_name,record_id,kind,at,payload)
            VALUES('{table}',NEW.id,'record_created',observation_now(),
                json_object('state',NEW.delivery,'clock','corrected_estimate_or_local_if_unsynced',
                    'queue_depth_signals',(SELECT count(*) FROM signals WHERE delivery='pending'),
                    'queue_depth_candidates',(SELECT count(*) FROM manual_candidates WHERE delivery='pending'))); END;
            CREATE TRIGGER IF NOT EXISTS {table}_observed_status AFTER UPDATE OF delivery ON {table}
            WHEN OLD.delivery != NEW.delivery
            BEGIN INSERT INTO observation_journal(table_name,record_id,kind,at,payload)
            VALUES('{table}',NEW.id,'notification_transition',observation_now(),
                json_object('previous',OLD.delivery,'current',NEW.delivery,'detail',NEW.detail,
                    'clock','corrected_estimate_or_local_if_unsynced')); END;
            """)
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS delivery_safety(
            event_uid TEXT PRIMARY KEY, signal_id INTEGER UNIQUE NOT NULL,
            decision TEXT, terminal INTEGER NOT NULL DEFAULT 0);
          CREATE TABLE IF NOT EXISTS delivery_attempts(
            attempt_id TEXT PRIMARY KEY, event_uid TEXT NOT NULL, checked_at INTEGER,
            snapshot TEXT NOT NULL, invoked_at INTEGER, outcome TEXT, detail TEXT);
        """)
        mtf_snapshot.init_schema(self.db)
        self.db.execute("UPDATE signals SET delivery='unknown',detail='Процесс завершился во время отправки' WHERE delivery='sending'")
        self.db.execute("UPDATE manual_candidates SET delivery='unknown',detail='Процесс завершился во время отправки' WHERE delivery='sending'")
        self.db.commit()
        self.market_observations = {}
        self.implementation_hash = code_hash()
        self.init_timeframes()
        self.session = None
        self.csrf = secrets.token_urlsafe(32)
        self.symbols = []
        self.tickers = {}
        self.minutes = {}
        self.seconds = {}
        self.temporal_revisions = {}
        self.temporal_generation = Counter()
        self.context = {}
        self.liquidity_history = {}
        self.builders = {}
        self.allowed_from = {}
        self.ready = set()
        self.history_pending = {}
        self.reasons = {}
        self.setup_cache = {}
        self.shards = {}
        self.stream_tasks = []
        self.stream_specs = {}
        self.subscription_seq = 0
        self.tasks = []
        self.offset = None
        self.last_sync = 0
        self.clock_sample = None
        self.last_universe = 0
        self.last_scan = 0
        self.boot = "Подключение к Bybit…"
        self.rest_lock = asyncio.Lock()
        self.next_rest = 0.0
        self.history_slots = asyncio.Semaphore(3)
        self.symbol_locks = {}
        self.stopping = False
        self.scan_queue = AdmissionQueue(maxsize=100)
        self.scan_admission_counts = Counter()
        self.scan_queued = set()
        self.async_setup_cache = {}
        self.reason_counts = Counter()
        self.runtime_errors = 0
        self.trades_late = 0
        self.process_resets = 0
        self.finalizer_heartbeat = 0.0
        self.worker_heartbeat = 0.0
        self.finalizer_task = None
        self.scan_worker_task = None
        self.chart_analysis_cache = {}
        self.chart_analysis_lock = asyncio.Lock()
        # Raw live buckets retain first/last trade timestamps for safe late prints.
        # Archived OHLC alone cannot establish their ordering after a restart.
        self.finalized_builders = {}
        self.candle_pending = {}
        self.candle_recovery = Counter()
        self._reconciling = set()
        self.delivery_invalidated = {}
        self.run_id = secrets.token_hex(8)
        self.continuity_writes = 0
        self.journal_continuity("run_started")
        self.db.commit()

    def observe(self, table, ident, kind, **values):
        self.db.execute("INSERT INTO observation_journal(table_name,record_id,kind,at,payload) VALUES(?,?,?,?,?)",
                        (table, ident, kind, self.now(), json.dumps(values, ensure_ascii=False)))
        self.db.commit()

    def freeze_event(self, data, candidate, symbol, delivery, timeframe=7, entry_context=None):
        table = "manual_candidates" if candidate else "signals"
        if self.db.execute(f"SELECT 1 FROM {table} WHERE symbol=? AND setup_id=?", (symbol, data["setup_id"])).fetchone():
            return None
        bars = (self.minutes.get(symbol, []) if timeframe == 7
                else self.mtf_bars.get((symbol, timeframe), []))
        if entry_context is not None and not candidate:
            bars = entry_context["slice"].minutes
        prefix = {"setup_bars": [c.json() for c in bars],
                  "bars15": [] if candidate else [c.json() for c in self.seconds.get(symbol, [])
                      if c.t >= self.allowed_from.get(symbol, 0)]}
        if entry_context is not None and not candidate:
            selected = entry_context["slice"]
            prefix["bars15"] = [c.json() for c in selected.seconds]
            data["temporal_contract"] = {"version": "A-current-revision-v1",
                "trigger_close_ms": selected.trigger_close_ms,
                "decision_mono_ns": selected.decision_mono_ns,
                "max_usable_mono_ns": selected.max_usable_mono_ns,
                "generation": entry_context["generation"], "run_id": self.run_id}
        freeze(data, candidate, self.now(), self.market_observations.get(symbol),
               digest(prefix), delivery == "pending", self.implementation_hash)
        if candidate:
            data["trigger_evidence"] = {"scope": "setup_only_no_entry_trigger",
                "setup": copy.deepcopy(data["setup"]), "timeframe_m": timeframe,
                "reason_codes": ["setup_detected", "entry_not_evaluated"]}
            if bars:
                reference = aggregate(bars, 7, data["rules"]["anchor_7m"]) if timeframe == 7 else bars
                data["observed_times"]["bar_close_at"] = reference[-1].t + timeframe*60000 if reference else None
        setup_bars = aggregate(bars, 7, data["rules"]["anchor_7m"]) if timeframe == 7 else bars
        data["setup_timeframe_m"] = timeframe
        data["setup_last_complete_bar_close_at"] = (setup_bars[-1].t + timeframe*60000 if setup_bars else None)
        if candidate:
            reference_bar = bars[-1] if bars else None
            ref_tf = 1 if timeframe == 7 else timeframe
            data["mtf_reference"] = {"price": data.get("mtf_reference_price"), "timeframe_m": ref_tf,
                "bar_open_at": reference_bar.t if reference_bar else None,
                "bar_close_at": reference_bar.t + ref_tf*60000 if reference_bar else None,
                "basis": "last_closed_1m_at_detection" if timeframe == 7 else "last_closed_native_at_detection",
                "captured_at": self.now()}
        else:
            data["delivery_source"] = {"event_uid": secrets.token_hex(16),
                "run_id": self.run_id, "boundary": self.allowed_from.get(symbol, 0)}
            data["mtf_reference"] = {"price": data.get("entry"), "timeframe_m": 0.25,
                "bar_open_at": data.get("bar_time"), "bar_close_at": data.get("time"),
                "basis": "closed_15s_confirmation_not_executable", "captured_at": self.now()}
        return prefix

    def records(self, table, limit=None):
        if table not in ("signals", "manual_candidates"):
            raise ValueError("event table")
        query = f"SELECT id,payload,delivery,detail FROM {table} ORDER BY id" + (" DESC LIMIT ?" if limit else "")
        rows = [project(json.loads(payload), table, ident, delivery, detail)
                for ident, payload, delivery, detail in self.db.execute(query, (limit,) if limit else ())]
        for row in rows:
            if table == "signals":
                safety = self.db.execute("SELECT decision FROM delivery_safety WHERE signal_id=?", (row["id"],)).fetchone()
                row["eligibility"] = json.loads(safety[0]) if safety and safety[0] else {"status":"UNCHECKED", "policy":POLICY}
            ref = row.get("mtf_assessment")
            row["mtf_evidence_availability"] = ("retained" if ref and self.db.execute(
                "SELECT 1 FROM mtf_assessment_inputs WHERE table_name=? AND record_id=? AND assessment_sha256=?",
                (table,row["id"],ref["assessment_sha256"])).fetchone() else
                ref["capture"] if ref and ref["capture"].startswith("not_stored_") else
                "not_retained" if ref else "legacy_or_not_assessed_unknown")
            ack = self.db.execute("SELECT at,payload FROM observation_journal WHERE table_name=? AND record_id=? AND kind='send_finished' ORDER BY id DESC", (table,row["id"])).fetchall()
            accepted = next(((at,json.loads(v)) for at,v in ack if json.loads(v).get("state") == "sent"), None)
            row["notification"]["last_attempt"] = ({"observed_at": ack[0][0], **json.loads(ack[0][1])} if ack else None)
            row["notification"]["lifecycle_status"] = row["notification"]["status"]
            row["notification"]["telegram_ack_at"] = accepted[1].get("telegram_ack_at") if accepted else None
            row["notification"]["api_acceptance"] = ("accepted" if accepted or row["delivery"] in ("sent","sent_revoked") else "unknown")
            row["notification"]["acceptance_provenance"] = ("durable_attempt_journal" if accepted else "legacy_delivery_state" if row["delivery"] in ("sent","sent_revoked") else "unknown")
            if accepted:
                row["notification"]["status"] = "api_accepted_revoked" if "revoked" in row["delivery"] else "api_accepted"
        return rows

    async def observed_telegram(self, data, table, ident, text):
        def observe(*args, **kwargs):
            try: self.observe(*args, **kwargs)
            except Exception: pass  # optional diagnostics cannot own delivery
        started = time.monotonic_ns()
        at = self.now()
        queue = {t: self.db.execute(f"SELECT count(*) FROM {t} WHERE delivery='pending'").fetchone()[0]
                 for t in ("signals", "manual_candidates")}
        observe(table, ident, "send_started", send_started=at, queue_depth=queue)
        transport = {}
        token = TELEGRAM_OBSERVATION.set(transport)
        try:
            state, detail, retry = await self.telegram(text)
        except BaseException:
            observe(table, ident, "send_interrupted", transport=transport, duration_ms=(time.monotonic_ns()-started)/1e6)
            raise
        finally:
            TELEGRAM_OBSERVATION.reset(token)
        observe(table, ident, "send_finished", state=state,
                     outcome=transport.get("outcome", "override_result_uninstrumented"), retry_after_s=retry,
                     telegram_ack_at=transport.get("telegram_ack_at", self.now() if state == "sent" else None),
                     transport=transport, duration_ms=(time.monotonic_ns()-started)/1e6)
        return state, detail, retry

    def scan_observe(self, action, symbol=None, key=None, reasons=None, positive=None, data=None):
        """Best-effort diagnostics only: never change eligibility/queue/delivery."""
        try:
            if not hasattr(self, "scan_observation"):
                self.scan_observation = ScanObservation()
            observation = self.scan_observation
            if action == "snapshot":
                report = observation.snapshot()
                report["instrumentation_errors"] = getattr(self, "scan_observation_errors", 0)
                return report
            if action == "reset":
                observation.reset(symbol)
            elif action in ("schedule", "start"):
                key = observation.register(symbol, self.seconds.get(symbol, []), self.config["rules"],
                    self.allowed_from.get(symbol, 0), self.run_id, self.now())
                if action == "start" and key is not None:
                    observation.mark(key, "started", self.now())
                    if not hasattr(self, "scan_observation_active"):
                        self.scan_observation_active = {}
                    self.scan_observation_active[symbol] = key
                return key
            elif action == "actionability":
                observation.actionability(data, self.seconds.get(data["symbol"], []), self.now())
            else:
                if key is None and action in ("error", "cancelled"):
                    key = getattr(self, "scan_observation_active", {}).get(symbol)
                if key is not None:
                    observation.mark(key, action, self.now(), reasons, positive)
                if action in ("guard_blocked", "discarded_after_compute", "accepted_current", "error", "cancelled"):
                    active = getattr(self, "scan_observation_active", {})
                    for active_symbol in list(active):
                        if active[active_symbol] == key:
                            del active[active_symbol]
        except Exception:
            self.scan_observation_errors = getattr(self, "scan_observation_errors", 0)+1
            if action == "snapshot":
                return {"unavailable": True, "instrumentation_errors": self.scan_observation_errors}
        return None

    def latency_report(self):
        events = self.records("signals") + self.records("manual_candidates")
        journal = [{"id": i, "table": t, "record_id": r, "kind": k, "at": at, **json.loads(v)}
                   for i,t,r,k,at,v in self.db.execute("SELECT * FROM observation_journal ORDER BY id")]
        close_detect, queue_send, sends, enrich = [], [], [], []
        lookup = {( "manual_candidates" if e["event_type"] == "manual_candidate" else "signals", e["id"]): e for e in events}
        invalid = 0
        def add(dest, value):
            nonlocal invalid
            if value >= 0: dest.append(value)
            else: invalid += 1
        for e in events:
            times = e["observed_times"]
            if e["event_type"] == "baseline_code_entry" and times.get("bar_close_at") is not None and times.get("detected_at") is not None:
                add(close_detect, times["detected_at"]-times["bar_close_at"])
        for j in journal:
            if j["kind"] == "send_finished": sends.append(j["duration_ms"])
            if j["kind"] == "enrichment_finished": enrich.append(j["duration_ms"])
            if j["kind"] == "send_started":
                e = lookup.get((j["table"],j["record_id"]), {})
                enqueued = e.get("observed_times",{}).get("enqueued_at")
                if enqueued is not None: add(queue_send, j["at"]-enqueued)
        return {"schema_version": SCHEMA_VERSION, "events": events, "journal": journal,
            "scan_accounting": self.scan_observe("snapshot"),
            "summary": {"event_counts": dict(Counter(e["event_type"] for e in events)),
                        "baseline_bar_close_to_detection": percentiles(close_detect), "queue_to_attempt": percentiles(queue_send),
                        "attempt_duration": percentiles(sends), "enrichment_duration": percentiles(enrich),
                        "api_request_duration": percentiles([j["transport"]["request_duration_ms"] for j in journal
                            if j["kind"] == "send_finished" and "request_duration_ms" in j.get("transport", {})]),
                        "notification_states": dict(Counter(e["notification"]["status"] for e in events)),
                        "attempt_outcomes": dict(Counter(j["outcome"] for j in journal if j["kind"] == "send_finished")),
                        "negative_wall_clock_deltas_excluded": invalid},
            "limits": ["Offline/synthetic samples are not live latency estimates.",
                "Wall times are corrected exchange-clock estimates in UTC ms; durations use process monotonic clock.",
                "Latest market message is not proven causal to a bar/trigger; exact exchange_event_at/received_at remain null.",
                "API acceptance is not human delivery, reading or fill; no bid/ask/depth or executable price.",
                "Queue-to-attempt includes enrichment and retries; not pure scheduler wait."]}

    def journal_continuity(self, kind, symbol=None, cause="unspecified",
                           start_t=None, end_t=None, boundary=None, count=0):
        if kind == "stream_reset":
            self.scan_observe("reset", symbol)
        """Only structured allowlisted fields; never copy logs or settings."""
        if kind not in CONTINUITY_KINDS or cause not in CONTINUITY_CAUSES:
            raise ValueError("continuity code")
        if symbol is not None and (not isinstance(symbol, str) or
                                   not re.fullmatch(r"[A-Z0-9]{1,40}", symbol)):
            symbol = None
        self.db.execute("""INSERT INTO continuity_events
            (t,run_id,kind,symbol,cause,start_t,end_t,boundary,count)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (self.now(), self.run_id, kind, symbol, cause,
             start_t, end_t, boundary, count))
        self.continuity_writes += 1
        # Bound disk use, without an extra commit/fsync on the hot path.
        # Between cleanups at most 99 additional rows can be retained.
        if self.continuity_writes == 1 or self.continuity_writes % 100 == 0:
            self.db.execute("""DELETE FROM continuity_events WHERE id <
                (SELECT id FROM continuity_events ORDER BY id DESC LIMIT 1 OFFSET ?)""",
                (CONTINUITY_HISTORY_LIMIT-1,))

    def continuity_report(self):
        """Bounded diagnostic snapshot. Deliberately no free-form messages."""
        total = self.db.execute("SELECT COUNT(*) FROM continuity_events").fetchone()[0]
        columns = ("id", "t", "run_id", "kind", "symbol", "cause",
                   "start_t", "end_t", "boundary", "count")
        rows = self.db.execute("""SELECT id,t,run_id,kind,symbol,cause,
            start_t,end_t,boundary,count FROM continuity_events
            ORDER BY id DESC LIMIT ?""", (CONTINUITY_EXPORT_LIMIT,)).fetchall()
        symbols = []
        for symbol in self.symbols:
            if not re.fullmatch(r"[A-Z0-9]{1,40}", symbol):
                continue
            bars = self.seconds.get(symbol, [])
            boundary = self.allowed_from.get(symbol, 0)
            eligible = [c for c in bars if c.t >= boundary]
            contiguous = 0
            previous = None
            for c in reversed(eligible):
                if previous is not None and previous-c.t != 15000:
                    break
                contiguous += 1
                previous = c.t
            pending = self.candle_pending.get(symbol)
            symbols.append({"symbol": symbol, "ready": symbol in self.ready,
                "history_pending": symbol in self.history_pending,
                "allowed_from": boundary, "bars_15s": len(bars),
                "first_15s": bars[0].t if bars else None,
                "last_15s": bars[-1].t if bars else None,
                "contiguous_tail_after_boundary": contiguous,
                "pending_since": pending["since"] if pending else None,
                "pending_minutes": sorted(pending["minutes"]) if pending else []})
        recovery_keys = ("deferred_windows", "zero_slots_recovered", "trade_bars_corrected",
                         "verified_windows", "unproved_windows_reset")
        return {"schema_version": 1, "version": VERSION, "time_ms": self.now(),
            "run_id": self.run_id, "clock_synchronized": self.synchronized(),
            "scope": "Latest bounded structured history; no raw logs, settings, signals or credentials.",
            "counters_since_start": {"runtime_errors": self.runtime_errors,
                "trades_late": self.trades_late, "process_resets": self.process_resets,
                "candle_recovery": {k: self.candle_recovery[k] for k in recovery_keys}},
            "scan_queue": self.scan_queue.qsize(), "scan_admission_counts": dict(self.scan_admission_counts), "symbols": symbols,
            "history": {"retained": total, "exported": len(rows),
                "truncated": total > len(rows), "order": "newest_first",
                "events": [dict(zip(columns, row)) for row in rows]}}

    def _revoke_candle_signals(self, symbol, reason):
        callback = getattr(self, "revoke_pending", None)
        if callback is not None:
            callback(symbol, reason)

    @staticmethod
    def _same_number(a, b):
        # Only floating-point summation slack, not a market-volume tolerance.
        return (math.isfinite(a) and math.isfinite(b)
                and abs(a-b) <= 32*max(math.ulp(a), math.ulp(b)))

    @staticmethod
    def _valid_candle(c):
        return (all(math.isfinite(x) for x in (c.o, c.h, c.l, c.c, c.v))
                and c.v >= 0 and c.l <= min(c.o, c.c) <= max(c.o, c.c) <= c.h
                and (c.v > 0 or c.o == c.h == c.l == c.c))

    def _retain_bucket(self, symbol, bucket):
        retained = self.finalized_builders.setdefault(symbol, {})
        retained[bucket["t"]] = dict(bucket)
        for timestamp in sorted(retained)[:-80]:
            retained.pop(timestamp, None)

    def _hold_continuity(self, symbol, minutes, reason):
        minutes = set(minutes)
        if not minutes:
            return
        if symbol not in self.candle_pending:
            self.candle_recovery["deferred_windows"] += 1
        pending = self.candle_pending.setdefault(symbol, {"minutes": set(), "since": self.now()})
        new_minutes = minutes - pending["minutes"]
        pending["minutes"].update(minutes)
        if new_minutes:
            self.journal_continuity("continuity_hold", symbol,
                start_t=min(new_minutes), end_t=max(new_minutes)+60000, count=len(new_minutes))
        self._revoke_candle_signals(symbol, reason)
        self.reason(symbol, reason)

    def _reconcile_minute(self, symbol, minute):
        """Prove four closed 15s bars against an exchange-confirmed 1m candle.

        Missing slots can ONLY be zero-volume carry-forward bars. No residual
        positive volume is allocated or guessed. Existing positive bars keep
        their actual OHLCV; live retained trades may replace a late-invalid bar.
        """
        if (minute.t % 60000 or minute.t+63000 > self.now()
                or not self._valid_candle(minute)):
            return False
        existing = {c.t: c for c in self.seconds.get(symbol, [])}
        raw = self.finalized_builders.get(symbol, {})
        previous = existing.get(minute.t-15000)
        if previous is None:
            previous = next((c for c in reversed(self.minutes.get(symbol, []))
                             if c.t == minute.t-60000), None)
        close = previous.c if previous is not None and self._valid_candle(previous) else None
        resolved = []
        for timestamp in range(minute.t, minute.t+60000, 15000):
            c = existing.get(timestamp)
            if timestamp in raw:
                c = Candle(**{k: raw[timestamp][k] for k in ("t", "o", "h", "l", "c", "v")})
            if c is None:
                if close is None:
                    return False
                c = Candle(timestamp, close, close, close, close, 0.0)
            if c.t != timestamp or not self._valid_candle(c):
                return False
            resolved.append(c)
            close = c.c
        combined = (resolved[0].o, max(c.h for c in resolved), min(c.l for c in resolved),
                    resolved[-1].c, math.fsum(c.v for c in resolved))
        expected = (minute.o, minute.h, minute.l, minute.c, minute.v)
        matches = all(self._same_number(a, b) for a, b in zip(combined, expected))
        if not matches:
            # Bybit klines in snapshot-1547 seed O/H/L with the previous
            # minute close; trade bars start at the first actual trade.
            # Compare that exact alternative only with a known adjacent 1m
            # candle. Never rewrite positive-volume 15s bars or relax V/C.
            prior_minute = next((c for c in reversed(self.minutes.get(symbol, []))
                                 if c.t == minute.t-60000), None)
            if prior_minute is not None and self._valid_candle(prior_minute):
                seed = prior_minute.c
                seeded = (seed, max(seed, combined[1]), min(seed, combined[2]),
                          combined[3], combined[4])
                matches = all(self._same_number(a, b) for a, b in zip(seeded, expected))
        if not matches:
            return False
        changed = [c for c in resolved if existing.get(c.t) != c]
        if changed:
            # Repaired past inputs must never leave an obsolete queued signal.
            self._revoke_candle_signals(symbol, "Свечи 15с уточнены по подтвержденной минуте")
            self.put(symbol, 15, changed)
            self.candle_recovery["zero_slots_recovered"] += sum(c.v == 0 and c.t not in existing for c in changed)
            self.candle_recovery["trade_bars_corrected"] += sum(c.v > 0 for c in changed)
            self.journal_continuity("minute_repaired", symbol, "minute_proof",
                start_t=minute.t, end_t=minute.t+60000, count=len(changed))
        return True

    def reconcile_candles(self, symbol, minutes=None):
        if symbol in self._reconciling:
            return
        self._reconciling.add(symbol)
        try:
            # Work is bounded by the in-memory 15s archive (five hours).
            tail = self.seconds.get(symbol, [])
            lower = max(self.now()-300*60000, tail[0].t//60000*60000 if tail else self.now()-120000)
            candidates = minutes if minutes is not None else self.minutes.get(symbol, [])
            for minute in sorted((c for c in candidates if c.t >= lower), key=lambda c: c.t):
                self._reconcile_minute(symbol, minute)
            pending = self.candle_pending.get(symbol)
            if pending is not None:
                confirmed = {c.t: c for c in self.minutes.get(symbol, [])}
                verified = all(t in confirmed and self._reconcile_minute(symbol, confirmed[t])
                               for t in sorted(pending["minutes"]))
                if verified:
                    self.candle_pending.pop(symbol, None)
                    self.candle_recovery["verified_windows"] += 1
                    self.journal_continuity("continuity_verified", symbol, "minute_proof",
                        start_t=min(pending["minutes"]), end_t=max(pending["minutes"])+60000,
                        count=len(pending["minutes"]))
                    self.reason(symbol, "Непрерывность 15с подтверждена минутным OHLCV; сброс не нужен")
                elif self.now() > max(max(pending["minutes"])+90000, pending["since"]+30000):
                    self.process_resets += 1
                    self.candle_recovery["unproved_windows_reset"] += 1
                    self.invalidate_streams([symbol], cause="proof_timeout")
                    self.reason(symbol, "Непрерывность 15с не доказана: безопасный прогрев заново")
        finally:
            self._reconciling.discard(symbol)

    def save_config(self):
        temp = self.config_path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.config, ensure_ascii=False, indent=2), encoding="utf-8")
        with suppress(OSError):
            temp.chmod(0o600)
        temp.replace(self.config_path)

    def event(self, message, level="info"):
        self.db.execute("INSERT INTO events(t,level,message) VALUES(?,?,?)",
                        (int(time.time()*1000), level, message))
        self.db.commit()
        logging.log(logging.WARNING if level == "error" else logging.INFO, message)

    def reason(self, symbol, message):
        self.reasons[symbol] = message
        self.reason_counts[message] += 1

    def revoke_pending(self, symbol, reason):
        """Cancel unsent candidates; never silently retry an in-flight send.

        Once HTTP is in flight a message cannot be unsent reliably. Mark that
        case explicitly after its result rather than claiming it was canceled.
        """
        rows = self.db.execute(
            "SELECT id,delivery FROM signals WHERE symbol=? AND delivery IN ('pending','sending')",
            (symbol,)).fetchall()
        for ident, state in rows:
            detail = "Исходные данные отозваны: " + reason
            if state == "pending":
                self.db.execute("UPDATE signals SET delivery='revoked',detail=? WHERE id=?",
                                (detail, ident))
            else:
                self.delivery_invalidated[ident] = detail
                self.db.execute("UPDATE signals SET detail=? WHERE id=?", (detail, ident))
        if rows:
            self.db.commit()

    def runtime_error(self, component, exc):
        self.runtime_errors += 1
        # Never expose exception values: they may contain URLs with credentials.
        if self.runtime_errors <= 5 or self.runtime_errors % 100 == 0:
            message = f"{component}: {type(exc).__name__}; обработка продолжена"
            try:
                self.event(message, "error")
            except Exception:
                logging.error(message)

    def now(self):
        return int(time.time()*1000 + (self.offset or 0))

    def synchronized(self):
        monotonic = time.monotonic()
        if self.clock_sample is not None:
            wall, sampled = self.clock_sample
            if abs((time.time()*1000-wall)-(monotonic-sampled)*1000) > 3000:
                return False
        return self.offset is not None and 0 <= monotonic-self.last_sync < 300

    async def get(self, path, **params):
        for attempt in range(3):
            async with self.rest_lock:
                await asyncio.sleep(max(0, self.next_rest-time.monotonic()))
                self.next_rest = time.monotonic()+0.22
            start = time.time()*1000
            started = time.monotonic()
            try:
                async with self.session.get(REST+path, params=params,
                                            timeout=aiohttp.ClientTimeout(total=20)) as response:
                    if response.status == 429:
                        await asyncio.sleep(2**(attempt+1))
                        continue
                    if response.status != 200:
                        raise RuntimeError(f"Bybit HTTP {response.status}; проверьте доступность биржи в вашем регионе")
                    result = await response.json()
                finished = time.monotonic()
                wall = time.time()*1000
                elapsed = (finished-started)*1000
                if result.get("retCode") == 10006:
                    await asyncio.sleep(2**(attempt+1))
                    continue
                if result.get("retCode") != 0:
                    raise RuntimeError(f'Bybit retCode={result.get("retCode")}')
                if elapsed < 2000 and abs((wall-start)-elapsed) < 1000 and result.get("time"):
                    measured = int(result["time"])-(start+elapsed/2)
                    clock_changed = self.offset is not None and abs(measured-self.offset) > 3000
                    self.offset = measured
                    self.last_sync = finished
                    self.clock_sample = (wall, finished)
                    if clock_changed:
                        # The restart boundary must use corrected exchange time.
                        self.invalidate_streams(cause="clock_changed")
                return result
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if attempt == 2:
                    raise RuntimeError("Нет соединения с публичным API Bybit") from None
                await asyncio.sleep(2**attempt)
        raise RuntimeError("Bybit ограничил частоту запросов")

    def invalidate_streams(self, symbols=None, cause="unspecified"):
        for symbol in symbols if symbols is not None else self.symbols:
            self.temporal_generation[symbol] += 1
            self.builders.pop(symbol, None)
            self.finalized_builders.pop(symbol, None)
            self.candle_pending.pop(symbol, None)
            self._revoke_candle_signals(symbol, "Поток 15с прерван: прежнее окно отозвано")
            self.allowed_from[symbol] = (self.now()//15000+1)*15000
            self.journal_continuity("stream_reset", symbol, cause,
                                    boundary=self.allowed_from[symbol])

    def put(self, symbol, tf, candles):
        if not candles:
            return
        if tf == 60:
            self.setup_cache.pop(symbol, None)
        self.db.executemany("INSERT OR REPLACE INTO candles VALUES(?,?,?,?,?,?,?,?)",
                            [(symbol, tf, c.t, c.o, c.h, c.l, c.c, c.v) for c in candles])
        target = self.minutes if tf == 60 else self.seconds
        limit = 4500 if tf == 60 else 1200
        merged = {c.t: c for c in target.get(symbol, [])}
        merged.update({c.t: c for c in candles})
        target[symbol] = sorted(merged.values(), key=lambda c: c.t)[-limit:]
        # Record only actual validated materialization, never OHLC close+grace.
        # One bounded index per cached symbol mirrors the two bounded raw tails.
        index = self.temporal_revisions.setdefault(symbol, ObservedRevisions(capacity=5700))
        retained = {(symbol, 60, c.t) for c in self.minutes.get(symbol, [])}
        retained.update((symbol, 15, c.t) for c in self.seconds.get(symbol, []))
        for key in list(index.rows):
            if key not in retained:
                index.rows.pop(key, None)
        try:
            at = time.monotonic_ns()
            for c in candles:
                if self._valid_candle(c):
                    index.observe(symbol, tf, c, usable_mono_ns=at)
                else:
                    # Invalid material must invalidate the old revision too;
                    # otherwise invalid->old-valid ABA could reuse old D.
                    index.rows.pop((symbol, tf, c.t), None)
        except TemporalUnknown:
            # Clock-domain uncertainty cannot certify the old cache.
            self.temporal_revisions.pop(symbol, None)
            self.temporal_generation[symbol] += 1
        if tf == 60:
            self.reconcile_candles(symbol, candles)

    async def fetch_klines(self, symbol, interval="1", pages=1, limit=None):
        out = []
        end = self.now()-3000
        step = int(interval)*60000
        for _ in range(pages):
            response = await self.get("/v5/market/kline", category="linear", symbol=symbol,
                                      interval=interval, end=end, limit=limit if limit is not None else (1000 if interval == "1" else 200))
            rows = response["result"]["list"]
            if not rows:
                break
            out.extend(Candle(int(r[0]), *map(float, r[1:6])) for r in rows
                       if int(r[0])+step <= self.now()-3000)
            end = min(int(r[0]) for r in rows)-1
        return sorted({c.t: c for c in out}.values(), key=lambda c: c.t)

    async def warm(self, symbol, repair=False):
        async with self.history_slots:
            lock = self.symbol_locks.setdefault(symbol, asyncio.Lock())
            async with lock:
                revision = self.history_pending.get(symbol)
                tracked = symbol in self.symbols
                try:
                    # A fresh WS tail does not prove the missed minutes were recovered.
                    # Use the full bounded history on repair too (up to 50 hours).
                    data = await self.fetch_klines(symbol, pages=3)
                    if tracked and symbol not in self.symbols:
                        return
                    if not data:
                        raise RuntimeError("Bybit не вернул закрытую минутную историю")
                    self.put(symbol, 60, data)
                    self.db.commit()
                    if not repair:
                        rows = self.db.execute("SELECT t,o,h,l,c,v FROM candles WHERE symbol=? AND tf=15 ORDER BY t DESC LIMIT 1200", (symbol,)).fetchall()
                        self.seconds[symbol] = sorted((Candle(*r) for r in rows), key=lambda c:c.t)
                        # Reloaded bytes have no revision availability provenance.
                        index = self.temporal_revisions.get(symbol)
                        if index is not None:
                            for key in list(index.rows):
                                if key[1] == 15:
                                    index.rows.pop(key, None)
                        self.temporal_generation[symbol] += 1
                        self.reconcile_candles(symbol)
                    self.ready.add(symbol)
                    if self.history_pending.get(symbol) is revision:
                        self.history_pending.pop(symbol, None)
                    self.setup_cache.pop(symbol, None)
                except Exception as exc:
                    if not tracked or symbol in self.symbols:
                        self.reasons[symbol] = "Ошибка загрузки истории"
                        self.event(f"{symbol}: {exc}", "error")
                finally:
                    if tracked and symbol not in self.symbols:
                        self.symbol_locks.pop(symbol, None)

    async def refresh_universe(self):
        instruments = {}
        cursor = ""
        while True:
            params = {"category": "linear", "limit": 1000, "status": "Trading"}
            if cursor:
                params["cursor"] = cursor
            response = await self.get("/v5/market/instruments-info", **params)
            for row in response["result"]["list"]:
                if (row.get("status") == "Trading" and row.get("contractType") == "LinearPerpetual"
                        and row.get("quoteCoin") == "USDT" and not row.get("isPreListing")):
                    instruments[row["symbol"]] = row
            cursor = response["result"].get("nextPageCursor", "")
            if not cursor:
                break
        response = await self.get("/v5/market/tickers", category="linear")
        tickers = {row["symbol"]: row for row in response["result"]["list"] if row["symbol"] in instruments}
        ranked = sorted(tickers, key=lambda s:float(tickers[s].get("turnover24h") or 0), reverse=True)[:100]
        if not ranked:
            raise RuntimeError("Bybit не вернул торгуемые USDT perpetual контракты")
        old = set(self.symbols)
        changed = set(ranked) != old
        self.symbols = ranked
        self.tickers = {s: tickers[s] for s in ranked}
        self.last_universe = self.now()
        if changed:
            removed = old-set(ranked)
            for symbol in removed:
                self.ready.discard(symbol)
                for mapping in (self.minutes, self.seconds, self.context, self.builders,
                                self.allowed_from, self.reasons, self.setup_cache,
                                self.history_pending, self.async_setup_cache, self.temporal_revisions):
                    mapping.pop(symbol, None)
                self.finalized_builders.pop(symbol, None)
                self.candle_pending.pop(symbol, None)
                lock = self.symbol_locks.get(symbol)
                if lock is not None and not lock.locked():
                    self.symbol_locks.pop(symbol, None)
            # Stable shard membership: ranking changes must not move retained symbols.
            # Lists are mutated in place because the live stream shares each list.
            for spec in self.stream_specs.values():
                spec["symbols"][:] = [s for s in spec["symbols"] if s in self.symbols]
            assigned = {s for spec in self.stream_specs.values() for s in spec["symbols"]}
            for symbol in ranked:
                if symbol in assigned:
                    continue
                index = next((i for i, spec in self.stream_specs.items()
                              if len(spec["symbols"]) < 20), None)
                if index is None:
                    index = max(self.stream_specs, default=-1)+1
                    spec = {"symbols": [], "changed": asyncio.Event()}
                    self.stream_specs[index] = spec
                    self.stream_tasks.append(asyncio.create_task(self.stream(index, spec["symbols"])))
                self.stream_specs[index]["symbols"].append(symbol)
                # Block stale archived 15s bars even while the new ACK is pending.
                self.invalidate_streams([symbol], cause="symbol_added")
                assigned.add(symbol)
            for spec in self.stream_specs.values():
                spec["changed"].set()
            self.event(f"Подписки обновляются без общего перезапуска: +{len(set(ranked)-old)}, -{len(removed)}")
        # Retry failed warmups even when the hourly top-100 membership is unchanged.
        await asyncio.gather(*(self.warm(s) for s in ranked if s not in old or s not in self.ready))
        self.boot = "Работает"
        self.event(f"Вселенная обновлена: {len(ranked)} USDT perpetual, рейтинг по обороту 24ч")

    async def ping(self, ws):
        while True:
            await asyncio.sleep(20)
            await ws.send_json({"op": "ping"})

    async def sync_subscriptions(self, ws, spec, shard, active, pending):
        """One writer serializes subscription changes; the reader resolves ACKs.

        A rejected/timed-out update closes only this socket. Its own symbols must
        then warm up again, but unrelated sockets remain completely untouched.
        """
        async def request(op, symbols):
            self.subscription_seq += 1
            request_id = str(self.subscription_seq)
            future = asyncio.get_running_loop().create_future()
            pending[request_id] = (op, future)
            try:
                await ws.send_json({"req_id": request_id, "op": op, "args":
                    [topic for s in sorted(symbols)
                     for topic in (f"publicTrade.{s}", f"kline.1.{s}")]})
                await asyncio.wait_for(future, timeout=SUBSCRIPTION_ACK_TIMEOUT)
            finally:
                pending.pop(request_id, None)

        try:
            while True:
                spec["changed"].clear()
                desired = set(spec["symbols"])
                removed = active-desired
                if removed:
                    await request("unsubscribe", removed)
                    active.difference_update(removed)
                # Re-read after an ACK: another universe update may have arrived.
                added = set(spec["symbols"])-active
                if added:
                    await request("subscribe", added)
                    active.update(added)
                    current = added & set(spec["symbols"])
                    for symbol in current:
                        self.history_pending[symbol] = object()
                    self.invalidate_streams(current, cause="subscription_confirmed")
                shard["connected"] = bool(active & set(spec["symbols"]))
                if active != set(spec["symbols"]):
                    continue
                await spec["changed"].wait()
        except asyncio.CancelledError:
            raise
        except Exception:
            self.event("Обновление подписки не подтверждено; переподключается только затронутый поток", "error")
            await ws.close()

    async def stream(self, index, symbols):
        spec = self.stream_specs.setdefault(index, {"symbols": symbols, "changed": asyncio.Event()})
        symbols = spec["symbols"]
        delay = 2
        while not self.stopping:
            ping_task = sync_task = None
            shard = {"connected": False, "last": 0, "symbols": symbols}
            self.shards[index] = shard
            self.invalidate_streams(symbols, cause="stream_connect")
            seen, order = set(), deque()
            active, pending = set(), {}
            try:
                async with self.session.ws_connect(STREAM, heartbeat=25, receive_timeout=45,
                                                    max_msg_size=16*1024*1024) as ws:
                    ping_task = asyncio.create_task(self.ping(ws))
                    sync_task = asyncio.create_task(self.sync_subscriptions(ws, spec, shard, active, pending))
                    async for message in ws:
                        if message.type != aiohttp.WSMsgType.TEXT:
                            if message.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED):
                                break
                            continue
                        received_at = self.now()
                        payload = json.loads(message.data)
                        shard["last"] = time.monotonic()
                        if payload.get("op") in ("subscribe", "unsubscribe"):
                            request = pending.get(str(payload.get("req_id", "")))
                            if request and request[0] == payload["op"] and not request[1].done():
                                if payload.get("success") is True:
                                    request[1].set_result(None)
                                    delay = 2
                                else:
                                    request[1].set_exception(RuntimeError("Bybit отклонил подписку"))
                            continue
                        topic = payload.get("topic", "")
                        symbol = topic.split(".")[-1]
                        # Old messages can still arrive after removal; never recreate
                        # retired-symbol memory or accept a not-yet-confirmed subscription.
                        if symbol not in active or symbol not in symbols:
                            continue
                        self.market_observations[symbol] = {"received_at": received_at,
                            "exchange_event_at": payload.get("ts"), "topic": topic,
                            "clock": "corrected_exchange_clock_estimate_utc_ms"}
                        if topic.startswith("publicTrade."):
                            for trade in payload.get("data", []):
                                if trade.get("s") != symbol:
                                    continue
                                key = (trade["s"], trade["i"])
                                if key in seen:
                                    continue
                                seen.add(key)
                                order.append(key)
                                if len(order) > 50000:
                                    seen.discard(order.popleft())
                                self.trade(trade)
                        elif topic.startswith("kline.1."):
                            for c in payload.get("data", []):
                                if c.get("confirm") is True:
                                    self.put(symbol, 60, [Candle(int(c["start"]),
                                        *[float(c[k]) for k in ("open", "high", "low", "close", "volume")])])
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.event(f"Поток {index+1} отключён ({type(exc).__name__}); переподключение через {delay}с", "error")
            finally:
                shard["connected"] = False
                self.invalidate_streams(symbols, cause="stream_disconnect")
                helpers = [t for t in (ping_task, sync_task) if t is not None]
                for task in helpers:
                    task.cancel()
                await asyncio.gather(*helpers, return_exceptions=True)
                for _, future in pending.values():
                    future.cancel()
            await asyncio.sleep(delay)
            delay = min(delay*2, 60)

    def trade(self, trade):
        symbol, timestamp = trade["s"], int(trade["T"])
        now = self.now()
        if timestamp > now+3000:
            self.invalidate_streams([symbol], cause="future_trade")
            self.reason(symbol, "Сделка из будущего: 15с прогревается заново")
            return
        bucket = timestamp//15000*15000
        if bucket < self.allowed_from.get(symbol, self.now()):
            return
        if bucket+18000 <= self.now():
            # A late print invalidates an already finalized candle. Never silently
            # amend a past entry; stop until a new contiguous live window forms.
            self.db.execute("DELETE FROM candles WHERE symbol=? AND tf=15 AND t=?", (symbol, bucket))
            self.seconds[symbol] = [c for c in self.seconds.get(symbol, []) if c.t != bucket]
            index = self.temporal_revisions.get(symbol)
            if index is not None:
                index.rows.pop((symbol, 15, bucket), None)
            self.temporal_generation[symbol] += 1
            self._revoke_candle_signals(symbol, "Поздняя сделка изменила закрытую свечу")
            retained = self.finalized_builders.get(symbol, {}).get(bucket)
            self.journal_continuity("late_trade", symbol,
                "late_retained" if retained is not None else "late_unretained",
                start_t=bucket, end_t=bucket+15000, count=1)
            if retained is not None:
                self._update_trade_bucket(retained, timestamp, float(trade["p"]), float(trade["v"]))
                self.trades_late += 1
                self._hold_continuity(symbol, {bucket//60000*60000},
                                      "Поздняя сделка: проверка закрытой свечи по минутному OHLCV")
                self.reconcile_candles(symbol)
                return
            self.allowed_from[symbol] = (self.now()//15000+1)*15000
            self.builders.pop(symbol, None)
            self.finalized_builders.pop(symbol, None)
            self.candle_pending.pop(symbol, None)
            self.journal_continuity("stream_reset", symbol, "late_unretained",
                                    boundary=self.allowed_from[symbol])
            self.trades_late += 1
            self.reason(symbol, "Поздняя сделка: 15с прогревается заново")
            return
        price, volume = float(trade["p"]), float(trade["v"])
        building = self.builders.setdefault(symbol, {})
        c = building.get(bucket)
        if c is None:
            building[bucket] = {"t": bucket, "o": price, "h": price, "l": price,
                                "c": price, "v": volume, "first": timestamp, "last": timestamp}
        else:
            self._update_trade_bucket(c, timestamp, price, volume)

    @staticmethod
    def _update_trade_bucket(c, timestamp, price, volume):
        c["h"], c["l"] = max(c["h"], price), min(c["l"], price)
        # Kahan summation prevents many small prints from exhausting the
        # existing strict minute-proof tolerance. Retained buckets keep the
        # compensation too; old/fixture buckets start with zero compensation.
        increment = volume-c.get("v_compensation", 0.0)
        total = c["v"]+increment
        c["v_compensation"] = (total-c["v"])-increment
        c["v"] = total
        if timestamp < c["first"]:
            c["o"], c["first"] = price, timestamp
        if timestamp >= c["last"]:
            c["c"], c["last"] = price, timestamp

    def current_setup(self, symbol):
        minutes = self.minutes.get(symbol, [])
        rules = self.config["rules"]
        bars = aggregate(minutes, 7, rules["anchor_7m"])
        key = (bars[-1].t if bars else 0, len(minutes), json.dumps(rules, sort_keys=True))
        cached = self.setup_cache.get(symbol)
        if cached and cached[0] == key:
            return cached[1], cached[2], bars
        setup, reason = setup_7m(bars, rules)
        self.setup_cache[symbol] = (key, setup, reason)
        return setup, reason, bars

    def capture_entry_context(self, symbol):
        """Called without await on the event loop; all calculations use this slice."""
        minutes = tuple(self.minutes.get(symbol, []))
        seconds = tuple(c for c in self.seconds.get(symbol, [])
                        if c.t >= self.allowed_from.get(symbol, 0))
        if not seconds:
            raise TemporalUnknown("missing_trigger")
        index = self.temporal_revisions.get(symbol)
        if index is None:
            raise TemporalUnknown("revision_unknown")
        D = time.monotonic_ns()
        if D < index.last_observed_ns:
            self.temporal_revisions.clear()
            raise TemporalUnknown("clock_regression")
        selected = index.select(symbol, minutes, seconds,
            trigger_close_ms=seconds[-1].t+15000, decision_mono_ns=D)
        return {"slice": selected, "raw_minutes": minutes, "raw_seconds": seconds,
                "boundary": self.allowed_from.get(symbol, 0),
                "generation": self.temporal_generation[symbol], "index": index,
                "rules": copy.deepcopy(self.config["rules"])}

    def entry_context_current(self, symbol, context):
        index = self.temporal_revisions.get(symbol)
        if index is not context["index"]:
            return False
        try:
            # Detect correction-away-and-back even when OHLC equality recurs.
            index.select(symbol, context["raw_minutes"], context["raw_seconds"],
                trigger_close_ms=context["slice"].trigger_close_ms,
                decision_mono_ns=context["slice"].decision_mono_ns)
        except TemporalUnknown:
            return False
        return (context["generation"] == self.temporal_generation[symbol]
                and context["boundary"] == self.allowed_from.get(symbol, 0)
                and context["rules"] == self.config["rules"]
                and context["raw_minutes"] == tuple(self.minutes.get(symbol, []))
                and context["raw_seconds"] == tuple(c for c in self.seconds.get(symbol, [])
                    if c.t >= self.allowed_from.get(symbol, 0)))

    def evaluate(self, symbol, analysis=None, entry_context=None):
        if not self.config["scan_enabled"] or symbol not in self.ready:
            self.reason(symbol, "Сканирование выключено" if not self.config["scan_enabled"]
                        else "Загрузка минутной истории")
            return
        if symbol in self.history_pending:
            self.reason(symbol, "Восстановление минутной истории после подключения")
            return
        if not self.synchronized():
            self.reason(symbol, "Синхронизация времени устарела: сигналы запрещены")
            return
        minutes = self.minutes.get(symbol, [])
        if not minutes or not 0 <= self.now()-(minutes[-1].t+60000) <= 90000:
            self.reason(symbol, "Минутная история отстаёт: сигналы запрещены")
            return
        # A manual 7m candidate is separate from a confirmed entry. Its own
        # history, clock and setup gates stay mandatory; no 15s gate applies.
        manual_setup, _, _ = self.current_setup(symbol)
        self.record_manual_candidate(symbol, manual_setup)
        if symbol in getattr(self, "candle_pending", {}):
            self.reason(symbol, "Проверка непрерывности 15с по минутным свечам")
            return
        try:
            if entry_context is None:
                entry_context = self.capture_entry_context(symbol)
                # Supplied analysis alone must never bypass the temporal gate.
                analysis = None
            if not self.entry_context_current(symbol, entry_context):
                raise TemporalUnknown("context_changed")
        except TemporalUnknown as exc:
            self.reason(symbol, "Временная доступность входных данных неизвестна: " + str(exc))
            return
        if analysis is None:
            _, analysis = self.calculate_snapshot(entry_context["slice"].minutes,
                entry_context["slice"].seconds, entry_context["rules"], None)
        setup, setup_reason, _, _ = analysis
        if symbol in getattr(self, "candle_pending", {}):
            self.reason(symbol, "Проверка непрерывности 15с по минутным свечам")
            return
        # A reconnect, clock jump, or sleep requires a wholly post-gap window.
        bars15 = [c for c in self.seconds.get(symbol, [])
                  if c.t >= self.allowed_from.get(symbol, 0)]
        if not bars15 or not 0 <= self.now()-(bars15[-1].t+15000) <= 20000:
            self.reason(symbol, "Ожидание свежей закрытой свечи 15с")
            return
        if setup is None:
            self.reason(symbol, setup_reason)
            return
        if analysis is None:
            result, reason = entry_15s(bars15, setup, self.config["rules"])
        else:
            _, _, result, reason = analysis
        self.reason(symbol, reason)
        if result:
            result["symbol"] = symbol
            result["detected_at"] = self.now()
            result["rules"] = copy.deepcopy(self.config["rules"])
            # Preserve EVERY baseline candidate for an unbiased later comparison.
            result["p3_eligible_at_detection"] = delivery_allowed(result.get("p3"), self.config["rules"].get("p3_strict", False))
            delivery = "pending" if self.config["telegram_enabled"] else "off"
            if not result["p3_eligible_at_detection"]:
                delivery = "p3_filtered"
            inputs = self.freeze_event(result, False, symbol, delivery, entry_context=entry_context)
            cursor = self.db.execute("INSERT OR IGNORE INTO signals(symbol,setup_id,t,payload,delivery) VALUES(?,?,?,?,?)",
                (symbol, result["setup_id"], result["time"], json.dumps(result, ensure_ascii=False), delivery))
            if cursor.rowcount:
                self.db.execute("INSERT INTO observation_inputs VALUES(?,?,?)", ("signals", cursor.lastrowid, json.dumps(inputs)))
            self.db.commit()
            if cursor.rowcount:
                self.event(f'{symbol}: {result["direction"].upper()}, подтверждённый пробой 15с')

    def record_manual_candidate(self, symbol, setup, timeframe=7):
        if (setup is None or not self.config["manual_candidates_enabled"]
                or timeframe not in self.config["manual_timeframes"]):
            return
        now = self.now()
        payload = {"kind": "manual_7m_candidate" if timeframe == 7 else "manual_timeframe_candidate",
                   "timeframe": timeframe, "timeframe_label": TF_LABELS[timeframe], "symbol": symbol,
                   "setup_id": setup["id"], "direction": setup["direction"],
                   "time": now, "setup": copy.deepcopy(setup),
                   "rules": copy.deepcopy(self.config["rules"]),
                   "entry_confirmed": False}
        # Freeze the reference price, not the wave-5 extreme: the label describes
        # the candidate's latest closed candle at detection, not an earlier touch.
        reference = (self.minutes.get(symbol, []) if timeframe == 7
                     else self.mtf_bars.get((symbol, timeframe), []))
        payload["mtf_reference_price"] = reference[-1].c if reference else None
        delivery = "pending" if self.config["telegram_enabled"] else "off"
        inputs = self.freeze_event(payload, True, symbol, delivery, timeframe)
        cursor = self.db.execute(
            "INSERT OR IGNORE INTO manual_candidates(symbol,setup_id,t,payload,delivery) VALUES(?,?,?,?,?)",
            (symbol, setup["id"], now, json.dumps(payload, ensure_ascii=False), delivery))
        if cursor.rowcount:
            self.db.execute("INSERT INTO observation_inputs VALUES(?,?,?)", ("manual_candidates", cursor.lastrowid, json.dumps(inputs)))
        self.db.commit()
        if cursor.rowcount:
            self.event(f'{symbol}: {setup["direction"].upper()}, кандидат {TF_LABELS[timeframe]} для ручной проверки; вход не подтверждён')

    @staticmethod
    def calculate_snapshot(minutes, bars15, rules, cached):
        """Pure computation: no SQLite, live state, network, or event-loop work."""
        bars = aggregate(minutes, 7, rules["anchor_7m"])
        key = (tuple(bars), json.dumps(rules, sort_keys=True))
        if cached is not None and cached[0] == key:
            setup, setup_reason = cached[1:]
        else:
            setup, setup_reason = setup_7m(bars, rules)
        result, entry_reason = entry_15s(bars15, setup, rules) if setup else (None, setup_reason)
        return (key, setup, setup_reason), (setup, setup_reason, result, entry_reason)

    async def evaluate_async(self, symbol, admission=None):
        observation_key = self.scan_observe("start", symbol)
        # Cheap guards stay on the event loop. Indicator calculations do not.
        if (not self.config["scan_enabled"] or symbol not in self.ready
                or symbol in self.history_pending
                or symbol in getattr(self, "candle_pending", {}) or not self.synchronized()):
            self.evaluate(symbol)
            self.scan_observe("guard_blocked", key=observation_key)
            return
        # Manual candidates have no 15s provenance requirement. Keep their
        # minute/clock/history gates independent of entry Contract A.
        latest_minutes = self.minutes.get(symbol, [])
        if latest_minutes and 0 <= self.now()-(latest_minutes[-1].t+60000) <= 90000:
            self.record_manual_candidate(symbol, self.current_setup(symbol)[0])
        try:
            if admission is not None:
                if admission.symbol != symbol or admission.context is None:
                    raise TemporalUnknown("admission_unknown")
                entry_context = admission.context
                if not self.entry_context_current(symbol, entry_context):
                    raise TemporalUnknown("admission_superseded_before_compute")
            else:
                entry_context = self.capture_entry_context(symbol)
        except TemporalUnknown as exc:
            self.reason(symbol, "Временная доступность входных данных неизвестна: " + str(exc))
            self.scan_observe("guard_blocked", key=observation_key)
            return
        minutes = list(entry_context["slice"].minutes)
        bars15 = list(entry_context["slice"].seconds)
        boundary = entry_context["boundary"]
        now = self.now()
        if (not minutes or not bars15
                or not 0 <= now-(minutes[-1].t+60000) <= 90000
                or not 0 <= now-(bars15[-1].t+15000) <= 20000):
            self.scan_observe("guard_blocked", key=observation_key)
            return
        rules = entry_context["rules"]
        cached, analysis = await asyncio.to_thread(self.calculate_snapshot, minutes, bars15, rules,
                                                   self.async_setup_cache.get(symbol))
        self.scan_observe("computed", key=observation_key, positive=analysis[2] is not None)
        # Reconnects, repairs, rule changes and newer closed bars invalidate work
        # in flight. Never persist a signal calculated against a stale snapshot.
        current_minutes = self.minutes.get(symbol, [])
        current_seconds = [c for c in self.seconds.get(symbol, [])
                           if c.t >= self.allowed_from.get(symbol, 0)]
        if (symbol not in self.symbols or self.allowed_from.get(symbol, 0) != boundary
                or not self.entry_context_current(symbol, entry_context)):
            reasons = [name for name, changed in (
                ("symbol_removed", symbol not in self.symbols),
                ("stream_generation", self.allowed_from.get(symbol, 0) != boundary),
                ("rules_change", self.config["rules"] != rules),
                ("minute_update", current_minutes != minutes),
                ("newer_seconds_or_repair", current_seconds != bars15)) if changed]
            self.scan_observe("discarded_after_compute", key=observation_key, reasons=reasons)
            self.reason(symbol, "Данные обновились во время расчёта: назначен повторный проход")
            if symbol in self.symbols and self.config["scan_enabled"]:
                self.queue_symbol(symbol)
            return
        self.async_setup_cache[symbol] = cached
        self.evaluate(symbol, analysis, entry_context=entry_context)
        self.scan_observe("accepted_current", key=observation_key)

    def queue_symbol(self, symbol):
        self.scan_observe("schedule", symbol)
        try:
            context = self.capture_entry_context(symbol)
        except TemporalUnknown:
            context = None
        ticket = Admission.capture(symbol, context, self.temporal_generation[symbol])
        outcome = self.scan_queue.admit(ticket)
        self.scan_admission_counts[outcome] += 1
        if outcome != "overload_rejected":
            self.scan_queued.add(symbol)
        return outcome

    async def scan_worker(self):
        while True:
            self.worker_heartbeat = time.monotonic()
            try:
                admission = await asyncio.wait_for(self.scan_queue.get(), timeout=1)
                symbol = admission.symbol
            except asyncio.TimeoutError:
                continue
            self.scan_queued.discard(symbol)
            try:
                if symbol in self.symbols:
                    await self.evaluate_async(symbol, admission=admission)
            except asyncio.CancelledError:
                self.scan_observe("cancelled", symbol)
                raise
            except Exception as exc:
                self.scan_observe("error", symbol)
                self.reason(symbol, "Ошибка расчёта: см. журнал диагностики")
                self.runtime_error(f"Расчёт {symbol}", exc)
            finally:
                self.scan_queue.task_done()
                self.worker_heartbeat = time.monotonic()

    async def finalizer(self):
        previous = time.monotonic()
        previous_now = self.now()
        last_bucket = 0
        while True:
            await asyncio.sleep(1)
            current = time.monotonic()
            self.finalizer_heartbeat = current
            try:
                if current-previous > 6:
                    now = self.now()
                    if current-previous > 120 or not 0 <= now-previous_now <= 123000:
                        self.process_resets += 1
                        self.invalidate_streams(cause="process_pause")
                        self.event("Длительная пауза процесса: неполные 15с свечи отброшены", "error")
                    else:
                        affected = set(range(previous_now//60000*60000, now//60000*60000+1, 60000))
                        for symbol in self.symbols:
                            self._hold_continuity(symbol, affected,
                                "Пауза процесса: проверка непрерывности 15с по минутному OHLCV")
                previous = current
                previous_now = self.now()
                if not self.synchronized():
                    self.invalidate_streams(cause="clock_unsynchronized")
                    self.db.commit()
                    continue
                now = self.now()
                for symbol, building in list(self.builders.items()):
                    try:
                        closed = []
                        for timestamp in sorted(list(building)):
                            if timestamp+18000 <= now:
                                c = building.pop(timestamp)
                                self._retain_bucket(symbol, c)
                                closed.append(Candle(**{k:c[k] for k in ("t","o","h","l","c","v")}))
                        self.put(symbol, 15, closed)
                    except Exception as exc:
                        self.invalidate_streams([symbol], cause="finalizer_error")
                        self.reason(symbol, "Ошибка обработки 15с: поток прогревается заново")
                        self.runtime_error(f"Свечи {symbol}", exc)
                for symbol in set(self.builders) | set(self.candle_pending) | self.ready:
                    self.reconcile_candles(symbol, self.minutes.get(symbol, [])[-4:])
                self.db.commit()
                bucket = (now-3000)//15000
                if bucket != last_bucket:
                    last_bucket = bucket
                    for shard in self.shards.values():
                        if shard["connected"] and current-shard["last"] < 30:
                            for symbol in shard["symbols"]:
                                self.queue_symbol(symbol)
                    self.last_scan = now
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                previous = current
                self.invalidate_streams(cause="finalizer_error")
                self.runtime_error("Цикл закрытия свечей", exc)

    async def maintenance(self):
        failures = 0
        last_repair = 0
        last_cleanup = 0
        while True:
            try:
                if not self.symbols or self.now()-self.last_universe > 3600000:
                    self.boot = "Загрузка топ-100 и минутной истории…"
                    await self.refresh_universe()
                elif time.monotonic()-last_repair > 60:
                    last_repair = time.monotonic()
                    # Repair only missing / stale minute tails; websocket confirm is primary.
                    stale = [s for s in self.symbols if s in self.history_pending
                             or s not in self.ready or not self.minutes.get(s)
                             or self.now()-self.minutes[s][-1].t > 180000]
                    if stale:
                        await asyncio.gather(*(self.warm(s, repair=True) for s in stale))
                    await self.get("/v5/market/tickers", category="linear")
                if time.monotonic()-last_cleanup > 3600:
                    last_cleanup = time.monotonic()
                    self.db.execute("DELETE FROM candles WHERE tf=15 AND t<?", (self.now()-7*86400000,))
                    self.db.execute("DELETE FROM candles WHERE tf=60 AND t<?", (self.now()-30*86400000,))
                    self.db.execute("DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT 2000)")
                    self.db.commit()
                failures = 0
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.boot = str(exc)
                if failures == 0:
                    self.event(str(exc), "error")
                failures += 1
            await asyncio.sleep(min(5*2**min(failures, 4), 60))

    async def telegram(self, text):
        token, chat = self.config["telegram_token"], self.config["telegram_chat_id"]
        observation = TELEGRAM_OBSERVATION.get()
        def observed(**values):
            if observation is not None:
                observation.update(values)
        if not token or not chat:
            observed(outcome="local_configuration_error", request_started_at=None, response_observed_at=None)
            return "failed", "Укажите bot token и chat_id в настройках", 0
        request_mono = None
        try:
            proxy = self.config.get("telegram_proxy", "")
            proxy_args = {}
            if proxy:
                url = URL(proxy)
                proxy_args["proxy"] = str(url.with_user(None))
                if url.user is not None:
                    proxy_args["proxy_auth"] = aiohttp.BasicAuth(url.user, url.password or "")
            request_mono = time.monotonic_ns()
            observed(request_started_at=self.now(), request_start_semantics="session.post_invocation_not_proven_socket_write")
            async with self.session.post(f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id":chat, "text":text, "disable_web_page_preview":True},
                timeout=aiohttp.ClientTimeout(total=15), **proxy_args) as response:
                body = await response.json(content_type=None)
                observed(response_observed_at=self.now(), request_duration_ms=(time.monotonic_ns()-request_mono)/1e6,
                         http_status=response.status, api_error_code=body.get("error_code") if type(body.get("error_code")) is int else None)
                if body.get("ok"):
                    observed(outcome="api_accepted", telegram_ack_at=self.now())
                    return "sent", "Принято Telegram API; доставка и прочтение неизвестны", 0
                if body.get("error_code") == 429:
                    observed(outcome="rate_limited")
                    return "pending", "Telegram ограничил частоту", retry_delay(body.get("parameters", {}).get("retry_after", 10))
                observed(outcome="api_rejected")
                return "failed", f'Telegram отклонил сообщение: код {body.get("error_code", response.status)}', 0
        except Exception as exc:
            if request_mono is not None:
                observed(request_duration_ms=(time.monotonic_ns()-request_mono)/1e6, request_duration_censored=True)
            observed(outcome="timeout_unknown" if isinstance(exc, TimeoutError) else "transport_unknown")
            # Do not log exceptions: aiohttp errors may contain bot token in URL.
            return "unknown", "Нет подтверждения Telegram; автоматический повтор отключён, чтобы не дублировать", 0

    async def enrich_notification_liquidity(self, data, table, ident):
        if "mtf_liquidity" in data:
            return
        started = time.monotonic_ns()
        self.observe(table, ident, "enrichment_started")
        try:
            return await self._enrich_notification_liquidity(data, table, ident)
        finally:
            self.observe(table, ident, "enrichment_finished", duration_ms=(time.monotonic_ns()-started)/1e6,
                         status=data.get("mtf_liquidity", {}).get("status", "unknown"))

    async def _enrich_notification_liquidity(self, data, table, ident):
        """Informational only. No signal, setup, entry or delivery filter changes.

        Fetch only for queued notifications, independently of enabled candidate
        timeframes. Evaluate at the saved detection time and never use open bars.
        A bounded failure produces an explicit unavailable label, not a false hit.
        """
        if table not in ("signals", "manual_candidates"):
            raise ValueError("notification table")
        if "mtf_liquidity" in data:
            return
        candidate = table == "manual_candidates"
        as_of = data.get("detected_at", data["time"])
        price = data.get("mtf_reference_price") if candidate else data.get("entry")
        symbol = data["symbol"]
        recent1 = [c for c in self.minutes.get(symbol, []) if c.t + 60000 <= as_of]
        recent15 = [c for c in self.seconds.get(symbol, []) if c.t + 15000 <= as_of]
        recent = recent1 + recent15
        recent_sources = ([{"source": "minutes_cache", "duration_ms": 60000}] * len(recent1)
                          + [{"source": "seconds_cache", "duration_ms": 15000}] * len(recent15))
        acquisition = {}
        partial_histories = {}

        async def history(tf):
            step = tf * 60000
            expected = ((as_of - CLOSE_GRACE_MS) // step - 1) * step
            candidates = (self.liquidity_history.get((symbol, tf), []),
                          self.mtf_bars.get((symbol, tf), []))
            for source, bars in zip(("liquidity_history_cache", "native_candidate_cache"), candidates):
                closed = [c for c in bars if c.t + step <= as_of - CLOSE_GRACE_MS]
                if len(closed) >= 50 and closed[-1].t == expected:
                    acquisition[str(tf)] = {"source": source, "observed_at": self.now()}
                    partial_histories[tf] = closed
                    return closed
            if self.session is None:
                acquisition[str(tf)] = {"source": "no_session", "observed_at": self.now()}
                partial_histories[tf] = []
                return []
            acquisition[str(tf)] = {"source": "fetch_started", "observed_at": self.now()}
            bars = await self.fetch_klines(symbol, interval=str(tf), limit=600)
            acquisition[str(tf)] = {"source": "fetch_returned", "observed_at": self.now()}
            partial_histories[tf] = bars
            self.liquidity_history[(symbol, tf)] = bars
            # Bound memory to the current universe, while keeping enabled/native
            # candidate caches completely independent from liquidity diagnostics.
            for key in list(self.liquidity_history):
                if key[0] not in self.symbols:
                    self.liquidity_history.pop(key, None)
            return bars

        snapshot = None
        outcome = "calculated"
        try:
            async with asyncio.timeout(8):
                bars60, bars240 = await asyncio.gather(history(60), history(240))
            arguments = ({60: bars60, 240: bars240}, price, data["direction"], as_of, recent)
            try:
                snapshot = mtf_snapshot.capture(*arguments, reference=data.get("mtf_reference"),
                    acquisition=acquisition, recent_sources=recent_sources, captured_at=self.now())
            except Exception:
                # Recording must not turn a computable annotation into failure.
                # No exception text: malformed objects can carry sensitive data.
                outcome = "calculated_inputs_not_captured"
            info = await asyncio.to_thread(analyze_liquidity,
                *(mtf_snapshot.call_arguments(snapshot) if snapshot is not None else arguments))
        except Exception as exc:
            # Exception strings may contain credentials/URLs: store only category.
            outcome = "operational_timeout" if isinstance(exc, TimeoutError) else "operational_error"
            info = {"status": "unavailable", "matches": [], "price": price,
                    "as_of": as_of, "reason": "История 1ч/4ч недоступна или проверка превысила 8с"}
        updated = copy.deepcopy(data)
        updated["mtf_liquidity"] = info
        updated.setdefault("assessment_provenance", {})["mtf_liquidity"] = {
            "version": "mtf-liquidity-closed-native-info-v1", "basis": "experimental_information_not_filter",
            "temporal_scope": "post_decision_information_not_contract_A",
            "code_hash": self.implementation_hash, "evaluated_at": self.now()}
        partial = None
        if outcome != "calculated":
            partial = {"acquisition": acquisition, "completed_native_timeframes": sorted(partial_histories),
                       "note": "partial_fetch_observations_not_formula_replay"}
        try:
            evidence = mtf_snapshot.assessment(snapshot, info, outcome, completed_at=self.now(), partial=partial)
            updated = mtf_snapshot.persist(self.db, table, ident, updated, evidence)
            self.db.commit()
        except Exception:
            # Evidence-only storage failure must not become a new delivery gate.
            # Roll back its entire transaction, then use the prior small result
            # write path with an explicit NO-evidence marker. A global DB failure
            # may still fail this pre-existing write; never pretend persistence.
            self.db.rollback()
            updated["mtf_assessment"] = {"schema": mtf_snapshot.SCHEMA,
                "assessment_sha256": None, "input_sha256": None, "outcome": outcome,
                "capture": "not_stored_observation_failure"}
            self.db.execute(f"UPDATE {table} SET payload=? WHERE id=?",
                            (json.dumps(updated, ensure_ascii=False), ident))
            self.db.commit()
        data.clear()
        data.update(updated)

    @staticmethod
    def manual_candidate_text(data):
        if data.get("timeframe", 7) != 7:
            return ManualTimeframes.timeframe_candidate_text(data)
        setup = data["setup"]
        zone = setup["zone"]
        stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(data["time"]/1000))
        return (f'BYBIT · {data["symbol"]} · {data["direction"].upper()}\n'
                f'КАНДИДАТ 7м — ДЛЯ РУЧНОЙ ПРОВЕРКИ\n'
                f'Обнаружен: {stamp}\n'
                f'Все условия сетапа 7м пройдены: 5 волн, CCI-дивергенция, историческая зона, допустимый возраст.\n'
                f'Зона: {zone["low"]:.10g} — {zone["high"]:.10g}; допуск ±{zone["tolerance"]:.6g}\n'
                f'{format_liquidity(data.get("mtf_liquidity"), candidate=True)}'
                f'Подтверждение входа на 15с НЕ требуется для этого уведомления и им НЕ удостоверяется.\n'
                f'Пятиволновку и пробой 15с проверьте вручную. Это НЕ готовый сигнал входа.\n'
                f'Стоп, цель и R/R входа не рассчитаны. Строгий P3 к кандидатам не применяется.\n'
                f'Исследовательское уведомление, не торговая рекомендация.\n'
                f'https://www.bybit.com/trade/usdt/{data["symbol"]}')

    async def notify_manual_candidate(self):
        row = self.db.execute("SELECT id,t,payload FROM manual_candidates WHERE delivery='pending' ORDER BY id LIMIT 1").fetchone()
        if row is None:
            return
        ident, timestamp, payload = row
        data = json.loads(payload)
        symbol = data["symbol"]
        if data.get("timeframe", 7) != 7:
            await self.notify_timeframe_candidate(ident, timestamp, data)
            return
        state, detail = "expired", "Уведомление отключено или кандидат старше 90с"
        active = (self.config["scan_enabled"] and self.config["telegram_enabled"]
                  and self.config["manual_candidates_enabled"] and 7 in self.config["manual_timeframes"]
                  and 0 <= self.now()-timestamp <= 90000)
        if active:
            minutes = self.minutes.get(symbol, [])
            active = (symbol in self.symbols and symbol in self.ready
                      and symbol not in self.history_pending and self.synchronized()
                      and bool(minutes) and 0 <= self.now()-(minutes[-1].t+60000) <= 90000
                      and self.config["rules"] == data["rules"])
            setup = self.current_setup(symbol)[0] if active else None
            active = setup is not None and setup["id"] == data["setup_id"]
            state, detail = "revoked", "Сетап 7м или его исходные данные больше не актуальны"
        if not active:
            self.db.execute("UPDATE manual_candidates SET delivery=?,detail=? WHERE id=?", (state, detail, ident))
            self.db.commit()
            return
        await self.enrich_notification_liquidity(data, "manual_candidates", ident)
        row_state = self.db.execute("SELECT delivery FROM manual_candidates WHERE id=?", (ident,)).fetchone()
        if not row_state or row_state[0] != "pending":
            return
        # The additional history request is asynchronous: re-run the original
        # validity checks before delivery if anything changed while waiting.
        minutes = self.minutes.get(symbol, [])
        still_active = (self.config["scan_enabled"] and self.config["telegram_enabled"]
                        and self.config["manual_candidates_enabled"]
                        and 7 in self.config["manual_timeframes"]
                        and 0 <= self.now()-timestamp <= 90000
                        and symbol in self.symbols and symbol in self.ready
                        and symbol not in self.history_pending and self.synchronized()
                        and bool(minutes) and 0 <= self.now()-(minutes[-1].t+60000) <= 90000
                        and self.config["rules"] == data["rules"])
        current = self.current_setup(symbol)[0] if still_active else None
        if current is None or current["id"] != data["setup_id"]:
            self.db.execute("UPDATE manual_candidates SET delivery='revoked',detail=? WHERE id=?",
                            ("Кандидат изменился во время проверки MTF-ликвидности", ident))
            self.db.commit()
            return
        self.db.execute("UPDATE manual_candidates SET delivery='sending' WHERE id=?", (ident,))
        self.db.commit()
        state, detail, retry = await self.observed_telegram(data, "manual_candidates", ident, self.manual_candidate_text(data))
        # A settings change or history repair can occur during the request.
        minutes = self.minutes.get(symbol, [])
        valid = (self.config["scan_enabled"] and self.config["manual_candidates_enabled"]
                 and 7 in self.config["manual_timeframes"]
                 and self.config["telegram_enabled"] and symbol in self.symbols
                 and symbol in self.ready and symbol not in self.history_pending
                 and self.synchronized() and bool(minutes)
                 and 0 <= self.now()-(minutes[-1].t+60000) <= 90000
                 and self.config["rules"] == data["rules"])
        current = self.current_setup(symbol)[0] if valid else None
        if not current or current["id"] != data["setup_id"]:
            state = "sent_revoked" if state == "sent" else "unknown_revoked" if state == "unknown" else "revoked"
            detail = "Сетап изменился во время отправки; " + detail
        self.db.execute("UPDATE manual_candidates SET delivery=?,detail=? WHERE id=?", (state, detail, ident))
        self.db.commit()
        if state in ("failed", "unknown"):
            self.event(detail, "error")
        await asyncio.sleep(max(TELEGRAM_SEND_INTERVAL, retry))

    def baseline_delivery_gate(self, ident, data):
        """Synchronous local snapshot; durable decisions are not telemetry."""
        symbol = data.get("symbol")
        source = data.get("delivery_source") or {}
        guards = []
        invalid = False
        if not source.get("event_uid"):
            guards.append("legacy_source_unknown")
        elif source.get("run_id") != self.run_id or source.get("boundary") != self.allowed_from.get(symbol, 0):
            invalid = True
        if symbol not in self.symbols: invalid = True
        if not self.config["scan_enabled"]: guards.append("scan_disabled")
        if symbol not in self.ready: guards.append("not_ready")
        if symbol in self.history_pending or symbol in self.candle_pending: guards.append("history_pending")
        if not self.synchronized(): guards.append("clock_unknown")
        now = self.now()
        minutes = self.minutes.get(symbol, [])
        if not minutes or not 0 <= now-(minutes[-1].t+60000) <= 90000: guards.append("minute_stale")
        bars = [c.json() for c in self.seconds.get(symbol, [])]
        decision = stale_check(data, now=now, closed=bars,
            partial=list(self.builders.get(symbol, {}).values()), guards=guards)
        if invalid:
            decision.update(status="REVOKED_SOURCE_INVALID", reasons=decision["reasons"]+["source_generation_changed"])
        decision["source"] = source
        uid = source.get("event_uid") or "legacy-signal-"+str(ident)
        previous = self.db.execute("SELECT decision,terminal FROM delivery_safety WHERE signal_id=?", (ident,)).fetchone()
        if previous and previous[1]: return json.loads(previous[0])
        terminal = decision["status"].startswith("REVOKED_") or decision["status"] in ("BOTH_TOUCHED_ORDER_UNKNOWN","EXPIRED")
        self.db.execute("INSERT INTO delivery_safety(event_uid,signal_id,decision,terminal) VALUES(?,?,?,?) ON CONFLICT(signal_id) DO UPDATE SET decision=excluded.decision,terminal=excluded.terminal", (uid,ident,json.dumps(decision),int(terminal)))
        if terminal:
            self.db.execute("UPDATE signals SET delivery=?,detail=? WHERE id=? AND delivery='pending'", ("expired" if decision["status"]=="EXPIRED" else "revoked",decision["status"],ident))
        self.db.commit()
        return decision

    async def baseline_gate_ready(self, ident, data):
        decision = self.baseline_delivery_gate(ident, data)
        if decision["status"] == "HELD_UNKNOWN":
            await asyncio.sleep(1)  # preserve FIFO without a pending-head busy loop
        return decision["status"] == "ELIGIBLE_OBSERVED_PREFIX"

    async def notifier(self):
        while True:
            # Yield even while dropping expired rows, but do not add a second
            # mandatory one-second delay before every ready message.
            await asyncio.sleep(0)
            await self.notify_manual_candidate()
            row = self.db.execute("SELECT id,t,payload FROM signals WHERE delivery='pending' ORDER BY id LIMIT 1").fetchone()
            if row is None:
                # Several native TFs can close together: don't add one second
                # per candidate and expire a healthy 400-row delivery queue.
                if self.db.execute("SELECT 1 FROM manual_candidates WHERE delivery='pending' LIMIT 1").fetchone():
                    continue
                await asyncio.sleep(1)
                continue
            ident, timestamp, payload = row
            if not self.config["telegram_enabled"] or self.now()-timestamp > 90000:
                self.db.execute("UPDATE signals SET delivery='expired',detail='Отправка отключена или сигнал старше 90с' WHERE id=?", (ident,))
                self.db.commit()
                continue
            data = json.loads(payload)
            # A newly enabled strict switch also protects already queued delivery.
            if not delivery_allowed(data.get("p3"), self.config["rules"].get("p3_strict", False)):
                self.db.execute("UPDATE signals SET delivery='p3_filtered',detail='Строгий P3: подтверждения нет' WHERE id=?", (ident,))
                self.db.commit()
                continue
            if not await self.baseline_gate_ready(ident, data):
                continue
            await self.enrich_notification_liquidity(data, "signals", ident)
            row_state = self.db.execute("SELECT delivery FROM signals WHERE id=?", (ident,)).fetchone()
            if not row_state or row_state[0] != "pending":
                continue
            if (not self.config["telegram_enabled"] or not self.config["scan_enabled"]
                    or self.now()-timestamp > 90000):
                self.db.execute("UPDATE signals SET delivery='expired',detail='Отправка отключена или сигнал старше 90с' WHERE id=?", (ident,))
                self.db.commit()
                continue
            if not delivery_allowed(data.get("p3"), self.config["rules"].get("p3_strict", False)):
                self.db.execute("UPDATE signals SET delivery='p3_filtered' WHERE id=?", (ident,))
                self.db.commit()
                continue
            zone = data["zone"]
            p3 = data.get("p3") or unavailable()
            text = (f'BYBIT · {data["symbol"]} · {data["direction"].upper()}\n'
                f'baseline_code_entry · кодовый триггер, не авторская сделка/исполнение\n'
                f'Entry — прошлый close, не исполнимая цена. API ACK ≠ получение человеком.\n'
                f'OBSERVED_PREFIX: проверен закрытый префикс; открытый хвост неизвестен.\n'
                f'Закрытие 15с: {time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(timestamp/1000))}\n'
                f'CCI-дивергенция 7м + 5 волн + историческая зона + пробой 15с\n'
                f'Зона: {zone["low"]:.10g} — {zone["high"]:.10g}; допуск ±{zone["tolerance"]:.6g}\n'
                f'{format_liquidity(data.get("mtf_liquidity"))}'
                f'Цена подтверждения: {data["entry"]:.10g}\n'
                f'Расчётный стоп: {data["stop"]:.10g}; цель волны 4: {data["target"]:.10g}\n'
                f'R/R до комиссий: {data["rr"]:.2f}\n'
                f'{p3["label"]} · экспериментальная оценка: {p3["reason"]}\n'
                f'Авторские правила P3 не верифицированы.\n'
                f'Это формализация, не точная копия авторских скриптов.\n'
                f'https://www.bybit.com/trade/usdt/{data["symbol"]}')
            # Final snapshot AFTER message preparation, with no await before invocation.
            decision = self.baseline_delivery_gate(ident, data)
            if decision["status"] != "ELIGIBLE_OBSERVED_PREFIX":
                if decision["status"] == "HELD_UNKNOWN": await asyncio.sleep(1)
                continue
            attempt_id = secrets.token_hex(16)
            with self.db:
                claim = self.db.execute("UPDATE signals SET delivery='sending' WHERE id=? AND delivery='pending'", (ident,))
                if claim.rowcount != 1: continue
                self.db.execute("INSERT INTO delivery_attempts(attempt_id,event_uid,checked_at,snapshot,invoked_at) VALUES(?,?,?,?,?)", (attempt_id,data["delivery_source"]["event_uid"],decision["checked_at"],json.dumps(decision),self.now()))
            try:
                self.scan_observe("actionability", data=data)
            except Exception:
                pass  # optional diagnostics cannot interrupt the claimed attempt
            state, detail, retry = await self.observed_telegram(data, "signals", ident, text)
            with self.db:
                self.db.execute("UPDATE delivery_attempts SET outcome=?,detail=? WHERE attempt_id=?", (state,detail,attempt_id))
            after = self.baseline_delivery_gate(ident, data)
            invalidated = self.delivery_invalidated.pop(ident, None)
            if after["status"].startswith("REVOKED_") or after["status"] == "BOTH_TOUCHED_ORDER_UNKNOWN":
                invalidated = invalidated or "invalidated_during_attempt: "+after["status"]
            if invalidated:
                state = "sent_revoked" if state == "sent" else "unknown_revoked" if state == "unknown" else "revoked"
                detail = invalidated + "; запрос уже выполнялся, результат: " + detail
            self.db.execute("UPDATE signals SET delivery=?,detail=? WHERE id=?", (state, detail, ident))
            self.db.commit()
            if state in ("failed", "unknown"):
                self.event(detail, "error")
            # Honor Telegram retry_after in full; local pacing does not override
            # the service's limits and does not guarantee actual throughput.
            await asyncio.sleep(max(TELEGRAM_SEND_INTERVAL, retry))

    async def start(self):
        self.session = aiohttp.ClientSession(headers={"User-Agent": "LocalBybitResearchScanner/"+VERSION},
                                            connector=aiohttp.TCPConnector(limit=15), trust_env=True)
        self.finalizer_heartbeat = self.worker_heartbeat = time.monotonic()
        self.finalizer_task = asyncio.create_task(self.finalizer(), name="finalizer")
        self.scan_worker_task = asyncio.create_task(self.scan_worker(), name="scan-worker")
        self.tasks = [asyncio.create_task(self.maintenance()), self.finalizer_task,
                      self.scan_worker_task, asyncio.create_task(self.notifier()),
                      asyncio.create_task(self.timeframe_scanner(), name="manual-timeframes")]

    async def close(self):
        self.stopping = True
        for task in self.tasks+self.stream_tasks:
            task.cancel()
        await asyncio.gather(*(self.tasks+self.stream_tasks), return_exceptions=True)
        if self.session:
            await self.session.close()
        self.db.commit()
        self.db.close()

    def status(self):
        now = self.now()
        mono = time.monotonic()
        finalizer_ok = (self.finalizer_task is not None and not self.finalizer_task.done()
                        and mono-self.finalizer_heartbeat < 10)
        worker_ok = (self.scan_worker_task is not None and not self.scan_worker_task.done()
                     and (not self.scan_queue.qsize() or mono-self.worker_heartbeat < 120))
        boot = self.boot
        if self.finalizer_task is not None and not (finalizer_ok and worker_ok):
            boot = "Ошибка обработки: проверьте техническую диагностику"
        rows = []
        for rank, symbol in enumerate(self.symbols, 1):
            bars = self.seconds.get(symbol, [])
            minutes = self.minutes.get(symbol, [])
            rows.append({"symbol":symbol, "rank":rank,
                "turnover":float(self.tickers[symbol].get("turnover24h") or 0),
                "price":bars[-1].c if bars else (minutes[-1].c if minutes else None),
                "bars15":len(bars), "last15":bars[-1].t+15000 if bars else None,
                "last1m":minutes[-1].t+60000 if minutes else None,
                "ready":symbol in self.ready,
                "reason":self.reasons.get(symbol, "Загрузка истории / ожидание 15с")})
        signals = self.records("signals", 100)
        candidates = self.records("manual_candidates", 100)
        events = [{"t":r[0], "level":r[1], "message":r[2]} for r in self.db.execute("SELECT t,level,message FROM events ORDER BY id DESC LIMIT 30")]
        return {"now":now, "boot":boot, "scan_enabled":self.config["scan_enabled"],
                "p3_strict":self.config["rules"].get("p3_strict", False),
                "clock_ok":self.synchronized(), "offset_ms":self.offset, "last_scan":self.last_scan,
                "last_universe":self.last_universe, "ready":len(set(self.symbols)&self.ready),
                "streams":sum(bool(s["connected"]) for s in self.shards.values()),
                "stream_total":len(self.shards), "symbols":rows, "signals":signals, "manual_candidates":candidates, "manual_timeframe_status":self.timeframe_status(), "events":events,
                "version":VERSION, "diagnostics":{
                    "reason_counts":dict(self.reason_counts),
                    "blocked_now":dict(Counter(self.reasons.get(s, "Загрузка истории / ожидание 15с")
                                               for s in self.symbols)),
                    "finalizer_heartbeat_ms":now-int((mono-self.finalizer_heartbeat)*1000) if self.finalizer_heartbeat else None,
                    "worker_heartbeat_ms":now-int((mono-self.worker_heartbeat)*1000) if self.worker_heartbeat else None,
                    "scan_queue":self.scan_queue.qsize(), "finalizer_ok":finalizer_ok,
                    "scan_worker_ok":worker_ok, "runtime_errors":self.runtime_errors,
                    "candle_pending":len(self.candle_pending), "candle_recovery":dict(self.candle_recovery),
                    "trades_late":self.trades_late, "process_resets":self.process_resets}}


@web.middleware
async def local_only(request, handler):
    if request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
        raise web.HTTPForbidden(text="Local host only")
    if request.method not in ("GET", "HEAD"):
        expected = f"{request.scheme}://{request.host}"
        if request.headers.get("Origin") not in (None, expected):
            raise web.HTTPForbidden(text="Invalid origin")
        if not secrets.compare_digest(request.headers.get("X-Local-Token", "").encode("utf-8"),
                                      request.app["scanner"].csrf.encode("utf-8")):
            raise web.HTTPForbidden(text="Invalid local token")
    try:
        response = await handler(request)
    except (ValueError, KeyError, TypeError):
        return web.json_response({"error":"Некорректные параметры запроса"}, status=400)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"
    return response


async def index(request):
    text = (ROOT / "index.html").read_text(encoding="utf-8")
    return web.Response(text=text.replace("__LOCAL_TOKEN__", request.app["scanner"].csrf), content_type="text/html")


async def status(request):
    return web.json_response(request.app["scanner"].status())


async def settings(request):
    scanner = request.app["scanner"]
    if request.method == "GET":
        result = copy.deepcopy(scanner.config)
        result["telegram_token"] = ""
        result["has_token"] = bool(scanner.config["telegram_token"])
        result["telegram_proxy"] = ""
        result["has_proxy"] = bool(scanner.config.get("telegram_proxy"))
        return web.json_response(result)
    raw = await request.json()
    if not isinstance(raw, dict) or not isinstance(raw.get("rules", {}), dict):
        raise ValueError("settings object")
    if "clear_token" in raw and type(raw["clear_token"]) is not bool:
        raise ValueError("clear_token")
    if "clear_proxy" in raw and type(raw["clear_proxy"]) is not bool:
        raise ValueError("clear_proxy")
    config = copy.deepcopy(scanner.config)
    if raw.get("clear_proxy"):
        config["telegram_proxy"] = ""
    elif "telegram_proxy" in raw:
        proxy = validate_telegram_proxy(raw["telegram_proxy"])
        if proxy:
            config["telegram_proxy"] = proxy
    for key in ("scan_enabled", "telegram_enabled", "manual_candidates_enabled"):
        if key in raw:
            if type(raw[key]) is not bool:
                raise ValueError(key)
            config[key] = raw[key]
    if "manual_timeframes" in raw:
        config["manual_timeframes"] = validate_timeframes(raw["manual_timeframes"])
    if "telegram_chat_id" in raw:
        chat = str(raw["telegram_chat_id"]).strip()
        if len(chat) > 100 or (chat and not (chat.lstrip("-").isdigit() or chat.startswith("@"))):
            raise ValueError("chat")
        config["telegram_chat_id"] = chat
    if raw.get("clear_token"):
        config["telegram_token"] = ""
    elif raw.get("telegram_token"):
        token = str(raw["telegram_token"]).strip()
        if len(token) > 200 or ":" not in token or not all(c.isalnum() or c in ":_-" for c in token):
            raise ValueError("token")
        config["telegram_token"] = token
    bounds = {"cci_period":(5,100), "pivot_7m":(1,5), "pivot_15s":(1,5),
              "max_setup_bars":(2,30), "zone_atr":(0.01,2), "stop_atr":(0.01,2),
              "max_entry_atr":(0.1,5), "min_rr":(0.1,10),
              "div_left":(1,30), "div_right":(1,30),
              "div_range_min":(0,300), "div_range_max":(0,300)}
    integers = {"cci_period", "pivot_7m", "pivot_15s", "max_setup_bars",
                "div_left", "div_right", "div_range_min", "div_range_max"}
    for key, value in raw.get("rules", {}).items():
        if key in bounds:
            low, high = bounds[key]
            if isinstance(value, bool):
                raise ValueError(key)
            number = float(value)
            if not math.isfinite(number) or not low <= number <= high:
                raise ValueError(key)
            if key in integers and number != int(number):
                raise ValueError(key)
            config["rules"][key] = int(number) if key in integers else number
        elif key in ("require_local_five", "div_show_hidden", "p3_strict") and type(value) is bool:
            config["rules"][key] = value
        elif key == "anchor_7m" and value in ("utc_day", "epoch"):
            config["rules"][key] = value
        elif key == "cci_source" and value in ("hlc3", "close", "ohlc4"):
            config["rules"][key] = value
        elif key == "divergence_mode" and value in ("price_waves", "oscillator_pivots"):
            config["rules"][key] = value
        else:
            raise ValueError(key)
    if config["rules"]["div_range_min"] > config["rules"]["div_range_max"]:
        raise ValueError("div_range_min > div_range_max")
    scanner.config = config
    scanner.setup_cache.clear()
    scanner.save_config()
    return web.json_response({"ok":True})


def aggregate_seconds_30(candles):
    groups = {}
    for c in candles:
        groups.setdefault(c.t // 30000 * 30000, []).append(c)
    return [Candle(t, g[0].o, max(c.h for c in g), min(c.l for c in g),
                   g[-1].c, sum(c.v for c in g))
            for t, g in sorted(groups.items())
            if len(g) == 2 and g[0].t == t and g[1].t == t + 15000]


def analyze_chart_snapshot(series, anchor):
    results = {}
    steps = {"120":7200000, "7":420000, "1":60000, "15s":15000, "30s":30000}
    for tf, bars in series.items():
        step = steps[tf]
        use_anchor = anchor if tf == "7" else None
        result = analyze_waves(bars, step, use_anchor)
        result["analogs"] = analogs(bars, step=step, anchor=use_anchor)
        results[tf] = result
    # Same-symbol, closed-bar snapshot only. Context annotates, never promotes
    # a model to an Elliott parent or participates in automatic entry rules.
    return enrich_timeframes(results, steps)


async def charts(request):
    scanner = request.app["scanner"]
    symbol = request.query.get("symbol", "BTCUSDT")
    if symbol not in scanner.symbols:
        return web.json_response({"error":"Пара ещё не загружена / вне топ-100"}, status=404)
    setup, reason, bars7 = scanner.current_setup(symbol)
    rules = scanner.config["rules"]
    anchor = rules.get("anchor_7m", "utc_day")
    series = {"120":list(scanner.context.get(symbol, []))[-500:],
              "7":list(bars7)[-500:],
              "1":list(scanner.minutes.get(symbol, []))[-500:],
              "15s":list(scanner.seconds.get(symbol, []))[-500:]}
    series["30s"] = aggregate_seconds_30(series["15s"])
    # Include every OHLCV value: a repair at the same timestamp invalidates cache.
    key = (symbol, anchor, tuple((tf, tuple(bars)) for tf, bars in series.items()))
    async with scanner.chart_analysis_lock:
        if key not in scanner.chart_analysis_cache:
            analysis = await asyncio.to_thread(analyze_chart_snapshot, series, anchor)
            scanner.chart_analysis_cache = {key: analysis}
        analysis = scanner.chart_analysis_cache[key]
    return web.json_response({"symbol":symbol, "setup":setup, "reason":reason,
        "series":{tf:[c.json() for c in bars] for tf,bars in series.items()},
        "analysis":analysis, "analysis_is_signal":False,
        "cci7":cci(bars7, rules["cci_period"], rules["cci_source"], step=420000, anchor=anchor)[-500:],
        "divergences7":divergence_events(bars7, rules),
        "divergence_mode":rules["divergence_mode"], "cci_source":rules["cci_source"],
        "analogs":analogs(bars7, anchor=anchor), "cci_period":rules["cci_period"]})


async def context_chart(request):
    scanner = request.app["scanner"]
    raw = await request.json()
    if not isinstance(raw, dict):
        raise ValueError("context object")
    symbol = raw["symbol"]
    if symbol not in scanner.symbols:
        raise ValueError("symbol")
    lock = scanner.symbol_locks.setdefault(symbol, asyncio.Lock())
    async with lock:
        cached = scanner.context.get(symbol)
        if not cached or scanner.now()-(cached[-1].t+7200000) > 7200000:
            try:
                data = await scanner.fetch_klines(symbol, "120")
                if symbol not in scanner.symbols:
                    return web.json_response({"error":"Пара вне топ-100"}, status=404)
                scanner.context[symbol] = data
            except RuntimeError as exc:
                return web.json_response({"error":str(exc)}, status=503)
            finally:
                if symbol not in scanner.symbols:
                    scanner.symbol_locks.pop(symbol, None)
    return web.json_response({"ok":True})


async def telegram_test(request):
    scanner = request.app["scanner"]
    state, detail, _ = await scanner.telegram("Bybit Local Scanner: тест связи. Это не торговый сигнал.")
    return web.json_response({"state":state, "detail":detail})


async def export(request):
    scanner = request.app["scanner"]
    rows = scanner.records("signals")
    return web.Response(text=json.dumps(rows, ensure_ascii=False, indent=2), content_type="application/json",
        headers={"Content-Disposition":'attachment; filename="signals.json"'})


async def export_events(request):
    scanner = request.app["scanner"]
    return web.json_response({"schema_version": SCHEMA_VERSION, "signals": scanner.records("signals"),
        "manual_candidates": scanner.records("manual_candidates")},
        headers={"Content-Disposition": 'attachment; filename="events.json"'})


async def export_evidence(request):
    scanner = request.app["scanner"]
    inputs = [{"table": t, "record_id": i, "input_prefix": json.loads(v)}
              for t,i,v in scanner.db.execute("SELECT * FROM observation_inputs ORDER BY table_name,record_id")]
    return web.json_response({"schema_version": SCHEMA_VERSION, "inputs": inputs,
        "mtf_assessments": mtf_snapshot.export_rows(scanner.db),
        "mtf_retention": {"max_rows": mtf_snapshot.MAX_ROWS, "max_payload_bytes": mtf_snapshot.MAX_PAYLOAD_BYTES,
                          "scope": "logical_JSON_not_database_WAL_size"}},
        headers={"Content-Disposition": 'attachment; filename="event-evidence.json"'})


async def export_latency(request):
    return web.json_response(request.app["scanner"].latency_report(),
        headers={"Content-Disposition": 'attachment; filename="latency.json"'})


async def export_diagnostics(request):
    return web.json_response(request.app["scanner"].continuity_report(),
        headers={"Content-Disposition":'attachment; filename="scanner-diagnostics.json"'})


def application(scanner):
    app = web.Application(middlewares=[local_only], client_max_size=16384)
    app["scanner"] = scanner
    app.router.add_get("/", index)
    app.router.add_get("/wave-ui.js", lambda request: web.FileResponse(ROOT / "wave-ui.js"))
    app.router.add_get("/plan-tracker.js", lambda request: web.FileResponse(ROOT / "plan-tracker.js"))
    app.router.add_get("/api/status", status)
    app.router.add_get("/api/settings", settings)
    app.router.add_post("/api/settings", settings)
    app.router.add_get("/api/charts", charts)
    app.router.add_post("/api/context", context_chart)
    app.router.add_post("/api/telegram-test", telegram_test)
    app.router.add_get("/api/export", export)
    app.router.add_get("/api/events-export", export_events)
    app.router.add_get("/api/evidence-export", export_evidence)
    app.router.add_get("/api/latency-export", export_latency)
    app.router.add_get("/api/diagnostics-export", export_diagnostics)
    return app


def bind_local(preferred=8765):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        sock.bind(("127.0.0.1", preferred))
    except OSError:
        sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    sock.setblocking(False)
    return sock


def acquire_instance_lock():
    """OS-released lock: a second START opens the existing instance, not a copy."""
    DATA.mkdir(exist_ok=True)
    handle = (DATA / "server.lock").open("a+b")
    if handle.tell() == 0:
        handle.write(b"0")
        handle.flush()
    handle.seek(0)
    try:
        if __import__("os").name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


async def main(args):
    DATA.mkdir(exist_ok=True)
    instance = acquire_instance_lock()
    if instance is None:
        print("Scanner is already running. Opening the existing local page.")
        with suppress(OSError):
            url = (DATA / "last-url.txt").read_text(encoding="utf-8").strip()
            if not args.no_browser and re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", url):
                webbrowser.open(url)
        return
    handler = RotatingFileHandler(DATA / "scanner.log", maxBytes=2000000, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=[handler, logging.StreamHandler()])
    scanner = Scanner()
    runner = web.AppRunner(application(scanner), access_log=None)
    await runner.setup()
    sock = bind_local(args.port)
    port = sock.getsockname()[1]
    await web.SockSite(runner, sock).start()
    url = f"http://127.0.0.1:{port}"
    (DATA / "last-url.txt").write_text(url, encoding="utf-8")
    print(f"\nBYBIT LOCAL SCANNER\n{url}\nKeep this window open. Stop: Ctrl+C.\n")
    await scanner.start()
    if not args.no_browser:
        webbrowser.open(url)
    try:
        await asyncio.Event().wait()
    finally:
        await scanner.close()
        await runner.cleanup()
        instance.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local Bybit scanner, bind 127.0.0.1 only")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args()
    try:
        asyncio.run(main(options))
    except KeyboardInterrupt:
        print("\nScanner stopped.")
