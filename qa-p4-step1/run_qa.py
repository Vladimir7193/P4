"""Offline P4-step1 QA. Requires aiohttp, Node, Playwright + Chromium.

NODE_PATH may point to external node_modules. No live market or Telegram.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request

qa = Path(__file__).resolve().parent
root = qa.parent
env = dict(os.environ, PYTHON=sys.executable, UI_TEST_OUTPUT=str(qa / 'screenshots'))
checks = []


def run(name, command):
    r = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=120)
    text = r.stdout + r.stderr
    (qa / (name+'.log')).write_text(text, encoding='utf-8')
    counts = re.findall(r'(?:Ran\s+|\b)(\d+)\s+(?:tests|[^\n]*?checks passed)', text)
    checks.append({'name': name, 'exit_code': r.returncode, 'reported_counts': [int(x) for x in counts]})
    print(name, r.returncode, counts, flush=True)
    if r.returncode:
        print(text[-5000:], flush=True)


run('python', [sys.executable, '-m', 'unittest', 'discover', '-v'])
run('js-syntax', ['node', '--check', 'wave-ui.js'])
for name in ('test_plan_tracker', 'test_ui_release', 'test_wave_levels_ui',
             'test_wave_tree_ui', 'test_wave_context_ui', 'test_p3_ui', 'test_p4_ui'):
    run(name, ['node', name+'.cjs'])
with (qa / 'offline-server.log').open('w', encoding='utf-8') as log:
    server = subprocess.Popen([sys.executable, 'test_ui_server.py', '--port', '8877'], cwd=root, env=env, stdout=log, stderr=log)
    try:
        for attempt in range(80):
            if server.poll() is not None:
                raise RuntimeError('Offline fixture did not start')
            try:
                with urllib.request.urlopen('http://127.0.0.1:8877', timeout=1):
                    break
            except OSError:
                time.sleep(.25)
        else:
            raise RuntimeError('Offline fixture startup timed out')
        for name in ('test_ui', 'test_wave_ui', 'test_plan_ui', 'test_p2_ui', 'test_p3_browser', 'test_p4_browser'):
            run(name, ['node', name+'.cjs'])
    finally:
        server.terminate()
        server.wait(timeout=10)
run('self-check', [sys.executable, 'self_check.py'])
report = {'build': '1.3.1-p4-step1-price-evidence',
          'scope': 'P4 partial: OHLC definitions, provenance, reach versus observed intersection, unresolved balance',
          'environment': 'Linux, synthetic candles, offline Chromium', 'checks': checks,
          'all_checks_passed': all(c['exit_code'] == 0 for c in checks),
          'P4_complete': False, 'author_balance_recovered': False,
          'real_liquidity_observed': False, 'trade_tape_or_order_book_connected': False,
          'Windows_tested': False, 'live_Bybit_tested': False, 'Telegram_sent': False,
          'count_note': 'Self-check repeats Python; Python includes 24 pure-plan JS checks. Counts are not independent.'}
(root / 'QA-P4-STEP1.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
sys.exit(0 if report['all_checks_passed'] else 1)
