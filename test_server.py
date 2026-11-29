"""Offline scanner persistence, time-boundary, and local HTTP security tests."""
import copy
import asyncio
import json
import socket
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp.test_utils import TestClient, TestServer

import server
from engine import Candle
from test_engine import entry_fixture


class ScannerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.scanner = server.Scanner(self.temp.name)
        self.scanner.get = AsyncMock(side_effect=AssertionError("External REST forbidden"))
        self.scanner.session = None

    async def asyncTearDown(self):
        await self.scanner.close()
        self.temp.cleanup()

    async def test_legacy_settings_gain_defaults_without_changing_saved_choices(self):
        old = {"telegram_token": "123:LOCAL_TEST_ONLY", "telegram_chat_id": "12345",
               "scan_enabled": False, "rules": {"cci_period": 34, "pivot_7m": 3}}
        self.scanner.config_path.write_text(json.dumps(old), encoding='utf-8')
        loaded = server.load_config(self.scanner.config_path)
        self.assertEqual(loaded['telegram_token'], old['telegram_token'])
        self.assertFalse(loaded['scan_enabled'])
        self.assertEqual(loaded['rules']['cci_period'], 34)
        self.assertEqual(loaded['rules']['pivot_7m'], 3)
        self.assertEqual(loaded['rules']['divergence_mode'], 'price_waves')
        self.assertEqual(loaded['rules']['div_right'], 5)
        self.assertEqual(server.DEFAULT_CONFIG['rules']['cci_period'], 20)

    def prepared(self):
        s = self.scanner
        bars, setup, rules = entry_fixture()
        now = bars[-1].t+18000
        s.now = lambda: now
        s.offset = 0
        s.last_sync = time.monotonic()
        s.ready.add("TESTUSDT")
        s.symbols = ["TESTUSDT"]
        s.tickers["TESTUSDT"] = {"turnover24h": "100"}
        s.seconds["TESTUSDT"] = bars
        s.minutes["TESTUSDT"] = [Candle(now//60000*60000-60000, 100, 110, 90, 100)]
        s.current_setup = lambda symbol: (setup, "fixture", [])
        return s

    async def test_real_entry_persists_once_with_stable_id_across_restart(self):
        s = self.prepared()
        s.evaluate("TESTUSDT")
        s.evaluate("TESTUSDT")
        rows = s.db.execute("SELECT id,setup_id,payload FROM signals").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(json.loads(rows[0][2])["setup_id"], rows[0][1])
        stable = rows[0][0]
        reopened = server.Scanner(self.temp.name)
        try:
            self.assertEqual(reopened.db.execute("SELECT id FROM signals").fetchall(), [(stable,)])
            self.assertEqual(reopened.status()["signals"][0]["id"], stable)
        finally:
            await reopened.close()

    async def test_late_trade_deletes_finalized_bar_and_forces_new_boundary(self):
        s = self.scanner
        s.now = lambda: 100000
        s.allowed_from["TESTUSDT"] = 0
        s.put("TESTUSDT", 15, [Candle(60000, 100, 100, 100, 100)])
        s.builders["TESTUSDT"] = {90000: {"t": 90000}}
        s.trade({"s": "TESTUSDT", "T": 61000, "p": "101", "v": "1"})
        self.assertEqual(s.seconds["TESTUSDT"], [])
        self.assertIsNone(s.db.execute("SELECT t FROM candles WHERE tf=15").fetchone())
        self.assertNotIn("TESTUSDT", s.builders)
        self.assertEqual(s.allowed_from["TESTUSDT"], 105000)
        self.assertIn("Поздняя", s.reasons["TESTUSDT"])

    async def test_out_of_order_live_trade_corrects_open_close_without_rewriting_closed(self):
        s = self.scanner
        s.now = lambda: 70000
        s.allowed_from["TESTUSDT"] = 60000
        for timestamp, price in ((65000, 100), (62000, 99), (68000, 102)):
            s.trade({"s": "TESTUSDT", "T": timestamp, "p": str(price), "v": "2"})
        c = s.builders["TESTUSDT"][60000]
        self.assertEqual((c["o"], c["h"], c["l"], c["c"], c["v"]), (99, 102, 99, 102, 6))
        self.assertFalse(s.seconds)

    async def test_trade_at_exact_finalization_boundary_invalidates_closed_bucket(self):
        s = self.scanner
        s.now = lambda: 78000
        s.allowed_from["TESTUSDT"] = 0
        s.put("TESTUSDT", 15, [Candle(60000, 100, 100, 100, 100)])
        s.trade({"s": "TESTUSDT", "T": 61000, "p": "101", "v": "1"})
        self.assertEqual(s.seconds["TESTUSDT"], [],
                         "Finalizer closes at t+18000 <= now; late-print gate must use the same boundary")
        self.assertNotIn("TESTUSDT", s.builders)

    async def test_repaired_minute_content_invalidates_setup_cache(self):
        s = self.scanner
        symbol = "TESTUSDT"
        s.minutes[symbol] = [Candle(i*60000, 100, 101, 99, 100) for i in range(14)]
        with patch("server.setup_7m", side_effect=[({"id": "old"}, "old"), ({"id": "new"}, "new")]) as compute:
            self.assertEqual(s.current_setup(symbol)[0]["id"], "old")
            s.put(symbol, 60, [Candle(60000, 100, 150, 50, 120)])
            self.assertEqual(s.current_setup(symbol)[0]["id"], "new",
                             "Replacing OHLC content at unchanged length/end time must invalidate cached analysis")
            self.assertEqual(compute.call_count, 2)

    async def test_fetch_klines_excludes_current_and_safety_lag_bars(self):
        s = self.scanner
        s.now = lambda: 183000
        s.get = AsyncMock(return_value={"result": {"list": [
            [str(t), "1", "2", "0.5", "1.5", "3"] for t in (180000, 120000, 60000)]}})
        result = await s.fetch_klines("TESTUSDT")
        self.assertEqual([c.t for c in result], [60000, 120000])
        s.get.assert_awaited_once()

    async def test_stale_clock_or_future_15s_prevents_signal(self):
        s = self.prepared()
        s.last_sync = time.monotonic()-301
        s.evaluate("TESTUSDT")
        self.assertEqual(s.db.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 0)
        s.last_sync = time.monotonic()
        s.now = lambda: s.seconds["TESTUSDT"][-1].t
        s.evaluate("TESTUSDT")
        self.assertEqual(s.db.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 0)

    async def test_invalidated_stream_cannot_emit_from_old_fresh_window(self):
        s = self.prepared()
        s.invalidate_streams()
        s.evaluate("TESTUSDT")
        self.assertEqual(s.db.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 0,
                         "Stream invalidation must block entries until a new contiguous window forms")

    async def test_future_minute_history_cannot_authorize_entry(self):
        s = self.prepared()
        s.minutes["TESTUSDT"] = [Candle(s.now()+60000, 100, 110, 90, 100)]
        s.evaluate("TESTUSDT")
        self.assertEqual(s.db.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 0,
                         "An unclosed future minute must not pass the freshness gate")

    async def test_reconnect_blocks_entries_until_full_history_repair(self):
        s = self.prepared()
        symbol = "TESTUSDT"
        s.history_pending[symbol] = object()
        s.evaluate(symbol)
        self.assertEqual(s.db.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 0)
        s.fetch_klines = AsyncMock(return_value=s.minutes[symbol])
        await s.warm(symbol, repair=True)
        s.fetch_klines.assert_awaited_once_with(symbol, pages=3)
        self.assertNotIn(symbol, s.history_pending)
        s.evaluate(symbol)
        self.assertEqual(s.db.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 1)

    async def test_empty_history_does_not_mark_ready_or_clear_repair(self):
        s = self.scanner
        revision = s.history_pending["TESTUSDT"] = object()
        s.fetch_klines = AsyncMock(return_value=[])
        await s.warm("TESTUSDT", repair=True)
        self.assertNotIn("TESTUSDT", s.ready)
        self.assertIs(s.history_pending["TESTUSDT"], revision)

    async def test_reconnect_during_repair_requires_another_repair(self):
        s = self.scanner
        old = s.history_pending["TESTUSDT"] = object()

        async def fetch(*args, **kwargs):
            s.history_pending["TESTUSDT"] = object()
            return [Candle(60000, 1, 1, 1, 1)]

        s.fetch_klines = AsyncMock(side_effect=fetch)
        await s.warm("TESTUSDT", repair=True)
        self.assertIn("TESTUSDT", s.history_pending)
        self.assertIsNot(s.history_pending["TESTUSDT"], old)

    async def test_ws_subscribe_schedules_minute_repair(self):
        s = self.scanner
        ws = MagicMock()
        ws.send_json = AsyncMock()
        ws.__aiter__.return_value = [SimpleNamespace(type=server.aiohttp.WSMsgType.TEXT,
            data=json.dumps({"op": "subscribe", "success": True}))]
        connection = MagicMock()
        connection.__aenter__ = AsyncMock(return_value=ws)
        connection.__aexit__ = AsyncMock(return_value=False)
        s.session = MagicMock()
        s.session.ws_connect.return_value = connection
        s.session.close = AsyncMock()
        with patch("server.asyncio.sleep", side_effect=asyncio.CancelledError):
            with self.assertRaises(asyncio.CancelledError):
                await s.stream(0, ["TESTUSDT"])
        self.assertIn("TESTUSDT", s.history_pending)

    async def test_maintenance_repairs_fresh_tail_with_pending_gap(self):
        s = self.prepared()
        s.last_universe = s.now()
        s.history_pending["TESTUSDT"] = object()
        s.warm = AsyncMock()
        s.get = AsyncMock(return_value={})
        with patch("server.asyncio.sleep", side_effect=asyncio.CancelledError):
            with self.assertRaises(asyncio.CancelledError):
                await s.maintenance()
        s.warm.assert_awaited_once_with("TESTUSDT", repair=True)

    def universe_response(self, symbol):
        return [{"result": {"list": [{"symbol": symbol, "status": "Trading",
                    "contractType": "LinearPerpetual", "quoteCoin": "USDT"}]}},
                {"result": {"list": [{"symbol": symbol, "turnover24h": "100"}]}}]

    async def test_unchanged_universe_retries_failed_warmup(self):
        s = self.scanner
        s.symbols = ["TESTUSDT"]
        s.get = AsyncMock(side_effect=self.universe_response("TESTUSDT"))
        s.warm = AsyncMock()
        await s.refresh_universe()
        s.warm.assert_awaited_once_with("TESTUSDT")

    async def test_removed_universe_symbols_release_live_memory_but_keep_archive(self):
        s = self.prepared()
        s.evaluate("TESTUSDT")
        s.context["TESTUSDT"] = list(s.minutes["TESTUSDT"])
        s.history_pending["TESTUSDT"] = object()
        s.symbol_locks["TESTUSDT"] = asyncio.Lock()
        s.get = AsyncMock(side_effect=self.universe_response("NEWUSDT"))
        s.stream = AsyncMock()
        s.warm = AsyncMock()
        await s.refresh_universe()
        for mapping in (s.minutes, s.seconds, s.context, s.builders, s.allowed_from,
                        s.reasons, s.setup_cache, s.history_pending, s.symbol_locks):
            self.assertNotIn("TESTUSDT", mapping)
        self.assertNotIn("TESTUSDT", s.ready)
        self.assertEqual(s.db.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 1)

    async def test_retired_symbol_history_inflight_cannot_restore_memory(self):
        s = self.scanner
        s.symbols = ["TESTUSDT"]

        async def fetch(*args, **kwargs):
            s.symbols = []
            return [Candle(60000, 1, 1, 1, 1)]

        s.fetch_klines = AsyncMock(side_effect=fetch)
        await s.warm("TESTUSDT")
        self.assertNotIn("TESTUSDT", s.minutes)
        self.assertNotIn("TESTUSDT", s.ready)

    async def test_wall_clock_jump_blocks_signals_even_with_fresh_sync_age(self):
        s = self.prepared()
        s.clock_sample = (time.time()*1000-60000, time.monotonic())
        self.assertFalse(s.synchronized())
        s.evaluate("TESTUSDT")
        self.assertEqual(s.db.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 0)

    async def test_rest_clock_sync_uses_monotonic_duration_and_samples_wall_clock(self):
        s = self.scanner
        # Restore the real REST implementation, but replace its transport entirely.
        s.get = server.Scanner.get.__get__(s)
        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"retCode": 0, "time": 1000100})
        connection = MagicMock()
        connection.__aenter__ = AsyncMock(return_value=response)
        connection.__aexit__ = AsyncMock(return_value=False)
        s.session = MagicMock()
        s.session.get.return_value = connection
        s.session.close = AsyncMock()
        sampled = time.monotonic()
        with patch("server.time.monotonic", return_value=sampled), patch("server.time.time", return_value=1000):
            await s.get("/offline-fixture")
            self.assertTrue(s.synchronized())
        self.assertEqual(s.offset, 100)
        self.assertEqual(s.clock_sample, (1000000, sampled))

    async def test_wall_jump_during_rest_does_not_refresh_time_sync(self):
        s = self.scanner
        s.get = server.Scanner.get.__get__(s)
        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"retCode": 0, "time": 1000100})
        connection = MagicMock()
        connection.__aenter__ = AsyncMock(return_value=response)
        connection.__aexit__ = AsyncMock(return_value=False)
        s.session = MagicMock()
        s.session.get.return_value = connection
        s.session.close = AsyncMock()
        with patch("server.time.monotonic", return_value=time.monotonic()), patch("server.time.time", side_effect=[1000, 1060]):
            await s.get("/offline-fixture")
        self.assertIsNone(s.offset)
        self.assertEqual(s.last_sync, 0)

    async def test_future_trade_does_not_accumulate_unbounded_builders(self):
        s = self.scanner
        s.now = lambda: 70000
        s.allowed_from["TESTUSDT"] = 60000
        for i in range(100):
            s.trade({"s": "TESTUSDT", "T": 10**12+i*15000, "p": "100", "v": "1"})
        self.assertFalse(s.builders)


class BindingTests(unittest.TestCase):
    def test_occupied_preferred_port_falls_back_to_loopback_ephemeral(self):
        occupied = socket.socket()
        occupied.bind(("127.0.0.1", 0))
        occupied.listen(1)
        try:
            preferred = occupied.getsockname()[1]
            result = server.bind_local(preferred)
            try:
                self.assertEqual(result.getsockname()[0], "127.0.0.1")
                self.assertNotEqual(result.getsockname()[1], preferred)
                self.assertFalse(result.getblocking())
            finally:
                result.close()
        finally:
            occupied.close()


class HttpSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.scanner = server.Scanner(self.temp.name)
        self.scanner.get = AsyncMock(side_effect=AssertionError("External REST forbidden"))
        self.scanner.telegram = AsyncMock(side_effect=AssertionError("External Telegram forbidden"))
        self.scanner.config["telegram_token"] = "123456:TOP_SECRET_TEST_TOKEN"
        self.client = TestClient(TestServer(server.application(self.scanner)))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        await self.scanner.close()
        self.temp.cleanup()

    def auth(self):
        return {"X-Local-Token": self.scanner.csrf, "Origin": str(self.client.make_url("/")).rstrip("/")}

    async def test_settings_and_status_never_expose_bot_token(self):
        for route in ("/api/settings", "/api/status", "/api/export"):
            response = await self.client.get(route)
            self.assertEqual(response.status, 200)
            text = await response.text()
            self.assertNotIn("TOP_SECRET_TEST_TOKEN", text)
            if route.endswith("settings"):
                body = json.loads(text)
                self.assertEqual(body["telegram_token"], "")
                self.assertTrue(body["has_token"])
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    async def test_host_csrf_and_cross_origin_posts_rejected_without_mutation(self):
        cases = [
            {"Host": "attacker.example", **self.auth()},
            {"Host": "localhost.attacker.example", **self.auth()},
            {"Origin": "https://attacker.example", "X-Local-Token": self.scanner.csrf},
            {"Origin": "null", "X-Local-Token": self.scanner.csrf},
            {}, {"X-Local-Token": "incorrect"},
        ]
        for headers in cases:
            with self.subTest(headers={k: v for k, v in headers.items() if k != "X-Local-Token"}):
                response = await self.client.post("/api/settings", json={"scan_enabled": False}, headers=headers)
                self.assertEqual(response.status, 403)
                self.assertTrue(self.scanner.config["scan_enabled"])

    async def test_foreign_host_get_rejected_and_cross_origin_read_has_no_cors(self):
        response = await self.client.get("/api/settings", headers={"Host": "evil.example"})
        self.assertEqual(response.status, 403)
        response = await self.client.get("/api/settings", headers={"Origin": "https://evil.example"})
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    async def test_valid_save_keeps_token_and_invalid_values_are_atomic(self):
        token = self.scanner.config["telegram_token"]
        response = await self.client.post("/api/settings", json={"scan_enabled": False, "telegram_token": ""}, headers=self.auth())
        self.assertEqual(response.status, 200)
        self.assertEqual(self.scanner.config["telegram_token"], token)
        for bad in ({"rules": {"cci_period": 5.5}}, {"rules": {"min_rr": "nan"}},
                    {"scan_enabled": "true"}, {"rules": {"unknown": 10}}):
            before = copy.deepcopy(self.scanner.config)
            response = await self.client.post("/api/settings", json=bad, headers=self.auth())
            self.assertEqual(response.status, 400)
            self.assertEqual(self.scanner.config, before)

    async def test_non_object_json_and_bad_nested_settings_return_400_atomically(self):
        for route in ("/api/settings", "/api/context"):
            for bad in (None, [], "text", 42, True):
                before = copy.deepcopy(self.scanner.config)
                response = await self.client.post(route, data=json.dumps(bad),
                    headers={**self.auth(), "Content-Type": "application/json"})
                self.assertEqual(response.status, 400, (route, bad))
                self.assertEqual(self.scanner.config, before)
        for bad in ({"rules": []}, {"rules": None}, {"rules": {"pivot_7m": True}},
                    {"clear_token": "false"}):
            before = copy.deepcopy(self.scanner.config)
            response = await self.client.post("/api/settings", json=bad, headers=self.auth())
            self.assertEqual(response.status, 400)
            self.assertEqual(self.scanner.config, before)

    async def test_non_ascii_csrf_token_is_forbidden_not_server_error(self):
        headers = {**self.auth(), "X-Local-Token": "неверный"}
        response = await self.client.post("/api/settings", json={}, headers=headers)
        self.assertEqual(response.status, 403)

    async def test_divergence_settings_save_and_validation_atomic(self):
        rules = {"divergence_mode": "oscillator_pivots", "cci_source": "close",
                 "div_left": 3, "div_right": 5, "div_range_min": 4,
                 "div_range_max": 60, "div_show_hidden": True}
        response = await self.client.post('/api/settings', json={"rules": rules}, headers=self.auth())
        self.assertEqual(response.status, 200)
        for key, value in rules.items():
            self.assertEqual(self.scanner.config['rules'][key], value)
        for bad in ({"divergence_mode": "other"}, {"cci_source": "other"},
                    {"div_left": True}, {"div_right": 1.5}, {"div_show_hidden": 1},
                    {"div_range_min": 61}, {"div_range_max": 3}):
            before = copy.deepcopy(self.scanner.config)
            response = await self.client.post('/api/settings', json={"rules": bad}, headers=self.auth())
            self.assertEqual(response.status, 400)
            self.assertEqual(before, self.scanner.config)

    async def test_chart_includes_independent_divergences_and_cci_metadata(self):
        self.scanner.symbols = ['TESTUSDT']
        response = await self.client.get('/api/charts?symbol=TESTUSDT')
        self.assertEqual(response.status, 200)
        body = await response.json()
        self.assertEqual(body['divergence_mode'], 'price_waves')
        self.assertEqual(body['cci_source'], 'hlc3')
        self.assertEqual(body['divergences7'], [])

    async def test_retired_context_request_does_not_repopulate_cache(self):
        self.scanner.symbols = ["TESTUSDT"]

        async def fetch(*args, **kwargs):
            self.scanner.symbols = []
            return [Candle(0, 1, 1, 1, 1)]

        self.scanner.fetch_klines = AsyncMock(side_effect=fetch)
        response = await self.client.post("/api/context", json={"symbol": "TESTUSDT"}, headers=self.auth())
        self.assertEqual(response.status, 404)
        self.assertNotIn("TESTUSDT", self.scanner.context)


if __name__ == "__main__":
    unittest.main()
