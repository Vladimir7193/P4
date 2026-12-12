"""Closed-native-candle approximation of Pine MTF liquidity (not security parity).

Times are UTC epoch milliseconds and Candle has t/o/h/l/c attributes (engine.Candle
works; no engine dependency). Required native histories: 60 and 240 minutes,
at least 50 contiguous, epoch-aligned closed bars each. The 3-second close grace
matches manual_timeframes.expected_last: floor((as_of-3000)/step)*step-step.
Open/future bars are discarded BEFORE OHLC validation, ATR, or pivot detection.

Pivots use left/right=10 (ties allowed on the left, strict on the right); width
is confirming-bar ATR14 (Wilder RMA with SMA seed) * .3 * 1.5. A confirmed
pivot is available only after ONE MORE native candle closes, approximating
Pine's [1] conservatively, not TradingView request.security alignment. No visual
50-bar box endpoint expiry is imposed: Pine extends live boxes indefinitely.

Events from both timeframes share chronological per-side pools capped at five.
Closed native candles invalidate only pools available at/before their OPEN
time, even though native invalidations replay at close. Overlapping candles
that opened before availability are skipped: their extrema may predate the
pool. This can miss a post-availability break within an overlapping candle;
closed lower-TF candles can supply finer invalidation evidence instead.
Optional recent_bars are caller-prevalidated CLOSED candles of arbitrary/mixed
durations (e.g. 1m and 15s). The caller must exclude incomplete candles using
their actual durations: Candle alone has no duration. No grid or continuity is
required. Future opens (t >= as_of) are discarded, OHLC is checked, and recent
candles invalidate only zones available at/before their OPEN time. They may
cover only a recent suffix and need not cover all zone lifetimes. Thus native
data alone can miss a still-open native candle's break; callers should pass
their recent closed lower-TF series to detect those breaks. Price itself
does not invalidate: long matches buy/low pools; short matches sell/high pools.
"""

import math

TIMEFRAMES = {60: "1ч", 240: "4ч"}
LEFT = RIGHT = 10
ATR_PERIOD = 14
MAX_POOLS = 5
CLOSE_GRACE_MS = 3000


def _finite(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _closed_history(bars, minutes, as_of, minimum=0, fresh=False):
    """Retain input order so duplicates, gaps and reversed inputs fail closed."""
    step = minutes * 60000
    expected = ((as_of - CLOSE_GRACE_MS) // step - 1) * step
    result = []
    for bar in bars:
        if type(bar.t) is not int or bar.t < 0 or bar.t % step:
            raise ValueError(f"{minutes}м: некорректное время свечи")
        if bar.t > expected:
            continue
        if (not all(_finite(x) for x in (bar.o, bar.h, bar.l, bar.c))
                or bar.l <= 0 or bar.l > min(bar.o, bar.c)
                or bar.h < max(bar.o, bar.c)):
            raise ValueError(f"{minutes}м: некорректный OHLC")
        if result and bar.t - result[-1].t != step:
            raise ValueError(f"{minutes}м: разрыв или неверный порядок истории")
        result.append(bar)
    if len(result) < minimum:
        raise ValueError(f"{minutes}м: недостаточно закрытых свечей (нужно {minimum})")
    if fresh and (not result or result[-1].t != expected):
        raise ValueError(f"{minutes}м: история устарела")
    return result


def _atr(bars):
    """True range, including first high-low, then SMA-seeded Wilder RMA."""
    values = []
    seed = 0.0
    previous = None
    average = None
    for i, bar in enumerate(bars):
        tr = (bar.h - bar.l if previous is None else
              max(bar.h - bar.l, abs(bar.h - previous), abs(bar.l - previous)))
        previous = bar.c
        if i < ATR_PERIOD:
            seed += tr
            if i == ATR_PERIOD - 1:
                average = seed / ATR_PERIOD
        else:
            average = (average * (ATR_PERIOD - 1) + tr) / ATR_PERIOD
        values.append(average)
    return values


def _recent_events(bars, as_of):
    """Only invalidations; caller knows duration and guarantees candle closure."""
    events = []
    for bar in bars:
        if type(bar.t) is not int or bar.t < 0:
            raise ValueError("младший ТФ: некорректное время свечи")
        if bar.t >= as_of:
            continue
        if (not all(_finite(x) for x in (bar.o, bar.h, bar.l, bar.c))
                or bar.l <= 0 or bar.l > min(bar.o, bar.c)
                or bar.h < max(bar.o, bar.c)):
            raise ValueError("младший ТФ: некорректный OHLC")
        # Replay at open, not an invented close: only already-available pools
        # are eligible. Stable sorting supports mixed, overlapping TF inputs.
        events.append((bar.t, 1, bar))
    return events


def _zone_events(bars, timeframe):
    atr = _atr(bars)
    step = timeframe * 60000
    events = []
    # confirm+1 must itself be closed: never emit at the pivot or confirmation.
    for confirm in range(LEFT + RIGHT, len(bars) - 1):
        pivot = confirm - RIGHT
        left = bars[pivot - LEFT:pivot]
        right = bars[pivot + 1:confirm + 1]
        half_width = atr[confirm] * .3 * 1.5
        for side, field in (("sell", "h"), ("buy", "l")):
            level = getattr(bars[pivot], field)
            is_pivot = (
                all(level >= b.h for b in left) and all(level > b.h for b in right)
                if side == "sell" else
                all(level <= b.l for b in left) and all(level < b.l for b in right))
            if is_pivot:
                available = bars[confirm + 1].t + step
                zone = {"timeframe": timeframe, "label": TIMEFRAMES[timeframe],
                        "side": side, "low": level - half_width,
                        "high": level + half_width, "level": level}
                events.append((available, 0, zone))
    return events


def analyze_liquidity(histories, price, direction, as_of, recent_bars=()):
    """Return a JSON-compatible annotation; unavailable is never outside.

    Result keys: status, matches, reason, price, as_of. Each match has timeframe
    (minutes), label (1ч/4ч), side (buy/sell), low, high, level. This is an
    informational approximation, not a strategy filter. Invalid required or
    supplied lower-TF data fail closed with status=unavailable and a reason.
    """
    result = {"status": "unavailable", "matches": [], "reason": "",
              "price": price if _finite(price) else None,
              "as_of": as_of if type(as_of) is int else None}
    try:
        if not _finite(price) or price <= 0:
            raise ValueError("некорректная цена")
        if direction not in ("long", "short"):
            raise ValueError("направление должно быть long или short")
        if type(as_of) is not int or as_of < 0:
            raise ValueError("некорректное время расчёта")
        if not isinstance(histories, dict):
            raise ValueError("нет историй 1ч/4ч")
        events = []
        for tf in TIMEFRAMES:
            if tf not in histories:
                raise ValueError(f"нет истории {TIMEFRAMES[tf]}")
            bars = _closed_history(histories[tf], tf, as_of, 50, True)
            events.extend(_zone_events(bars, tf))
            events.extend((bar.t + tf * 60000, 1, bar) for bar in bars)
        events.extend(_recent_events(recent_bars, as_of))
        pools = {"buy": [], "sell": []}
        # Stable ordering: 1h then 4h at ties, matching Pine insertion order.
        for event_time, kind, value in sorted(events, key=lambda item: (item[0], item[1])):
            if kind == 0:
                side = value["side"]
                # Availability belongs to replay state, never public matches.
                pools[side].append((event_time, value))
                pools[side] = pools[side][-MAX_POOLS:]
            else:
                pools["buy"] = [(available, z) for available, z in pools["buy"]
                                if value.t < available or value.l > z["low"]]
                pools["sell"] = [(available, z) for available, z in pools["sell"]
                                 if value.t < available or value.h < z["high"]]
        side = "buy" if direction == "long" else "sell"
        matches = [z for _, z in pools[side] if z["low"] <= price <= z["high"]]
        result.update(status="in_zone" if matches else "outside", matches=matches,
                      reason=("Цена в зоне; приближение по закрытым свечам 1ч/4ч."
                              if matches else
                              "Цена вне активных зон нужной стороны; приближение по закрытым свечам 1ч/4ч."))
    except (ValueError, TypeError, AttributeError, OverflowError) as exc:
        result["reason"] = str(exc) or "некорректные данные"
    return result


def format_liquidity(data, candidate=False):
    """Russian text annotation, always newline-terminated; accepts legacy None."""
    if data is None:
        return "MTF-ликвидность: не проверена (старое уведомление).\n"
    status = data.get("status")
    if status == "in_zone" and data.get("matches"):
        title = ("Кандидат в зоне MTF-ликвидности" if candidate else
                 "Сигнал в зоне MTF-ликвидности")
        lines = [title + " (приближение по закрытым свечам)."]
        for zone in data["matches"]:
            side = {"buy": "покупка", "sell": "продажа"}.get(zone["side"], zone["side"])
            lines.append(f'{zone["label"]} · {side}: {zone["low"]:.10g}–{zone["high"]:.10g}'
                         f' (уровень {zone["level"]:.10g}).')
        return "\n".join(lines) + "\n"
    if status == "outside":
        return "MTF-ликвидность: вне активных зон нужной стороны (приближение).\n"
    reason = data.get("reason") or "неполные или некорректные данные"
    return f"MTF-ликвидность: недоступна — {reason}.\n"
