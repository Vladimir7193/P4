"""Offline environment and regression checks. Does not read user settings."""
import importlib.metadata
import json
from pathlib import Path
import platform
import socket
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone


def main():
    root = Path(__file__).resolve().parent
    report = {"time_utc": datetime.now(timezone.utc).isoformat(),
              "python": platform.python_version(), "system": platform.system(),
              "checks": {}, "note": "Offline only: no live-market, Telegram or BAT execution validation."}
    checks = report["checks"]
    checks["python_3_11_plus"] = sys.version_info >= (3, 11)
    try:
        report["aiohttp"] = importlib.metadata.version("aiohttp")
        checks["aiohttp"] = True
    except importlib.metadata.PackageNotFoundError:
        checks["aiohttp"] = False
    try:
        with tempfile.TemporaryDirectory(prefix="scanner-check-") as directory:
            folder = Path(directory) / "Проверка с пробелами"
            folder.mkdir()
            path = folder / "test.sqlite3"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE check_write(value TEXT)")
                db.execute("INSERT INTO check_write VALUES(?)", ("тест",))
                checks["sqlite_unicode_path"] = db.execute("SELECT value FROM check_write").fetchone()[0] == "тест"
    except Exception as exc:
        checks["sqlite_unicode_path"] = False
        report["filesystem_error_type"] = type(exc).__name__
    try:
        from server import bind_local
        with socket.socket() as occupied:
            occupied.bind(("127.0.0.1", 0))
            port = occupied.getsockname()[1]
            with bind_local(port) as other:
                checks["occupied_port_fallback"] = other.getsockname()[0] == "127.0.0.1" and other.getsockname()[1] != port
    except Exception as exc:
        checks["occupied_port_fallback"] = False
        report["port_error_type"] = type(exc).__name__
    result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-v"], cwd=root)
    checks["regression_tests"] = result.returncode == 0
    report["ok"] = all(checks.values())
    output = root / "diagnostics.json"
    try:
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nReport: {output.name} (contains no bot tokens or user settings)")
    except OSError:
        print("Cannot save diagnostics.json. Check folder permissions.")
        return 1
    for key, value in checks.items():
        print(f"{'PASS' if value else 'FAIL'} {key}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
