"""Independent native-Bybit higher-timeframe candidates, never entry signals."""
import asyncio
import copy
import math
import time

from engine import Candle, setup_7m
from mtf_liquidity import format_liquidity

TF_LABELS = {7: "7м", 15: "15м", 60: "1ч", 120: "2ч", 240: "4ч"}
NATIVE_TIMEFRAMES = (15, 60, 120, 240)
HISTORY_LIMIT = 600
NATIVE_DELIVERY_TTL = 300000


def validate_timeframes(value):
    if (not isinstance(value, list)
            or any(type(tf) is not int or tf not in TF_LABELS for tf in value)
            or len(value) != len(set(value))):
        raise ValueError("manual_timeframes: допустимы 7,15,60,120,240 без повторов")
    return sorted(value)


def expected_last(now, timeframe):
    step = timeframe * 60000
    return ((now - 3000) // step - 1) * step


def timeframe_setup(bars, rules, timeframe):
    if timeframe not in NATIVE_TIMEFRAMES:
        raise ValueError("native timeframe")
    native_rules = {**rules, "anchor_7m": "epoch"}
    setup, reason = setup_7m(bars, native_rules, timeframe=timeframe)
    if setup is not None:
        setup = copy.deepcopy(setup)
        setup["id"] = f'{timeframe}m:{setup["id"]}'
        setup["timeframe"] = timeframe
        setup["zone"]["source"] = f"historical_{timeframe}m_pivot"
    return setup, reason.replace("7м", TF_LABELS[timeframe])


def valid_native_bars(bars, timeframe, now):
    step = timeframe * 60000
    return all(c.t % step == 0 and c.t + step <= now - 3000
               and all(math.isfinite(v) for v in (c.o, c.h, c.l, c.c, c.v))
               and c.l > 0 and c.v >= 0 and c.l <= min(c.o, c.c)
               and c.h >= max(c.o, c.c) for c in bars)


class ManualTimeframes:
    def init_timeframes(self):
        self.mtf_bars = {}
        self.mtf_cache = {}
        self.mtf_reasons = {}
        self.mtf_errors = {}
        self.mtf_retry = {}
        self.mtf_queue = asyncio.Queue()
        self.mtf_queued = set()

    def timeframe_enabled(self, symbol, tf):
        return (self.config["scan_enabled"] and self.config["manual_candidates_enabled"]
                and tf in self.config["manual_timeframes"] and symbol in self.symbols
                and symbol in self.ready and symbol not in self.history_pending
                and self.synchronized())

    def native_setup(self, symbol, tf):
        cached = self.mtf_cache.get((symbol, tf))
        bars = self.mtf_bars.get((symbol, tf), [])
        if (cached and cached[0] == tuple(bars) and cached[1] == self.config["rules"]
                and bars and bars[-1].t == expected_last(self.now(), tf)):
            return cached[2]
        return None

    async def process_timeframe(self, symbol, tf):
        if not self.timeframe_enabled(symbol, tf):
            return
        key = symbol, tf
        bars = self.mtf_bars.get(key)
        if bars is None:
            rows = self.db.execute(
                "SELECT t,o,h,l,c,v FROM candles WHERE symbol=? AND tf=? ORDER BY t DESC LIMIT ?",
                (symbol, tf * 60, HISTORY_LIMIT)).fetchall()
            bars = sorted((Candle(*r) for r in rows), key=lambda c: c.t)
        expected = expected_last(self.now(), tf)
        if not bars or bars[-1].t != expected or key in self.mtf_errors:
            # Overlap accepts exchange corrections, never synthesizing large
            # timeframes from the short local minute history.
            limit = 10 if bars and 0 <= expected-bars[-1].t < 9*tf*60000 else HISTORY_LIMIT
            fetched = await self.fetch_klines(symbol, interval=str(tf), limit=limit)
            if not fetched or not valid_native_bars(fetched, tf, self.now()):
                raise RuntimeError("Нет корректной закрытой истории таймфрейма")
            merged = {c.t: c for c in bars if c.t <= expected_last(self.now(), tf)}
            merged.update((c.t, c) for c in fetched)
            bars = sorted(merged.values(), key=lambda c: c.t)[-HISTORY_LIMIT:]
            if bars[-1].t != expected_last(self.now(), tf):
                raise RuntimeError("История таймфрейма отстаёт; кандидат запрещён")
            self.db.executemany("INSERT OR REPLACE INTO candles VALUES(?,?,?,?,?,?,?,?)",
                                [(symbol, tf*60, c.t, c.o, c.h, c.l, c.c, c.v) for c in fetched])
            self.db.execute("DELETE FROM candles WHERE symbol=? AND tf=? AND t<?",
                            (symbol, tf*60, bars[0].t))
            self.db.commit()
            self.mtf_bars[key] = bars
        if not valid_native_bars(bars, tf, self.now()):
            raise RuntimeError("Некорректные свечи в сохранённой истории")
        self.mtf_bars[key] = bars
        rules = copy.deepcopy(self.config["rules"])
        snapshot = tuple(bars)
        cached = self.mtf_cache.get(key)
        if cached and cached[0] == snapshot and cached[1] == rules:
            setup, reason = cached[2:]
        else:
            setup, reason = await asyncio.to_thread(timeframe_setup, bars, rules, tf)
        if (not self.timeframe_enabled(symbol, tf) or self.config["rules"] != rules
                or tuple(self.mtf_bars.get(key, [])) != snapshot
                or bars[-1].t != expected_last(self.now(), tf)):
            return
        self.mtf_cache[key] = snapshot, rules, setup, reason
        self.mtf_reasons[key] = reason
        self.mtf_errors.pop(key, None)
        self.record_manual_candidate(symbol, setup, timeframe=tf)

    async def timeframe_scheduler(self):
        while True:
            active = set(self.symbols)
            for mapping in (self.mtf_bars, self.mtf_cache, self.mtf_reasons,
                            self.mtf_errors, self.mtf_retry):
                for key in list(mapping):
                    if key[0] not in active:
                        del mapping[key]
            for tf in NATIVE_TIMEFRAMES:
                for symbol in list(self.symbols):
                    key = symbol, tf
                    if (not self.timeframe_enabled(symbol, tf) or key in self.mtf_queued
                            or time.monotonic() < self.mtf_retry.get(key, 0)):
                        continue
                    bars = self.mtf_bars.get(key, [])
                    cached = self.mtf_cache.get(key)
                    if (not bars or bars[-1].t != expected_last(self.now(), tf)
                            or not cached or cached[1] != self.config["rules"]
                            or key in self.mtf_errors):
                        self.mtf_queued.add(key)
                        self.mtf_queue.put_nowait(key)
            await asyncio.sleep(3)

    async def timeframe_worker(self):
        while True:
            key = await self.mtf_queue.get()
            try:
                await self.process_timeframe(*key)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if key not in self.mtf_errors:
                    self.event(f"{key[0]} {TF_LABELS[key[1]]}: {exc}", "error")
                self.mtf_errors[key] = str(exc)
                self.mtf_cache.pop(key, None)
                self.mtf_retry[key] = time.monotonic() + 60
            finally:
                self.mtf_queued.discard(key)
                self.mtf_queue.task_done()

    async def timeframe_scanner(self):
        async with asyncio.TaskGroup() as group:
            group.create_task(self.timeframe_scheduler())
            for _ in range(3):
                group.create_task(self.timeframe_worker())

    def timeframe_status(self):
        out = []
        for tf in NATIVE_TIMEFRAMES:
            rows = [self.mtf_bars.get((symbol, tf), []) for symbol in self.symbols]
            out.append({"timeframe": tf, "label": TF_LABELS[tf], "total": len(rows),
                        "disabled": not (self.config["scan_enabled"] and self.config["manual_candidates_enabled"]
                                         and tf in self.config["manual_timeframes"]),
                        "loaded": sum(bool(bars) and bars[-1].t == expected_last(self.now(), tf) for bars in rows),
                        "gaps": sum(any(b.t-a.t != tf*60000 for a,b in zip(bars,bars[1:])) for bars in rows),
                        "errors": sum((symbol, tf) in self.mtf_errors for symbol in self.symbols)})
        return out

    @staticmethod
    def timeframe_candidate_text(data):
        label = TF_LABELS[data["timeframe"]]
        setup, zone = data["setup"], data["setup"]["zone"]
        stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(data["time"]/1000))
        extreme = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(setup["points"][-1]["t"]/1000))
        return (f'BYBIT · {data["symbol"]} · {data["direction"].upper()} · {label}\n'
                f'КАНДИДАТ {label} — ДЛЯ РУЧНОЙ ПРОВЕРКИ\n'
                f'НЕ ПОДТВЕРЖДЁННЫЙ ВХОД\nОбнаружен: {stamp}\n'
                f'Условия сетапа на {label} пройдены по закрытым свечам: 5 волн, '
                f'CCI-дивергенция, историческая зона, допустимый возраст.\n'
                f'Свеча экстремума волны 5 открыта: {extreme}\n'
                f'Зона: {zone["low"]:.10g} — {zone["high"]:.10g}; допуск ±{zone["tolerance"]:.6g}\n'
                f'{format_liquidity(data.get("mtf_liquidity"), candidate=True)}'
                f'Подтверждение на младшем таймфрейме НЕ проверялось. '
                f'Стоп, цель и R/R входа не рассчитаны. Строгий P3 к кандидатам не применяется.\n'
                f'Исследовательское уведомление, не торговая рекомендация.\n'
                f'https://www.bybit.com/trade/usdt/{data["symbol"]}')

    def native_delivery_valid(self, data):
        symbol, tf = data["symbol"], data["timeframe"]
        if (not self.timeframe_enabled(symbol, tf) or not self.config["telegram_enabled"]
                or not 0 <= self.now()-data["time"] <= NATIVE_DELIVERY_TTL
                or data["rules"] != self.config["rules"]
                or (symbol, tf) in self.mtf_errors):
            return False
        setup = self.native_setup(symbol, tf)
        return setup is not None and setup["id"] == data["setup_id"]

    async def notify_timeframe_candidate(self, ident, timestamp, data):
        if self.native_delivery_valid(data):
            await self.enrich_notification_liquidity(data, "manual_candidates", ident)
            row_state = self.db.execute("SELECT delivery FROM manual_candidates WHERE id=?", (ident,)).fetchone()
            if not row_state or row_state[0] != "pending":
                return
        if not self.native_delivery_valid(data):
            self.db.execute("UPDATE manual_candidates SET delivery='revoked',detail=? WHERE id=?",
                            ("Кандидат устарел, отключён или его данные больше не актуальны", ident))
            self.db.commit()
            return
        self.db.execute("UPDATE manual_candidates SET delivery='sending' WHERE id=?", (ident,))
        self.db.commit()
        state, detail, retry = await self.observed_telegram(data, "manual_candidates", ident, self.timeframe_candidate_text(data))
        if not self.native_delivery_valid(data):
            state = "sent_revoked" if state == "sent" else "unknown_revoked" if state == "unknown" else "revoked"
            detail = "Сетап изменился во время отправки; " + detail
        self.db.execute("UPDATE manual_candidates SET delivery=?,detail=? WHERE id=?", (state, detail, ident))
        self.db.commit()
        if state in ("failed", "unknown"):
            self.event(detail, "error")
        await asyncio.sleep(max(0.25, retry))
