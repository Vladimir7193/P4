"""Closed-bar Python adaptation of yatrader2's oscillator-pivot conditions.

Reference: Divergence Indicator (any oscillator), yatrader2 (2020-10-09),
https://www.tradingview.com/script/sxZRzQzQ-Divergence-Indicator-any-oscillator/
The reference credits TradingView's built-in Divergence indicator, version 10.
This file is distributed under the Mozilla Public License, v. 2.0.
If a copy of the MPL was not distributed with this file, you can obtain one at
https://mozilla.org/MPL/2.0/ . SPDX-License-Identifier: MPL-2.0

No intrabar mode. confirmed_at is the CLOSE of the rightmost confirming bar;
the pivot timestamp is for drawing only, never a historical entry timestamp.
Exact TradingView runtime parity still requires external chart fixtures.
"""
import math


def continuous_step(previous, current, step, anchor=None):
    """Accept only actual neighbors, plus utc_day's omitted short 7m tail.

    The final FULL bucket starts at 23:48 and closes at 23:55. The five
    remaining minutes never form a 7m candle; the next full bucket is 00:00.
    This exception is not applicable to epoch or any other missing bucket.
    """
    if current.t - previous.t == step:
        return True
    return (anchor == "utc_day" and step == 420000
            and previous.t % 86400000 == 1428 * 60000
            and current.t % 86400000 == 0
            and current.t - previous.t == 720000)


def oscillator_divergences(candles, values, left=5, right=5,
                           range_min=5, range_max=60, hidden=False,
                           step=420000, anchor=None):
    """Return regular (and optionally hidden) events from consecutive pivots.

    Pine's _inRange(plFound[1]) counts pivot distance MINUS ONE. Every
    oscillator pivot updates valuewhen, including pivots without divergence.
    Ties: use the rightmost equal extreme (left ties allowed, right ties not).
    Missing bars/nonfinite oscillator samples reset both pivot histories;
    a full finite left/right window is required after a reset/warmup.
    """
    if len(candles) != len(values):
        raise ValueError("One oscillator value is required per candle")
    if (type(left) is not int or type(right) is not int or left < 1 or right < 1
            or type(range_min) is not int or type(range_max) is not int
            or not 0 <= range_min <= range_max or step <= 0):
        raise ValueError("Invalid divergence parameters")
    events, previous = [], {"L": None, "H": None}
    segment_start = 0
    for confirmed in range(len(candles)):
        value = values[confirmed]
        if confirmed and not continuous_step(candles[confirmed-1], candles[confirmed], step, anchor):
            segment_start = confirmed
            previous = {"L": None, "H": None}
        if value is None or not math.isfinite(value):
            segment_start = confirmed + 1
            previous = {"L": None, "H": None}
            continue
        i = confirmed - right
        if i - left < segment_start:
            continue
        center = values[i]
        before, after = values[i-left:i], values[i+1:confirmed+1]
        for kind, is_pivot in (
                ("L", all(center <= x for x in before) and all(center < x for x in after)),
                ("H", all(center >= x for x in before) and all(center > x for x in after))):
            if not is_pivot:
                continue
            point = {"i": i, "t": candles[i].t,
                     "p": candles[i].l if kind == "L" else candles[i].h,
                     "kind": kind, "confirmed_at": candles[confirmed].t}
            old = previous[kind]
            previous[kind] = point
            if old is None or not range_min <= i - old["i"] - 1 <= range_max:
                continue
            a, b = values[old["i"]], center
            regular = ((point["p"] < old["p"] and b > a) if kind == "L"
                       else (point["p"] > old["p"] and b < a))
            concealed = ((point["p"] > old["p"] and b < a) if kind == "L"
                         else (point["p"] < old["p"] and b > a))
            if not regular and not (hidden and concealed):
                continue
            events.append({"a": old, "b": point, "cci_a": a, "cci_b": b,
                           "direction": "long" if kind == "L" else "short",
                           "type": "regular" if regular else "hidden",
                           "confirmed_at": candles[confirmed].t + step,
                           "mode": "oscillator_pivots",
                           "range_bars": i - old["i"] - 1})
    return events
