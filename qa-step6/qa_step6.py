"""Repeatable offline QA; usage: python qa_step6.py PROJECT PYTHON NODE_MODULES."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request

root = Path(sys.argv[1]).resolve()
python = sys.argv[2]
env = dict(os.environ, PYTHON=python, NODE_PATH=sys.argv[3],
           UI_TEST_OUTPUT=str(root / 'qa-step6' / 'screenshots'))
qa = root / 'qa-step6'
qa.mkdir(exist_ok=True)
checks = []


def run(name, command):
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=90)
    text = result.stdout + result.stderr
    (qa / (name+'.log')).write_text(text, encoding='utf-8')
    counts = re.findall(r'(?:Ran\s+|\b)(\d+)\s+(?:tests|[^\n]*?checks passed)', text)
    checks.append(dict(command=command, exit_code=result.returncode,
                       reported_counts=[int(n) for n in counts], log=name+'.log'))
    print(name, result.returncode, counts, flush=True)
    if result.returncode:
        print(text[-6000:], flush=True)


run('python', [python, '-m', 'unittest', 'discover', '-v'])
for name in ('test_plan_tracker', 'test_ui_release', 'test_wave_levels_ui', 'test_wave_tree_ui'):
    run(name, ['node', name+'.cjs'])
with (qa / 'offline-server.log').open('w') as log:
    server = subprocess.Popen([python, 'test_ui_server.py', '--port', '8877'], cwd=root,
                              env=env, stdout=log, stderr=log)
    try:
        for attempt in range(60):
            if server.poll() is not None:
                raise RuntimeError('offline fixture failed to start')
            try:
                with urllib.request.urlopen('http://127.0.0.1:8877', timeout=1):
                    break
            except Exception:
                time.sleep(.25)
        else:
            raise RuntimeError('offline fixture startup timed out')
        for name in ('test_plan_ui', 'test_ui', 'test_wave_ui'):
            run(name, ['node', name+'.cjs'])
    finally:
        server.terminate()
        server.wait(timeout=10)
run('self-check', [python, 'self_check.py'])
intentional = {'wave_analysis.py', 'wave-ui.js', 'test_wave_leading.py',
               'test_wave_tree_ui.cjs', 'test_wave_ui.cjs', 'SHA256SUMS.txt',
               'REMAINING-WORK-RU.md', 'START-NEXT-SESSION-RU.md',
               'PLAN-NEXT-IMPLEMENTATION-RU.md'}
protected = {}
changed = []
for line in (qa / 'baseline-sha256.txt').read_text().splitlines():
    digest, name = line.split('  ', 1)
    name = name.removeprefix('./')
    same = hashlib.sha256((root/name).read_bytes()).hexdigest() == digest
    if not same:
        changed.append(name)
    if name not in intentional:
        protected[name] = same
report = dict(build='1.3.1-leading-grammar-step6', date='2026-11-29',
              scope='synthetic/local-only; no live Bybit, Telegram, trades or Windows validation',
              baseline_python_tests=170, checks=checks,
              protected_files_unchanged=protected, changed_existing_files=changed,
              source='source-evidence/LEADING-EXPANDING-53535-STEP6-RU.md',
              video_semantic_review_completed=False,
              fully_validated_elliott_models=False,
              all_checks_passed=all(c['exit_code'] == 0 for c in checks) and all(protected.values()))
(root/'QA-LEADING-GRAMMAR-STEP6.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
print('all_checks_passed', report['all_checks_passed'], flush=True)
sys.exit(0 if report['all_checks_passed'] else 1)
