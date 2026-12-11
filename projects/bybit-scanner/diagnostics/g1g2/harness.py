"""Execute unchanged selected Scanner methods, without importing server.py.

AST extraction verifies method source SHA in results. No class constructor,
background tasks, network, aiohttp, user settings or installed DB are touched.
This is method-level testing, NOT full Scanner/API/UI integration testing.
"""
import ast
import asyncio
import copy
import hashlib
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from engine import aggregate
from event_contract import freeze, digest
from mtf_liquidity import analyze_liquidity, CLOSE_GRACE_MS
from manual_timeframes import TF_LABELS

METHODS = ('freeze_event', 'record_manual_candidate', '_enrich_notification_liquidity')

def load_harness(root):
    text = (Path(root) / 'server.py').read_text()
    tree = ast.parse(text)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Scanner')
    ns = dict(asyncio=asyncio, copy=copy, json=json, aggregate=aggregate, freeze=freeze,
              digest=digest, analyze_liquidity=analyze_liquidity,
              CLOSE_GRACE_MS=CLOSE_GRACE_MS, TF_LABELS=TF_LABELS)
    hashes = {}
    for node in cls.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in METHODS:
            source = ast.get_source_segment(text, node)
            hashes[node.name] = hashlib.sha256(source.encode()).hexdigest()
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(Path(root)/'server.py'), 'exec'), ns)
    assert set(hashes) == set(METHODS)
    class Harness:
        now = lambda self: self.clock
        event = lambda self, message: None
        fetch_klines = None  # forbidden: tests must use cache or session=None
    for name in METHODS:
        setattr(Harness, name, ns[name])
    h = Harness()
    h.namespace = ns
    h.db = sqlite3.connect(':memory:')
    h.db.execute('CREATE TABLE manual_candidates(id INTEGER PRIMARY KEY,symbol,setup_id,t,payload,delivery)')
    h.db.execute('CREATE TABLE signals(id INTEGER PRIMARY KEY,symbol,setup_id,t,payload,delivery)')
    h.db.execute('CREATE TABLE observation_inputs(table_name,record_id,prefix)')
    h.minutes = {}; h.seconds = {}; h.mtf_bars = {}; h.liquidity_history = {}
    h.allowed_from = {}; h.market_observations = {}; h.symbols = ['TESTUSDT']
    h.session = None; h.implementation_hash = 'synthetic-harness-not-product-hash'
    return h, hashes
