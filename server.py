"""Local-only Bybit research scanner. Python 3.11+, no exchange API key needed."""
import argparse
import asyncio
from collections import Counter, deque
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
from wave_analysis import analyze as analyze_waves
from wave_context import enrich_timeframes

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DEFAULT_CONFIG = {"scan_enabled": True, "telegram_enabled": False,
                  "telegram_token": "", "telegram_chat_id": "", "telegram_proxy": "", "rules": DEFAULT_RULES}
REST = "https://api.bybit.com"
STREAM = "wss://stream.bybit.com/v5/public/linear"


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
    return config


class Scanner:
    def __init__(self, data_dir=DATA):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "settings.json"
        self.config = load_config(self.config_path)
        self.save_config()
        self.db = sqlite3.connect(self.data_dir / "scanner.sqlite3")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS candles(
            symbol TEXT, tf INTEGER, t INTEGER, o REAL,h REAL,l REAL,c REAL,v REAL,
            PRIMARY KEY(symbol,tf,t));
          CREATE TABLE IF NOT EXISTS signals(
            id INTEGER PRIMARY KEY, symbol TEXT, setup_id TEXT, t INTEGER,
            payload TEXT, delivery TEXT, detail TEXT DEFAULT '',
            UNIQUE(symbol,setup_id));
          CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY, t INTEGER, level TEXT, message TEXT);
        """)
        self.db.execute("UPDATE signals SET delivery='unknown',detail='Процесс завершился во время отправки' WHERE delivery='sending'")
        self.db.commit()
        self.session = None
        self.csrf = secrets.token_urlsafe(32)
        self.symbols = []
        self.tickers = {}
        self.minutes = {}
        self.seconds = {}
        self.context = {}
        self.builders = {}
        self.allowed_from = {}
        self.ready = set()
        self.history_pending = {}
        self.reasons = {}
        self.setup_cache = {}
        self.shards = {}
        self.stream_tasks = []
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
        self.scan_queue = asyncio.Queue()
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
                        self.invalidate_streams()
                return result
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if attempt == 2:
                    raise RuntimeError("Нет соединения с публичным API Bybit") from None
                await asyncio.sleep(2**attempt)
        raise RuntimeError("Bybit ограничил частоту запросов")

    def invalidate_streams(self, symbols=None):
        for symbol in symbols if symbols is not None else self.symbols:
            self.builders.pop(symbol, None)
            self.allowed_from[symbol] = (self.now()//15000+1)*15000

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

    async def fetch_klines(self, symbol, interval="1", pages=1):
        out = []
        end = self.now()-3000
        step = int(interval)*60000
        for _ in range(pages):
            response = await self.get("/v5/market/kline", category="linear", symbol=symbol,
                                      interval=interval, end=end, limit=1000 if interval == "1" else 200)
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
            for task in self.stream_tasks:
                task.cancel()
            await asyncio.gather(*self.stream_tasks, return_exceptions=True)
            self.shards.clear()
            for symbol in old-set(ranked):
                self.ready.discard(symbol)
                for mapping in (self.minutes, self.seconds, self.context, self.builders,
                                self.allowed_from, self.reasons, self.setup_cache,
                                self.history_pending, self.async_setup_cache):
                    mapping.pop(symbol, None)
                lock = self.symbol_locks.get(symbol)
                if lock is not None and not lock.locked():
                    self.symbol_locks.pop(symbol, None)
            self.invalidate_streams()
            self.stream_tasks = [asyncio.create_task(self.stream(i//20, ranked[i:i+20]))
                                 for i in range(0, len(ranked), 20)]
        # Retry failed warmups even when the hourly top-100 membership is unchanged.
        await asyncio.gather(*(self.warm(s) for s in ranked if s not in old or s not in self.ready))
        self.boot = "Работает"
        self.event(f"Вселенная обновлена: {len(ranked)} USDT perpetual, рейтинг по обороту 24ч")

    async def ping(self, ws):
        while True:
            await asyncio.sleep(20)
            await ws.send_json({"op": "ping"})

    async def stream(self, index, symbols):
        delay = 2
        while not self.stopping:
            ping_task = None
            self.shards[index] = {"connected": False, "last": 0, "symbols": symbols}
            self.invalidate_streams(symbols)
            seen, order = set(), deque()
            try:
                async with self.session.ws_connect(STREAM, heartbeat=25, receive_timeout=45,
                                                    max_msg_size=16*1024*1024) as ws:
                    await ws.send_json({"op": "subscribe", "args":
                        [topic for s in symbols for topic in (f"publicTrade.{s}", f"kline.1.{s}")]})
                    ping_task = asyncio.create_task(self.ping(ws))
                    async for message in ws:
                        if message.type != aiohttp.WSMsgType.TEXT:
                            if message.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED):
                                break
                            continue
                        payload = json.loads(message.data)
                        self.shards[index]["last"] = time.monotonic()
                        if payload.get("op") == "subscribe":
                            if not payload.get("success"):
                                raise RuntimeError("Bybit отклонил подписку")
                            self.shards[index]["connected"] = True
                            for symbol in symbols:
                                self.history_pending[symbol] = object()
                            self.invalidate_streams(symbols)
                            delay = 2
                            continue
                        if not self.shards[index]["connected"]:
                            continue
                        topic = payload.get("topic", "")
                        if topic.startswith("publicTrade."):
                            for trade in payload.get("data", []):
                                key = (trade["s"], trade["i"])
                                if key in seen:
                                    continue
                                seen.add(key)
                                order.append(key)
                                if len(order) > 50000:
                                    seen.discard(order.popleft())
                                self.trade(trade)
                        elif topic.startswith("kline.1."):
                            symbol = topic.split(".")[-1]
                            for c in payload.get("data", []):
                                if c.get("confirm") is True:
                                    self.put(symbol, 60, [Candle(int(c["start"]),
                                        *[float(c[k]) for k in ("open", "high", "low", "close", "volume")])])
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                # Websocket URLs have no credentials; exception text is safe here.
                self.event(f"Поток {index+1} отключён ({type(exc).__name__}); переподключение через {delay}с", "error")
            finally:
                self.shards[index]["connected"] = False
                self.invalidate_streams(symbols)
                if ping_task:
                    ping_task.cancel()
                    await asyncio.gather(ping_task, return_exceptions=True)
            await asyncio.sleep(delay)
            delay = min(delay*2, 60)

    def trade(self, trade):
        symbol, timestamp = trade["s"], int(trade["T"])
        now = self.now()
        if timestamp > now+3000:
            self.invalidate_streams([symbol])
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
            self.allowed_from[symbol] = (self.now()//15000+1)*15000
            self.builders.pop(symbol, None)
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
            c["h"], c["l"], c["v"] = max(c["h"], price), min(c["l"], price), c["v"]+volume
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

    def evaluate(self, symbol, analysis=None):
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
        # A reconnect, clock jump, or sleep requires a wholly post-gap window.
        bars15 = [c for c in self.seconds.get(symbol, [])
                  if c.t >= self.allowed_from.get(symbol, 0)]
        if not bars15 or not 0 <= self.now()-(bars15[-1].t+15000) <= 20000:
            self.reason(symbol, "Ожидание свежей закрытой свечи 15с")
            return
        if analysis is None:
            setup, reason, _ = self.current_setup(symbol)
        else:
            setup, reason, _, _ = analysis
        if setup is None:
            self.reason(symbol, reason)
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
            delivery = "pending" if self.config["telegram_enabled"] else "off"
            cursor = self.db.execute("INSERT OR IGNORE INTO signals(symbol,setup_id,t,payload,delivery) VALUES(?,?,?,?,?)",
                (symbol, result["setup_id"], result["time"], json.dumps(result, ensure_ascii=False), delivery))
            self.db.commit()
            if cursor.rowcount:
                self.event(f'{symbol}: {result["direction"].upper()}, подтверждённый пробой 15с')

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

    async def evaluate_async(self, symbol):
        # Cheap guards stay on the event loop. Indicator calculations do not.
        if (not self.config["scan_enabled"] or symbol not in self.ready
                or symbol in self.history_pending or not self.synchronized()):
            self.evaluate(symbol)
            return
        minutes = list(self.minutes.get(symbol, []))
        boundary = self.allowed_from.get(symbol, 0)
        bars15 = [c for c in self.seconds.get(symbol, []) if c.t >= boundary]
        now = self.now()
        if (not minutes or not bars15
                or not 0 <= now-(minutes[-1].t+60000) <= 90000
                or not 0 <= now-(bars15[-1].t+15000) <= 20000):
            self.evaluate(symbol)
            return
        rules = copy.deepcopy(self.config["rules"])
        cached, analysis = await asyncio.to_thread(self.calculate_snapshot, minutes, bars15, rules,
                                                   self.async_setup_cache.get(symbol))
        # Reconnects, repairs, rule changes and newer closed bars invalidate work
        # in flight. Never persist a signal calculated against a stale snapshot.
        current_minutes = self.minutes.get(symbol, [])
        current_seconds = self.seconds.get(symbol, [])
        if (symbol not in self.symbols or self.allowed_from.get(symbol, 0) != boundary
                or self.config["rules"] != rules or current_minutes != minutes
                or not current_seconds or current_seconds[-1] != bars15[-1]):
            self.reason(symbol, "Данные обновились во время расчёта: ожидается новый проход")
            return
        self.async_setup_cache[symbol] = cached
        self.evaluate(symbol, analysis)

    def queue_symbol(self, symbol):
        if symbol not in self.scan_queued:
            self.scan_queued.add(symbol)
            self.scan_queue.put_nowait(symbol)

    async def scan_worker(self):
        while True:
            self.worker_heartbeat = time.monotonic()
            try:
                symbol = await asyncio.wait_for(self.scan_queue.get(), timeout=1)
            except asyncio.TimeoutError:
                continue
            self.scan_queued.discard(symbol)
            try:
                if symbol in self.symbols:
                    await self.evaluate_async(symbol)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.reason(symbol, "Ошибка расчёта: см. журнал диагностики")
                self.runtime_error(f"Расчёт {symbol}", exc)
            finally:
                self.scan_queue.task_done()
                self.worker_heartbeat = time.monotonic()

    async def finalizer(self):
        previous = time.monotonic()
        last_bucket = 0
        while True:
            await asyncio.sleep(1)
            current = time.monotonic()
            self.finalizer_heartbeat = current
            try:
                if current-previous > 6:
                    self.process_resets += 1
                    self.invalidate_streams()
                    self.event("Задержка процесса / выход из сна: неполные 15с свечи отброшены", "error")
                previous = current
                if not self.synchronized():
                    self.invalidate_streams()
                    self.db.commit()
                    continue
                now = self.now()
                for symbol, building in list(self.builders.items()):
                    try:
                        closed = []
                        for timestamp in sorted(list(building)):
                            if timestamp+18000 <= now:
                                c = building.pop(timestamp)
                                closed.append(Candle(**{k:c[k] for k in ("t","o","h","l","c","v")}))
                        self.put(symbol, 15, closed)
                    except Exception as exc:
                        self.invalidate_streams([symbol])
                        self.reason(symbol, "Ошибка обработки 15с: поток прогревается заново")
                        self.runtime_error(f"Свечи {symbol}", exc)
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
                self.invalidate_streams()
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
        if not token or not chat:
            return "failed", "Укажите bot token и chat_id в настройках", 0
        try:
            proxy = self.config.get("telegram_proxy", "")
            proxy_args = {}
            if proxy:
                url = URL(proxy)
                proxy_args["proxy"] = str(url.with_user(None))
                if url.user is not None:
                    proxy_args["proxy_auth"] = aiohttp.BasicAuth(url.user, url.password or "")
            async with self.session.post(f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id":chat, "text":text, "disable_web_page_preview":True},
                timeout=aiohttp.ClientTimeout(total=15), **proxy_args) as response:
                body = await response.json(content_type=None)
                if body.get("ok"):
                    return "sent", "Доставлено", 0
                if body.get("error_code") == 429:
                    return "pending", "Telegram ограничил частоту", int(body.get("parameters", {}).get("retry_after", 10))
                return "failed", f'Telegram отклонил сообщение: код {body.get("error_code", response.status)}', 0
        except Exception:
            # Do not log exceptions: aiohttp errors may contain bot token in URL.
            return "unknown", "Нет подтверждения Telegram; автоматический повтор отключён, чтобы не дублировать", 0

    async def notifier(self):
        while True:
            await asyncio.sleep(1)
            row = self.db.execute("SELECT id,t,payload FROM signals WHERE delivery='pending' ORDER BY id LIMIT 1").fetchone()
            if row is None:
                continue
            ident, timestamp, payload = row
            if not self.config["telegram_enabled"] or self.now()-timestamp > 90000:
                self.db.execute("UPDATE signals SET delivery='expired',detail='Отправка отключена или сигнал старше 90с' WHERE id=?", (ident,))
                self.db.commit()
                continue
            data = json.loads(payload)
            zone = data["zone"]
            text = (f'BYBIT · {data["symbol"]} · {data["direction"].upper()}\n'
                f'Исследовательский сигнал, не торговая рекомендация\n'
                f'Закрытие 15с: {time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(timestamp/1000))}\n'
                f'CCI-дивергенция 7м + 5 волн + историческая зона + пробой 15с\n'
                f'Зона: {zone["low"]:.10g} — {zone["high"]:.10g}; допуск ±{zone["tolerance"]:.6g}\n'
                f'Цена подтверждения: {data["entry"]:.10g}\n'
                f'Расчётный стоп: {data["stop"]:.10g}; цель волны 4: {data["target"]:.10g}\n'
                f'R/R до комиссий: {data["rr"]:.2f}\n'
                f'Это формализация, не точная копия авторских скриптов.\n'
                f'https://www.bybit.com/trade/usdt/{data["symbol"]}')
            self.db.execute("UPDATE signals SET delivery='sending' WHERE id=?", (ident,))
            self.db.commit()
            state, detail, retry = await self.telegram(text)
            self.db.execute("UPDATE signals SET delivery=?,detail=? WHERE id=?", (state, detail, ident))
            self.db.commit()
            if state in ("failed", "unknown"):
                self.event(detail, "error")
            await asyncio.sleep(max(1, min(retry, 120)))

    async def start(self):
        self.session = aiohttp.ClientSession(headers={"User-Agent": "LocalBybitResearchScanner/1.3.1"},
                                            connector=aiohttp.TCPConnector(limit=15), trust_env=True)
        self.finalizer_heartbeat = self.worker_heartbeat = time.monotonic()
        self.finalizer_task = asyncio.create_task(self.finalizer(), name="finalizer")
        self.scan_worker_task = asyncio.create_task(self.scan_worker(), name="scan-worker")
        self.tasks = [asyncio.create_task(self.maintenance()), self.finalizer_task,
                      self.scan_worker_task, asyncio.create_task(self.notifier())]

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
        signals = []
        for ident, payload, delivery, detail in self.db.execute("SELECT id,payload,delivery,detail FROM signals ORDER BY id DESC LIMIT 100"):
            signals.append({"id":ident, **json.loads(payload), "delivery":delivery, "detail":detail})
        events = [{"t":r[0], "level":r[1], "message":r[2]} for r in self.db.execute("SELECT t,level,message FROM events ORDER BY id DESC LIMIT 30")]
        return {"now":now, "boot":boot, "scan_enabled":self.config["scan_enabled"],
                "clock_ok":self.synchronized(), "offset_ms":self.offset, "last_scan":self.last_scan,
                "last_universe":self.last_universe, "ready":len(set(self.symbols)&self.ready),
                "streams":sum(bool(s["connected"]) for s in self.shards.values()),
                "stream_total":len(self.shards), "symbols":rows, "signals":signals, "events":events,
                "version":"1.3.1", "diagnostics":{
                    "reason_counts":dict(self.reason_counts),
                    "blocked_now":dict(Counter(self.reasons.get(s, "Загрузка истории / ожидание 15с")
                                               for s in self.symbols)),
                    "finalizer_heartbeat_ms":now-int((mono-self.finalizer_heartbeat)*1000) if self.finalizer_heartbeat else None,
                    "worker_heartbeat_ms":now-int((mono-self.worker_heartbeat)*1000) if self.worker_heartbeat else None,
                    "scan_queue":self.scan_queue.qsize(), "finalizer_ok":finalizer_ok,
                    "scan_worker_ok":worker_ok, "runtime_errors":self.runtime_errors,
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
    for key in ("scan_enabled", "telegram_enabled"):
        if key in raw:
            if type(raw[key]) is not bool:
                raise ValueError(key)
            config[key] = raw[key]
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
        elif key in ("require_local_five", "div_show_hidden") and type(value) is bool:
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
    rows = [json.loads(r[0]) for r in scanner.db.execute("SELECT payload FROM signals ORDER BY id")]
    return web.Response(text=json.dumps(rows, ensure_ascii=False, indent=2), content_type="application/json",
        headers={"Content-Disposition":'attachment; filename="signals.json"'})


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
