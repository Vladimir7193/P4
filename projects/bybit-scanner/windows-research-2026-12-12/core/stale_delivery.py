"""Delivery-only OBSERVED_PREFIX v1. No detector, network or telemetry dependency."""
import math

POLICY = 'stale-delivery-v1'
TTL_MS = 90000

def finite(x):
    return type(x) in (int, float) and math.isfinite(x)

def valid_bar(c):
    return (all(finite(c.get(k)) for k in ('t','o','h','l','c'))
            and type(c['t']) is int and c['t'] % 15000 == 0
            and 0 < c['l'] <= min(c['o'],c['c']) <= max(c['o'],c['c']) <= c['h'])

def check(event, *, now, closed, partial=(), guards=()):
    """Only complete retained CLOSED prefix is negative evidence; tail stays unknown.

    A valid post-trigger partial can veto, never prove coverage. No hit ordering
    or execution/PnL is inferred. Caller owns durable terminal decisions.
    """
    out = dict(policy=POLICY, mode='OBSERVED_PREFIX', checked_at=now,
               checked_through_closed_at=None, tail_unknown=True, reasons=[], observations=[])
    reasons = out['reasons']
    t0 = event.get('time'); direction = event.get('direction','').upper()
    e,s,t = (event.get(k) for k in ('entry','stop','target'))
    if (type(t0) is not int or t0 % 15000 or direction not in ('LONG','SHORT')
            or not all(finite(v) and v > 0 for v in (e,s,t))
            or not (s < e < t if direction == 'LONG' else t < e < s)):
        out.update(status='REVOKED_INVALID_PAYLOAD',reasons=['invalid_frozen_payload']); return out
    stop = target = both = False
    for c in list(closed)+list(partial):
        if not valid_bar(c):
            reasons.append('invalid_ohlc'); continue
        if c['t'] < t0 or c['t'] > now: continue
        if c not in partial and c['t']+15000 > now:
            reasons.append('unclosed_in_closed_history'); continue
        if c in partial and not (finite(c.get('first')) and finite(c.get('last'))
                                 and c['t'] <= c['first'] <= c['last'] <= now
                                 and c['last'] < c['t']+15000):
            reasons.append('partial_time_unknown'); continue
        a,b = (c['l'] <= s, c['h'] >= t) if direction == 'LONG' else (c['h'] >= s,c['l'] <= t)
        stop |= a; target |= b; both |= a and b
        if a or b: out['observations'].append(dict(bar_open_at=c['t'],bar_end_at=c['t']+15000,stop=a,target=b,source='partial_15s' if c in partial else 'closed_15s',order='unknown'))
    if stop: reasons.append('stop_observed')
    if target: reasons.append('target_observed')
    if stop or target:
        out['status'] = 'BOTH_TOUCHED_ORDER_UNKNOWN' if both or stop and target else 'REVOKED_STOP_OBSERVED' if stop else 'REVOKED_TARGET_OBSERVED'
        return out
    if now-t0 > TTL_MS: out.update(status='EXPIRED',reasons=reasons+['original_ttl_expired']); return out
    if now < t0: reasons.append('future_trigger')
    reasons.extend(guards)
    usable = [c for c in closed if valid_bar(c) and c['t']+15000 <= now]
    if not usable:
        reasons.append('closed_history_missing')
    else:
        latest = max(c['t'] for c in usable)+15000
        out['checked_through_closed_at'] = latest
        out['tail_interval'] = [latest,now]
        out['reference_price'] = next(c['c'] for c in reversed(usable) if c['t']+15000 == latest)
        if not 0 <= now-latest <= 20000: reasons.append('closed_history_stale')
        if latest < t0: reasons.append('trigger_prefix_missing')
        # Trigger bar itself must be retained: its close anchors an empty prefix.
        relevant = [c for c in closed if finite(c.get('t')) and c['t'] >= t0-15000]
        times = [c['t'] for c in relevant]
        expected = list(range(t0-15000,latest,15000))
        if sorted(times) != expected: reasons.append('closed_prefix_gap_or_duplicate')
        if any(not valid_bar(c) or c['t']+15000 > now for c in relevant): reasons.append('invalid_closed_prefix')
    out['status'] = 'HELD_UNKNOWN' if reasons else 'ELIGIBLE_OBSERVED_PREFIX'
    return out

def retry_delay(value):
    """429 must never create negative/NaN/hot-loop pacing."""
    return max(1, float(value)) if finite(value) else 10
