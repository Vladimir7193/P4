"""Offline UI fixture, NOT a market scanner. No Bybit/Telegram requests.

Run: python test_ui_server.py (then open http://127.0.0.1:8877).
All data and settings are synthetic and stored in a temporary directory.
"""
import argparse
import math
import tempfile
import time

from aiohttp import web
from engine import Candle, aggregate, entry_15s
from server import Scanner, application
from test_engine import entry_fixture


class FixtureScanner(Scanner):
    async def fetch_klines(self, symbol, interval="1", pages=1):
        return aggregate(self.minutes[symbol], int(interval), "epoch")[-200:]

    async def telegram(self, text):
        return "off", "ОФЛАЙН-ТЕСТ: сообщения не отправляются", 0


def make_fixture(directory):
    scanner = FixtureScanner(directory)
    now = int(time.time() * 1000)
    scanner.offset = 0
    scanner.last_sync = time.monotonic()
    scanner.last_scan = now
    scanner.boot = "ОФЛАЙН-ТЕСТ · синтетические данные"
    scanner.symbols = ["BTCUSDT", "ETHUSDT"]
    scanner.tickers = {s: {"turnover24h": str(1_000_000_000 / (i + 1))}
                       for i, s in enumerate(scanner.symbols)}
    end = now // 60000 * 60000 - 60000
    for index, symbol in enumerate(scanner.symbols):
        base = 100 + 100 * index
        scanner.minutes[symbol] = [
            Candle(end - (2999-i)*60000, base+math.sin(i/11)*4,
                   base+math.sin(i/11)*4+1, base+math.sin(i/11)*4-1,
                   base+math.sin((i+1)/11)*4, 100+i%40)
            for i in range(3000)]
        scanner.seconds[symbol] = [
            Candle(now//15000*15000-(500-i)*15000, base+math.sin(i/9),
                   base+math.sin(i/9)+.3, base+math.sin(i/9)-.3,
                   base+math.sin((i+1)/9), 10+i%8) for i in range(500)]
        scanner.context[symbol] = aggregate(scanner.minutes[symbol], 120, "epoch")
        scanner.ready.add(symbol)
        scanner.reasons[symbol] = "ОФЛАЙН-ТЕСТ: это не рыночные котировки и не сигнал"
    scanner.shards[0] = {"connected": True, "last": now, "symbols": scanner.symbols}
    # A synthetic archived signal exercises the same rendering as a real payload.
    bars, setup, rules = entry_fixture()
    signal, _ = entry_15s(bars, setup, rules)
    signal.update(symbol="BTCUSDT", setup_id="offline-ui-fixture")
    scanner.db.execute("INSERT INTO signals(symbol,setup_id,t,payload,delivery) VALUES(?,?,?,?,?)",
                       ("BTCUSDT", signal["setup_id"], signal["time"],
                        __import__('json').dumps(signal), "off"))
    scanner.db.commit()
    return scanner


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8877)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="scanner-ui-test-") as directory:
        scanner = make_fixture(directory)
        app = application(scanner)

        # The banner is inserted in the response, not in the production HTML.
        @web.middleware
        async def test_banner(request, handler):
            response = await handler(request)
            if request.path == "/" and response.content_type == "text/html":
                response.text = response.text.replace("<body>", "<body><div style='padding:12px;background:#713b12;color:white;font-weight:bold'>ОФЛАЙН-ТЕСТ ИНТЕРФЕЙСА — СИНТЕТИЧЕСКИЕ ДАННЫЕ, НЕ ТОРГОВАТЬ</div>")
                response.text = response.text.replace("'use strict';", "'use strict';window.__uiErrors=[];window.addEventListener('error',e=>window.__uiErrors.push(e.message));window.addEventListener('unhandledrejection',e=>window.__uiErrors.push(String(e.reason)));")
            return response

        app.middlewares.insert(0, test_banner)
        try:
            web.run_app(app, host="127.0.0.1", port=args.port, access_log=None)
        finally:
            scanner.db.close()
