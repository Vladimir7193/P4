"""Repeatable offline P2 QA. Run with project venv Python; requires Node+Playwright.

NODE_PATH may point to an external Playwright node_modules directory.
No production scanner, Bybit, Telegram or trade calls are made.
"""
import hashlib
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
env = dict(os.environ, PYTHON=sys.executable, UI_TEST_OUTPUT=str(qa / "screenshots"))
checks = []


def run(name, command):
    result = subprocess.run(command, cwd=root, env=env, capture_output=True,
                            text=True, timeout=120)
    text = result.stdout + result.stderr
    (qa / (name + ".log")).write_text(text, encoding="utf-8")
    counts = re.findall(r"(?:Ran\s+|\b)(\d+)\s+(?:tests|[^\n]*?checks passed)", text)
    checks.append({"name": name, "exit_code": result.returncode,
                   "reported_counts": [int(n) for n in counts], "log": name + ".log"})
    print(name, result.returncode, counts, flush=True)
    if result.returncode:
        print(text[-6000:], flush=True)


run("python", [sys.executable, "-m", "unittest", "discover", "-v"])
run("js-syntax", ["node", "--check", "wave-ui.js"])
for name in ("test_plan_tracker", "test_ui_release", "test_wave_levels_ui",
             "test_wave_tree_ui", "test_wave_context_ui"):
    run(name, ["node", name + ".cjs"])
with (qa / "offline-server.log").open("w", encoding="utf-8") as log:
    server = subprocess.Popen([sys.executable, "test_ui_server.py", "--port", "8877"],
                              cwd=root, env=env, stdout=log, stderr=log)
    try:
        for attempt in range(80):
            if server.poll() is not None:
                raise RuntimeError("Offline fixture failed to start; check port 8877")
            try:
                with urllib.request.urlopen("http://127.0.0.1:8877", timeout=1):
                    break
            except OSError:
                time.sleep(.25)
        else:
            raise RuntimeError("Offline fixture startup timed out")
        for name in ("test_ui", "test_wave_ui", "test_plan_ui", "test_p2_ui"):
            run(name, ["node", name + ".cjs"])
    finally:
        server.terminate()
        server.wait(timeout=10)
run("self-check", [sys.executable, "self_check.py"])
baseline = json.loads((qa / "step6-baseline-sha256.json").read_text(encoding="utf-8"))
protected = {}
changed = []
for name, digest in baseline.items():
    p = root / name
    same = p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == digest
    if not same:
        changed.append(name)
    if name.endswith(".bat") or name in {"engine.py", "divergence.py", "index.html",
                                        "plan-tracker.js", "requirements.txt"}:
        protected[name] = same
report = {
    "build": "1.3.1-p2-complete-bounded", "date": "2026-11-29",
    "scope": "P2 finite research grammar, alternatives, ranking, cross-timeframe annotations and UI",
    "environment": "Linux; synthetic closed candles; local offline Chromium",
    "checks": checks, "protected_files_unchanged": protected,
    "changed_existing_step6_files": changed,
    "fully_validated_elliott_models": False, "live_Bybit_tested": False,
    "Windows_BAT_executed": False, "Telegram_sent": False,
    "all_checks_passed": all(c["exit_code"] == 0 for c in checks) and all(protected.values()),
    "count_note": "self-check repeats Python suite; 24 pure-plan JS checks also run within Python. Do not sum as independent checks."
}
(root / "QA-P2-FINAL.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("all_checks_passed", report["all_checks_passed"], flush=True)
sys.exit(0 if report["all_checks_passed"] else 1)
