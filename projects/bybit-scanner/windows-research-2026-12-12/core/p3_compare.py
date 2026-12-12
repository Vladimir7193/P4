"""Офлайн-сравнение замороженных экспортированных сигналов; не replay движка."""
import argparse
from bisect import bisect_left
import json
import math
from pathlib import Path


STATUSES = ("confirmed", "not_confirmed", "insufficient_data")
OUTCOMES = ("stop", "target", "open", "unknown", "invalid")


def number(value, label, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label}: требуется число")
    if not math.isfinite(value) or (positive and value <= 0):
        raise ValueError(f"{label}: недопустимое число")
    return value


def timestamp(value, label):
    number(value, label)
    if value < 0 or int(value) != value:
        raise ValueError(f"{label}: требуется целое Unix-время в миллисекундах")
    return int(value)


def validate_history(history):
    step = timestamp(history["interval_ms"], "interval_ms")
    start = timestamp(history["start_time"], "start_time")
    end = timestamp(history["end_time"], "end_time")
    if step <= 0 or end <= start or (end - start) % step:
        raise ValueError("Некорректная сетка start_time/end_time/interval_ms")
    if not isinstance(history["candles"], dict):
        raise ValueError("candles должен быть объектом symbol -> список")
    index = {}
    for symbol, bars in history["candles"].items():
        if not isinstance(bars, list):
            raise ValueError(f"{symbol}: требуется список свечей")
        previous = None
        for bar in bars:
            t = timestamp(bar["time"], f"{symbol}.time")
            if not start <= t < end or (t - start) % step:
                raise ValueError(f"{symbol}: свеча вне заявленной сетки")
            if previous is not None and t <= previous:
                raise ValueError(f"{symbol}: свечи должны идти по времени без дубликатов")
            previous = t
            o, h, l, c = [number(bar[k], f"{symbol}.{k}", True)
                          for k in ("open", "high", "low", "close")]
            if not l <= min(o, c) <= max(o, c) <= h:
                raise ValueError(f"{symbol}: неверные OHLC")
        index[symbol] = ([b["time"] for b in bars], bars)
    return start, end, step, index


def assessment(signal):
    p3 = signal.get("p3")
    if p3 is None:
        return "insufficient_data", "missing_legacy_p3"
    if not isinstance(p3, dict) or p3.get("status") not in STATUSES:
        raise ValueError("Некорректный p3 или неизвестный p3.status; нужна сохранённая оценка P3")
    return p3["status"], "exported_p3"


def validate_signal(signal):
    if not isinstance(signal["symbol"], str) or not signal["symbol"]:
        raise ValueError("Пустой symbol")
    timestamp(signal["time"], "signal.time")
    for key in ("entry", "stop", "target"):
        number(signal[key], f"signal.{key}", True)
    if signal["direction"] not in ("long", "short"):
        raise ValueError("direction должен быть long или short")
    assessment(signal)


def replay(signal, grid, commission_bps, slippage_bps):
    start, end, step, index = grid
    sign = 1 if signal["direction"] == "long" else -1
    reference, stop, target = (signal[k] for k in ("entry", "stop", "target"))
    risk = sign * (reference - stop)
    status, provenance = assessment(signal)
    result = {"symbol": signal["symbol"], "time": signal["time"],
              "p3_status": status, "assessment_provenance": provenance,
              "reference_entry": reference,
              "reference_risk": risk}

    def finish(outcome, reason, **extra):
        return dict(result, outcome=outcome, reason=reason, **extra)

    if risk <= 0 or sign * (target - reference) <= 0:
        return finish("invalid", "invalid_reference_levels")
    t = signal["time"]
    if t < start:
        return finish("unknown", "signal_before_history")
    expected = start + ((t - start + step - 1) // step) * step
    if expected >= end:
        return finish("unknown", "no_future_candle")
    times, bars = index.get(signal["symbol"], ([], []))
    i = bisect_left(times, expected)
    if i == len(times) or times[i] != expected:
        return finish("unknown", "missing_entry_candle", missing_time=expected)
    slip = slippage_bps / 10000
    entry = bars[i]["open"] * (1 + sign * slip)
    result.update(entry_time=expected, simulated_entry=entry)
    if sign * (entry - stop) <= 0 or sign * (target - entry) <= 0:
        return finish("invalid", "simulated_entry_outside_levels")
    while expected < end:
        if i == len(times) or times[i] != expected:
            return finish("unknown", "missing_future_candle", missing_time=expected)
        bar = bars[i]
        # Opening stop gaps fill worse; favorable target gaps never improve target fill.
        stop_gap = sign * (bar["open"] - stop) <= 0
        target_gap = sign * (bar["open"] - target) >= 0
        stop_hit = bar["low"] <= stop if sign == 1 else bar["high"] >= stop
        target_hit = bar["high"] >= target if sign == 1 else bar["low"] <= target
        if stop_gap or target_gap or stop_hit or target_hit:
            if stop_gap:
                outcome, raw_exit, reason = "stop", bar["open"], "opening_stop_gap"
            elif target_gap:
                outcome, raw_exit, reason = "target", target, "opening_target_gap"
            elif stop_hit:  # Unknown intrabar path: stop first, including a double hit.
                outcome, raw_exit, reason = "stop", stop, "stop_first"
            else:
                outcome, raw_exit, reason = "target", target, "target_hit"
            exit_price = raw_exit * (1 - sign * slip)
            gross_r = sign * (exit_price - entry) / risk
            commission_r = (entry + exit_price) * commission_bps / 10000 / risk
            return finish(outcome, reason, exit_time=expected, simulated_exit=exit_price,
                          gross_r=gross_r, commission_r=commission_r,
                          net_r=gross_r - commission_r)
        expected += step
        i += 1
    return finish("open", "unclosed_at_history_end")


def summarize(rows):
    counts = {outcome: sum(r["outcome"] == outcome for r in rows) for outcome in OUTCOMES}
    closed = counts["stop"] + counts["target"]
    total = math.fsum(r["net_r"] for r in rows if r["outcome"] in ("stop", "target"))
    return {"signals": len(rows), "counts": counts, "closed": closed,
            "stop_share_closed": counts["stop"] / closed if closed else None,
            "total_net_r_closed": total if closed else None,
            "mean_net_r_closed": total / closed if closed else None}


def compare(signals, history, *, commission_bps, slippage_bps):
    for name, value in (("commission_bps", commission_bps), ("slippage_bps", slippage_bps)):
        number(value, name)
        if not 0 <= value < 10000:
            raise ValueError(f"{name}: требуется 0 <= bps < 10000")
    if not isinstance(signals, list):
        raise ValueError("Экспорт сигналов должен быть JSON-списком")
    grid = validate_history(history)
    rows = []
    for i, signal in enumerate(signals):
        try:
            validate_signal(signal)
            row = replay(signal, grid, commission_bps, slippage_bps)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Сигнал #{i}: {exc}") from exc
        row["signal_index"] = i
        rows.append(row)
    groups = {"baseline": summarize(rows)}
    for status in STATUSES:
        groups[status] = summarize([r for r in rows if r["p3_status"] == status])
    groups["without_confirmation"] = summarize(
        [r for r in rows if r["p3_status"] in ("not_confirmed", "insufficient_data")])
    return {"method": "frozen_actual_signal_replay_not_full_engine_replay",
            "experimental_not_author_verified": True,
            "funding_modeled": False, "realized_profit_claim": False,
            "commission_bps_per_leg": commission_bps,
            "slippage_bps_per_leg": slippage_bps,
            "history_start_time": grid[0], "history_end_time_exclusive": grid[1],
            "interval_ms": grid[2], "groups": groups, "trades": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--signals", required=True, type=Path, help="Фактический экспорт /api/export")
    parser.add_argument("--history", required=True, type=Path, help="OHLC JSON по документированной схеме")
    parser.add_argument("--commission-bps", required=True, type=float, help="Комиссия КАЖДОЙ стороны, bps")
    parser.add_argument("--slippage-bps", required=True, type=float, help="Неблагоприятное проскальзывание КАЖДОЙ стороны, bps")
    parser.add_argument("--output", type=Path, help="JSON-отчёт; иначе stdout")
    args = parser.parse_args(argv)
    try:
        report = compare(json.loads(args.signals.read_text(encoding="utf-8")),
                         json.loads(args.history.read_text(encoding="utf-8")),
                         commission_bps=args.commission_bps, slippage_bps=args.slippage_bps)
        text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.output:
            args.output.write_text(text, encoding="utf-8")
        else:
            print(text, end="")
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
