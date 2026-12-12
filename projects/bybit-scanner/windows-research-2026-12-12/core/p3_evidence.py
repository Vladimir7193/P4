"""Offline P3 annotation audit. Never evaluates a breakout or enables trading.

Times are UTC Unix milliseconds, candle t is OPEN time. A complete annotation
is only eligible for later source review, not a verified author rule. Nothing
in this module imports engine/server or writes user settings/data.
"""
import argparse
import json
import math
from pathlib import Path


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _time(value):
    return type(value) is int and value >= 0


def _specified(value):
    return (isinstance(value, str) and bool(value.strip()) and value.strip().lower()
            not in ('unknown', 'unresolved', 'null', 'none', 'tbd', '?', 'неизвестно', 'не установлено'))


def audit_case(case):
    """Return deterministic errors; missing/invalid data always fails closed."""
    errors = []
    if not isinstance(case, dict):
        return {"id": None, "annotation_complete": False,
                "errors": ["case_not_object"], "entry_allowed": False}
    def require(ok, reason):
        if not ok:
            errors.append(reason)
        return bool(ok)
    require(isinstance(case.get('id'), str) and bool(case['id'].strip()), 'id_missing')
    level = case.get('evidence_level')
    require(level == 'market_annotation', 'not_a_market_annotation')
    require(case.get('scope') == 'conservative_long_after_five_waves_down', 'scope_not_supported')
    source = case.get('source')
    require(isinstance(source, dict) and isinstance(source.get('url'), str)
            and source['url'].startswith('https://')
            and _specified(source.get('locator')) and _specified(source.get('observation')),
            'source_observation_missing')
    market = case.get('market')
    require(isinstance(market, dict) and all(isinstance(market.get(k), str)
            and bool(market[k].strip()) for k in ('symbol', 'venue', 'timeframe', 'data_source')),
            'market_identity_missing')
    step = market.get('step_ms') if isinstance(market, dict) else None
    step_ok = require(type(step) is int and step > 0, 'step_ms_invalid')
    decision = case.get('decision_at')
    decision_ok = require(_time(decision), 'decision_at_missing_or_invalid')
    # This is the *separate annotation* deadline. Later outcomes are never input
    # to the decision-time candle prefix below.
    reviewed = case.get('annotation_available_at')
    require(_time(reviewed) and decision_ok and reviewed >= decision,
            'annotation_available_at_invalid')
    require(case.get('expected_observation') in ('breakout', 'no_breakout'),
            'expected_observation_missing')
    line = case.get('line')
    line = line if isinstance(line, dict) else {}
    require(line.get('scale') in ('linear', 'log'), 'line_scale_unresolved')
    require(line.get('time_axis') in ('utc_elapsed', 'bar_index'), 'line_time_axis_unresolved')
    require(_specified(line.get('selection_evidence')), 'line_selection_evidence_missing')
    rule = case.get('breakout_rule')
    rule = rule if isinstance(rule, dict) else {}
    # Descriptions are required; no default wick/close, equality, entry timing
    # or stop buffer is manufactured by this validator.
    require(rule.get('basis') in ('wick', 'close'), 'breakout_basis_unresolved')
    require(rule.get('comparison') in ('strict_cross', 'touch_or_cross'), 'breakout_comparison_unresolved')
    for key in ('entry_timing', 'evidence'):
        require(_specified(rule.get(key)),
                'breakout_' + key + '_unresolved')
    stop = case.get('stop')
    stop = stop if isinstance(stop, dict) else {}
    for key in ('low_selection', 'offset_rule', 'evidence'):
        require(_specified(stop.get(key)),
                'stop_' + key + '_unresolved')

    candles = case.get('candles')
    candles_ok = require(isinstance(candles, list) and bool(candles), 'candles_missing')
    by_time = {}
    previous = None
    if candles_ok:
        for i, bar in enumerate(candles):
            prefix = f'candle_{i}_'
            if not require(isinstance(bar, dict), prefix + 'not_object'):
                continue
            t = bar.get('t')
            t_ok = require(_time(t), prefix + 'time_invalid')
            values = [bar.get(k) for k in ('o', 'h', 'l', 'c')]
            price_ok = require(all(_number(v) and v > 0 for v in values), prefix + 'price_invalid')
            if price_ok:
                o, h, l, c = values
                require(l <= min(o, c) <= max(o, c) <= h, prefix + 'ohlc_invalid')
            available = bar.get('available_at')
            avail_ok = require(_time(available), prefix + 'availability_missing')
            if t_ok and step_ok and avail_ok:
                require(available >= t + step, prefix + 'available_before_close')
            if avail_ok and decision_ok:
                require(available <= decision, prefix + 'future_data')
            if t_ok:
                if previous is not None and step_ok:
                    require(t == previous + step, prefix + 'gap_duplicate_or_order')
                if t in by_time:
                    require(False, prefix + 'duplicate')
                by_time[t] = bar
                previous = t
        if by_time and step_ok and decision_ok:
            require(max(by_time) + step <= decision, 'decision_before_last_close')

    def point(value, name, kind):
        if not require(isinstance(value, dict), name + '_missing'):
            return None
        t, price, available = (value.get(k) for k in ('t', 'p', 'available_at'))
        t_ok = require(_time(t), name + '_time_invalid')
        p_ok = require(_number(price) and price > 0, name + '_price_invalid')
        a_ok = require(_time(available), name + '_availability_missing')
        if a_ok and decision_ok:
            require(available <= decision, name + '_future_confirmation')
        if t_ok and step_ok and a_ok:
            require(available >= t + step, name + '_available_before_close')
        bar = by_time.get(t) if t_ok else None
        if require(bar is not None, name + '_candle_missing') and p_ok:
            require(price == bar.get(kind), name + '_price_not_candle_extreme')
            if a_ok and _time(bar.get('available_at')):
                require(available >= bar['available_at'], name + '_precedes_candle_availability')
        return t if t_ok else None

    anchors = line.get('anchors')
    if require(isinstance(anchors, list) and len(anchors) == 2, 'two_line_anchors_required'):
        times = [point(p, f'anchor_{i}', 'h') for i, p in enumerate(anchors)]
        if all(t is not None for t in times):
            require(times[0] < times[1], 'anchor_order_invalid')
    point(stop.get('reference'), 'stop_reference', 'l')
    errors = list(dict.fromkeys(errors))
    return {"id": case.get('id'), "annotation_complete": not errors,
            "errors": errors, "entry_allowed": False}


def audit_corpus(corpus):
    if (not isinstance(corpus, dict) or type(corpus.get('schema_version')) is not int
            or corpus['schema_version'] != 1 or not isinstance(corpus.get('cases'), list)):
        raise ValueError('Expected schema_version=1 and a cases array')
    cases = [audit_case(c) for c in corpus['cases']]
    ids = [c['id'] for c in cases]
    for result in cases:
        if result['id'] is not None and ids.count(result['id']) > 1:
            result['annotation_complete'] = False
            result['errors'].append('duplicate_case_id')
    complete = [c for c, r in zip(corpus['cases'], cases) if r['annotation_complete']]
    return {"schema_version": 1, "cases": cases,
            "complete_annotations": len(complete),
            "paired_annotations_present": all(any(c['expected_observation'] == expected for c in complete)
                                               for expected in ('breakout', 'no_breakout')),
            "author_rule_verified": False, "entry_allowed": False,
            "note": "Annotation completeness is not source verification or a trade signal."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('corpus', nargs='?', type=Path,
                        default=Path(__file__).parent / 'research' / 'p3-cases.json')
    parser.add_argument('--require-paired-annotations', action='store_true',
                        help='Exit 1 unless complete positive AND negative annotations exist (still not author verification).')
    args = parser.parse_args()
    try:
        report = audit_corpus(json.loads(args.corpus.read_text(encoding='utf-8')))
    except (OSError, ValueError, TypeError) as exc:
        parser.exit(2, f'Cannot audit P3 corpus: {exc}\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if args.require_paired_annotations and not report['paired_annotations_present'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
