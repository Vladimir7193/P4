"""Compare the unchanged decision surface against a separately extracted ZIP.
Usage: python verify_invariance.py /absolute/path/to/baseline/engine.py
Synthetic/prefix checks, not historical performance or live replay.
"""
import copy
from dataclasses import replace
import importlib.util
import hashlib
import json
from pathlib import Path
import random
import sys
import engine
from test_engine import entry_fixture
from test_engine_release import positive_history, complete_market, ACTUAL_SAVED_RULES

spec = importlib.util.spec_from_file_location('baseline_engine',sys.argv[1])
baseline = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = baseline
spec.loader.exec_module(baseline)
counts={'entry_comparisons':0,'positive_entries':0,'setup_comparisons':0,'full_prefix_comparisons':0,'frozen_prefix_checks':0}

def compare(bars,setup,rules):
    before = baseline.entry_15s(bars,copy.deepcopy(setup),copy.deepcopy(rules))
    after = engine.entry_15s(bars,copy.deepcopy(setup),copy.deepcopy(rules))
    stripped = copy.deepcopy(after[0])
    if stripped: stripped.pop('trigger_evidence',None)
    assert before == (stripped,after[1])
    counts['entry_comparisons']+=1
    counts['positive_entries']+=bool(before[0])
    return after

for direction in ('long','short'):
    bars,setup,rules=entry_fixture(direction)
    for prefix in range(len(bars)+1):
        compare(bars[:prefix],setup,rules)
    for pivot in (1,2,3):
      for local in (False,True):
       for strict in (False,True):
        for rr in (0,1.5,3,10):
         for stop in (0,.15,.5):
          modified={**rules,'pivot_15s':pivot,'require_local_five':local,'p3_strict':strict,'min_rr':rr,'stop_atr':stop}
          compare(bars,setup,modified)
    rng=random.Random(217)
    for _ in range(200):
        size=rng.randint(2,100)
        prices=[100+rng.uniform(-20,20) for _ in range(size)]
        sample=[engine.Candle(i*15000,p,p+.1,p-.1,p,1) for i,p in enumerate(prices)]
        compare(sample,setup,{**rules,'require_local_five':False})
    for midnight in (False,True):
      history=positive_history(direction,midnight=midnight)
      for prefix in range(1,len(history)+1):
       for r in (rules,ACTUAL_SAVED_RULES):
        assert baseline.setup_7m(history[:prefix],r) == engine.setup_7m(history[:prefix],r)
        counts['setup_comparisons']+=1
      minute,fine=complete_market(direction,midnight)
      # Sequential fixed closed prefixes of complete synthetic detector market.
      for n in range(1,len(fine)+1):
        if n%28 and n < len(fine)-65: continue
        decision=fine[n-1].t+15000
        available=[c for c in minute if c.t+60000<=decision]
        old_setup=baseline.setup_7m(baseline.aggregate(available,7,rules['anchor_7m']),rules)
        new_setup=engine.setup_7m(engine.aggregate(available,7,rules['anchor_7m']),rules)
        assert old_setup==new_setup
        compare(fine[:n],old_setup[0],rules)
        counts['full_prefix_comparisons']+=1
    frozen=engine.entry_15s(bars,setup,rules)
    future=bars+[replace(bars[-1],t=bars[-1].t+15000,c=300,h=301)]
    assert engine.entry_15s(future[:len(bars)],setup,rules)==frozen
    counts['frozen_prefix_checks']+=1
print(json.dumps({'result':'PASS','sources': {
    'baseline_engine': {'path': str(Path(baseline.__file__).resolve()), 'sha256': hashlib.sha256(Path(baseline.__file__).read_bytes()).hexdigest()},
    'current_engine': {'path': str(Path(engine.__file__).resolve()), 'sha256': hashlib.sha256(Path(engine.__file__).read_bytes()).hexdigest()},
    'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}, 'scope':'synthetic invariance only; original fields and rejection reasons identical after removing added evidence','counts':counts},indent=2))
