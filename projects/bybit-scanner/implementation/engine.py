"""Deterministic research rules. Not a replica of proprietary TradingView scripts.

Only completed candles enter this module. Pivot confirmation uses right-hand
bars already closed at evaluation time; emitted signals must never be revised.
"""
from dataclasses import dataclass, asdict
import math
from divergence import oscillator_divergences, continuous_step
from p3_assessment import assess_p3


DEFAULT_RULES = {
    "cci_period": 20,
    "pivot_7m": 2,
    "pivot_15s": 2,
    "max_setup_bars": 8,
    "zone_atr": 0.30,
    "stop_atr": 0.15,
    "max_entry_atr": 1.0,
    "min_rr": 1.5,
    "require_local_five": True,
    "p3_strict": False,
    "anchor_7m": "utc_day",
    "cci_source": "hlc3",
    "divergence_mode": "price_waves",
    "div_left": 5,
    "div_right": 5,
    "div_range_min": 5,
    "div_range_max": 60,
    "div_show_hidden": False,
}


@dataclass(frozen=True)
class Candle:
    t: int
    o: float
    h: float
    l: float
    c: float
    v: float = 0.0

    def json(self):
        return asdict(self)


def contiguous(candles, step, anchor=None):
    return all(continuous_step(a, b, step, anchor) for a, b in zip(candles, candles[1:]))


def aggregate(candles, minutes, anchor="utc_day"):
    """Never manufacture missing bars or include incomplete aggregation buckets.

    utc_day resets 7m buckets at 00:00 UTC; the short bucket at day end is
    deliberately omitted. epoch uses uninterrupted Unix-epoch buckets instead.
    """
    groups = {}
    width = minutes * 60000
    for c in candles:
        origin = c.t // 86400000 * 86400000 if anchor == "utc_day" else 0
        start = origin + (c.t - origin) // width * width
        groups.setdefault(start, []).append(c)
    out = []
    for start, group in sorted(groups.items()):
        group = sorted(group, key=lambda x: x.t)
        if (len(group) != minutes or group[0].t != start
                or not contiguous(group, 60000)):
            continue
        if anchor == "utc_day" and start // 86400000 != (start + width - 1) // 86400000:
            continue
        out.append(Candle(start, group[0].o, max(c.h for c in group),
                          min(c.l for c in group), group[-1].c, sum(c.v for c in group)))
    return out


def cci(candles, period=20, source="hlc3", step=None, anchor=None):
    values = [None] * len(candles)
    sources = {"hlc3": lambda c: (c.h + c.l + c.c) / 3,
               "close": lambda c: c.c,
               "ohlc4": lambda c: (c.o + c.h + c.l + c.c) / 4}
    if source not in sources:
        raise ValueError("Unknown CCI source")
    tp = [sources[source](c) for c in candles]
    for i in range(period - 1, len(candles)):
        if step is not None and not contiguous(candles[i-period+1:i+1], step, anchor):
            continue
        window = tp[i - period + 1:i + 1]
        mean = sum(window) / period
        deviation = sum(abs(x - mean) for x in window) / period
        values[i] = (tp[i] - mean) / (0.015 * deviation) if deviation else 0.0
    return values


def atr(candles, period=14):
    if len(candles) < period + 1:
        return None
    ranges = [max(c.h - c.l, abs(c.h - p.c), abs(c.l - p.c))
              for p, c in zip(candles, candles[1:])]
    return sum(ranges[-period:]) / period


def pivots(candles, wing=2):
    """Strict local extrema; ties and simultaneous high/low pivots are skipped."""
    result = []
    for i in range(wing, len(candles) - wing):
        center = candles[i]
        neighbors = candles[i-wing:i] + candles[i+1:i+wing+1]
        high = all(center.h > n.h for n in neighbors)
        low = all(center.l < n.l for n in neighbors)
        if high == low:
            continue
        item = {"i": i, "t": center.t, "p": center.h if high else center.l,
                "kind": "H" if high else "L", "confirmed_at": candles[i+wing].t}
        if result and result[-1]["kind"] == item["kind"]:
            if ((high and item["p"] > result[-1]["p"])
                    or (low and item["p"] < result[-1]["p"])):
                result[-1] = item
        else:
            result.append(item)
    return result


def five_wave(points, direction):
    """Six alternating pivots, simple impulse, no diagonals / discretionary relabeling."""
    if len(points) != 6:
        return False
    expected = "HLHLHL" if direction == "long" else "LHLHLH"
    if "".join(p["kind"] for p in points) != expected:
        return False
    # Transform both directions into a falling impulse.
    q = [p["p"] * (1 if direction == "long" else -1) for p in points]
    w1, w3, w5 = q[0] - q[1], q[2] - q[3], q[4] - q[5]
    return (q[2] < q[0] and q[3] < q[1] and q[4] < q[1]
            and q[5] < q[3] and min(w1, w3, w5) > 0
            and w3 >= min(w1, w5))


def historical_zone(candles, points, direction, width):
    """Unbroken old pivot wick/body zone touched by the fifth-wave extreme."""
    last = points[-1]
    choices = []
    for p in pivots(candles[:points[0]["i"]], 2):
        if p["kind"] != last["kind"]:
            continue
        c = candles[p["i"]]
        lo, hi = ((c.l, min(c.o, c.c)) if direction == "long"
                  else (max(c.o, c.c), c.h))
        if hi - lo < width * 0.05:
            hi, lo = hi + width * 0.025, lo - width * 0.025
        # Allow a configurable small sweep outside a historical wick zone.
        if not lo - width <= last["p"] <= hi + width:
            continue
        between = candles[p["i"] + 1:last["i"] + 1]
        invalid = (any(x.c < lo - width for x in between) if direction == "long"
                   else any(x.c > hi + width for x in between))
        if not invalid:
            choices.append({"low": lo, "high": hi, "t": c.t,
                            "tolerance": width, "source": "historical_7m_pivot"})
    return min(choices, key=lambda z: abs((z["low"] + z["high"]) / 2 - last["p"])) if choices else None


def divergence_events(candles, rules, oscillator=None, *, timeframe=7):
    anchor = rules.get("anchor_7m", "utc_day")
    values = oscillator if oscillator is not None else cci(
        candles, rules["cci_period"], rules.get("cci_source", "hlc3"), step=timeframe*60000,
        anchor=anchor)
    return oscillator_divergences(
        candles, values, rules.get("div_left", 5), rules.get("div_right", 5),
        rules.get("div_range_min", 5), rules.get("div_range_max", 60),
        rules.get("div_show_hidden", False), step=timeframe*60000, anchor=anchor)


def setup_7m(candles, rules, *, timeframe=7):
    if len(candles) < max(60, rules["cci_period"] + 12):
        return None, "Недостаточно истории 7м"
    use_oscillator = rules.get("divergence_mode", "price_waves") == "oscillator_pivots"
    anchor = rules.get("anchor_7m", "utc_day")
    oscillator = cci(candles, rules["cci_period"], rules.get("cci_source", "hlc3"),
                     step=timeframe*60000, anchor=anchor)
    events = divergence_events(candles, rules, oscillator, timeframe=timeframe) if use_oscillator else []
    swings = pivots(candles, rules["pivot_7m"])
    volatility = atr(candles)
    if not volatility:
        return None, "Нет ATR 7м"
    # Report the deepest gate reached by any candidate, not a generic failure.
    rejection = (0, "Недостаточно подтверждённых чередующихся пивотов 7м: нужно 6")
    def rejected(stage, reason):
        nonlocal rejection
        if stage > rejection[0]:
            rejection = (stage, reason)
    for end in range(len(swings), max(5, len(swings)-5), -1):
        points = swings[end-6:end]
        if len(points) != 6:
            continue
        rejected(1, "Нет корректной пятиволновки 7м")
        for direction in ("long", "short"):
            if not five_wave(points, direction):
                continue
            # Age alone does not prove that these six pivots form a wave.
            # Keep the acceptance boundary unchanged; only classify the reason
            # after geometry passes. Other setup gates are still unverified.
            age = len(candles) - 1 - points[-1]["i"]
            if age > rules["max_setup_bars"]:
                rejected(2, "Пятиволновка 7м устарела: превышен max_setup_bars "
                         f"(возраст {age} баров 7м от экстремума волны 5, "
                         f"лимит {rules['max_setup_bars']}; остальные условия не проверены)")
                continue
            a, b = points[3], points[5]
            ca, cb = oscillator[a["i"]], oscillator[b["i"]]
            if ca is None or cb is None:
                rejected(3, "CCI 7м не готов на волне 3/5: прогрев или реальный разрыв истории")
                continue
            diverges = cb > ca if direction == "long" else cb < ca
            if not diverges:
                rejected(4, "Нет CCI-дивергенции между волнами 3 и 5")
                continue
            divergence = {"a": a, "b": b, "cci_a": ca, "cci_b": cb,
                          "mode": "price_waves", "type": "regular"}
            if use_oscillator:
                # Preserve the wave-3 / wave-5 requirement. An unrelated nearby
                # divergence must NOT silently replace it or loosen the filter.
                divergence = next((d for d in reversed(events)
                                   if d["type"] == "regular" and d["direction"] == direction
                                   and d["a"]["t"] == a["t"] and d["b"]["t"] == b["t"]), None)
                if divergence is None:
                    rejected(5, "Нет подтверждённой regular oscillator-дивергенции точно на волнах 3 и 5")
                    continue
            # A gap near the setup invalidates the indicator sequence.
            if not contiguous(candles[max(0, points[0]["i"]-rules["cci_period"]):], timeframe*60000, anchor):
                rejected(6, "Реальный разрыв истории 7м в области сетапа")
                continue
            zone = historical_zone(candles, points, direction, volatility * rules["zone_atr"])
            if zone is None:
                rejected(7, "Нет непробитой исторической зоны у экстремума волны 5")
                continue
            after = candles[b["i"]+1:]
            if direction == "long" and any(c.c < b["p"] for c in after):
                rejected(8, "Сетап 7м отменён: закрытие ниже экстремума волны 5")
                continue
            if direction == "short" and any(c.c > b["p"] for c in after):
                rejected(8, "Сетап 7м отменён: закрытие выше экстремума волны 5")
                continue
            return {"direction": direction, "points": points, "zone": zone,
                    "atr": volatility, "divergence": divergence,
                    "confirmed_at": max(points[-1]["confirmed_at"] + timeframe*60000,
                                        divergence.get("confirmed_at", 0)),
                    "id": f'{direction}:{b["t"]}'}, "Дивергенция 7м + 5 волн + историческая зона"
    return None, rejection[1]


def entry_15s(candles, setup, rules):
    # Manual-review build: no fixed 50-bar warm-up; previous/last need two bars.
    if not setup or len(candles) < 2:
        return None, "Нужны минимум 2 закрытые свечи 15с и подтверждённый сетап 7м"
    data = candles[-240:]
    # A real gap resets local history, not a fixed one-hour lockout. All pivots,
    # trendlines and stops below must use ONLY the continuous suffix.
    start = 0
    for i in range(1, len(data)):
        if data[i].t - data[i-1].t != 15000:
            start = i
    data = data[start:]
    if len(data) < 2:
        return None, f"Разрыв потока 15с: нужны 2 непрерывные свечи, доступно {len(data)}"
    last, previous = data[-1], data[-2]
    if last.t + 15000 <= setup["confirmed_at"]:
        return None, "Ожидание свечи после подтверждения 7м"
    direction = setup["direction"]
    swings = pivots(data[:-1], rules["pivot_15s"])
    recent = [p for p in swings if p["t"] >= setup["points"][-1]["t"]]
    if rules["require_local_five"]:
        # Last six pivots must form a local five-wave reversal into the same direction.
        if len(recent) < 6 or not five_wave(recent[-6:], direction):
            return None, "Ожидание локальной пятиволновки 15с"
        recent = recent[-6:]
    kind = "H" if direction == "long" else "L"
    line_points = [p for p in recent if p["kind"] == kind]
    if len(line_points) < 2:
        return None, "Недостаточно подтверждённых точек наклонной 15с"
    a, b = line_points[-2:]
    if direction == "long" and b["p"] >= a["p"]:
        return None, "Нет нисходящей наклонной для лонга"
    if direction == "short" and b["p"] <= a["p"]:
        return None, "Нет восходящей наклонной для шорта"
    slope = (b["p"] - a["p"]) / (b["t"] - a["t"])
    level = lambda t: a["p"] + slope * (t - a["t"])
    cross = ((previous.c <= level(previous.t) and last.c > level(last.t))
             if direction == "long" else
             (previous.c >= level(previous.t) and last.c < level(last.t)))
    if not cross:
        return None, "Ожидание закрытого пробоя наклонной 15с"
    extreme = setup["points"][-1]["p"]
    zone = setup["zone"]
    if abs(last.c - extreme) > setup["atr"] * rules["max_entry_atr"]:
        return None, "Цена ушла далеко от зоны: не догоняем"
    # The close itself must be within the historic zone plus the explicit tolerance.
    if not zone["low"] - zone["tolerance"] <= last.c <= zone["high"] + zone["tolerance"]:
        return None, "Закрытие 15с вне разрешённой зоны"
    sign = 1 if direction == "long" else -1
    recent_extreme = min(c.l for c in data[-30:]) if sign == 1 else max(c.h for c in data[-30:])
    stop = (min(extreme, recent_extreme) - setup["atr"] * rules["stop_atr"] if sign == 1
            else max(extreme, recent_extreme) + setup["atr"] * rules["stop_atr"])
    target = setup["points"][4]["p"]
    risk, reward = sign * (last.c - stop), sign * (target - last.c)
    if risk <= 0 or reward <= 0 or reward / risk < rules["min_rr"]:
        return None, "До цели волны 4 недостаточно R/R"
    signal = {"time": last.t + 15000, "bar_time": last.t,
            "entry": last.c, "stop": stop, "target": target,
            "rr": reward / risk, "direction": direction, "setup_id": setup["id"],
            "zone": zone, "divergence": setup["divergence"],
            "waves_7m": setup["points"], "line_15s": [a, b],
            "method": "Экспериментальная формализация; не точная копия авторских скриптов"}
    signal["trigger_evidence"] = {
        "scope": "experimental_code_trigger_not_author_verified_not_fill",
        "reason_codes": ["setup_available", "continuous_15s_suffix", "confirmed_local_pivots",
                         "directional_line", "fresh_close_cross", "distance_gate", "zone_gate", "risk_reward_gate"],
        "local_line": {"timeframe_s": 15, "degree": None, "role": "local", "anchors": [a.copy(), b.copy()],
            "pivot_confirmed_at_semantics": "open_time_of_right_wing_bar; available_at=confirmed_at+15000",
            "available_at": [a["confirmed_at"]+15000, b["confirmed_at"]+15000],
            "scale": "linear", "time_axis": "utc_elapsed_ms", "projection_at": "bar_open",
            "previous": {"t": previous.t, "close": previous.c, "line_price": level(previous.t)},
            "reference": {"t": last.t, "close_at": last.t+15000, "close": last.c, "line_price": level(last.t)}},
        "setup": {"timeframe_m": 7, "degree": None, "role": "setup", "points": [p.copy() for p in setup["points"]],
            "confirmed_at": setup["confirmed_at"], "line_2_4": [setup["points"][2].copy(), setup["points"][4].copy()],
            "line_scope": "experimental_p3_not_required_fresh_breakout"}}
    signal["p3"] = assess_p3(signal, setup, data)
    signal["trigger_evidence"]["setup"].update({
        "scale": "linear", "time_axis": "utc_elapsed_ms", "projection_at": "bar_open",
        "line_scope": "experimental_p3_not_required_fresh_breakout",
        "reference": {"t": last.t, "close": last.c, "line_price": signal["p3"].get("line_price")},
        "line_2_4_available_at": [setup["points"][i]["confirmed_at"]+420000 for i in (2,4)]})
    return signal, "Пробой подтверждён закрытием 15с"


def analogs(candles, window=24, horizon=8, count=4, step=420000, anchor=None):
    """Shape matches only. No claim of profitability or strategy backtesting.

    Reference windows and all future outcomes finish BEFORE the query starts.
    """
    if len(candles) < 2 * window + horizon + 10:
        return []
    query = candles[-window:]
    def normalized(group):
        xs = [x.c for x in group]
        mean = sum(xs) / len(xs)
        scale = math.sqrt(sum((x-mean)**2 for x in xs))
        return [(x-mean)/scale for x in xs] if scale else None
    q = normalized(query)
    if q is None or not contiguous(query, step, anchor):
        return []
    matches = []
    for start in range(len(candles) - 2*window - horizon + 1):
        group = candles[start:start+window]
        future = candles[start+window:start+window+horizon]
        if not contiguous(group + future, step, anchor):
            continue
        norm = normalized(group)
        if norm is None:
            continue
        correlation = sum(a*b for a, b in zip(q, norm))
        matches.append({"start": group[0].t, "end": group[-1].t,
                        "correlation": correlation,
                        "return_pct": (future[-1].c/group[-1].c - 1)*100,
                        "horizon_bars": horizon})
    selected = []
    for match in sorted(matches, key=lambda m: m["correlation"], reverse=True):
        if all(abs(match["start"]-m["start"]) >= window*step for m in selected):
            selected.append(match)
        if len(selected) == count:
            break
    return selected
