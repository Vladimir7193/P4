"""Unchanged public-capture economics formula; assumptions, not fills.
Source: public-capture-2026-12-12/replay_public.py at 34d482c.
"""
import math

def finite(x): return type(x) in (int, float) and math.isfinite(x)

def executable_rr(event, bid, ask, *, entry_fee_bps=0, exit_fee_bps=0, slippage_bps=0, min_rr=1.5):
    """Per-unit stable-quote convention; fees on actual scenario entry/exit notionals.
    Assumed adverse slippage separately moves entry, stop exit AND target exit.
    Does not model size, fills, funding, depth, partials, liquidation or market impact.
    """
    vals=[bid,ask,event.get('stop'),event.get('target'),entry_fee_bps,exit_fee_bps,slippage_bps,min_rr]
    if not all(finite(v) for v in vals) or min(bid,ask,event['stop'],event['target'])<=0:
        return {'state':'unknown','reason':'invalid_numeric'}
    if bid>ask:return {'state':'unknown','reason':'crossed_quote'}
    if min(entry_fee_bps,exit_fee_bps,slippage_bps,min_rr)<0 or slippage_bps>=10000:
        return {'state':'unknown','reason':'invalid_cost'}
    direction=event.get('direction'); sign=1 if direction=='long' else -1
    if direction not in ('long','short'):return {'state':'unknown','reason':'invalid_direction'}
    q=ask if sign==1 else bid; s=slippage_bps/10000
    fill=q*(1+sign*s); stop=event['stop']*(1-sign*s); target=event['target']*(1-sign*s)
    # Original levels must bracket current executable entry before exit modelling.
    if not (event['stop']<fill<event['target'] if sign==1 else event['target']<fill<event['stop']):
        return {'state':'rejected','reason':'entry_outside_frozen_levels','fill':fill}
    fees_stop=fill*entry_fee_bps/10000+stop*exit_fee_bps/10000
    fees_target=fill*entry_fee_bps/10000+target*exit_fee_bps/10000
    risk=sign*(fill-stop)+fees_stop; reward=sign*(target-fill)-fees_target
    if risk<=0:return {'state':'unknown','reason':'nonpositive_net_risk'}
    rr=reward/risk
    return {'state':'pass' if reward>0 and rr>=min_rr else 'rejected','reason':'min_rr' if rr<min_rr else 'meets_min_rr',
            'side':'ask' if sign==1 else 'bid','fill':fill,'stop_exit':stop,'target_exit':target,
            'net_risk':risk,'net_reward':reward,'net_rr':rr,'min_rr':min_rr,
            'entry_fee_bps':entry_fee_bps,'exit_fee_bps':exit_fee_bps,'adverse_slippage_bps_each_leg':slippage_bps}

