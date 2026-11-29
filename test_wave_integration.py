"""Offline API tests, no exchange or Telegram traffic."""
import copy
import json
import tempfile
import unittest
from aiohttp.test_utils import TestClient, TestServer
from engine import Candle, analogs
from server import application, aggregate_seconds_30
from test_ui_server import make_fixture


class WaveAPITests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.scanner = make_fixture(self.folder.name)
        self.client = TestClient(TestServer(application(self.scanner)))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        self.scanner.db.close()
        self.folder.cleanup()

    async def test_all_timeframes_closed_confirmation_and_rules_unchanged(self):
        config = copy.deepcopy(self.scanner.config)
        response = await self.client.get('/api/charts?symbol=BTCUSDT')
        self.assertEqual(response.status, 200)
        data = await response.json()
        self.assertFalse(data['analysis_is_signal'])
        self.assertEqual(set(data['analysis']), {'120','7','1','15s','30s'})
        for tf, result in data['analysis'].items():
            self.assertIn('analogs', result)
            self.assertIn('zones', result)
            self.assertTrue(all(p['confirmed_at'] <= result['summary']['as_of'] for p in result['patterns']))
            self.assertLessEqual(result['summary']['bars_analyzed'], 500)
        json.dumps(data, allow_nan=False)
        self.assertEqual(config, self.scanner.config)
        again = await (await self.client.get('/api/charts?symbol=BTCUSDT')).json()
        self.assertEqual(data['analysis'], again['analysis'])
        self.assertEqual(len(self.scanner.chart_analysis_cache), 1)

    async def test_repair_same_timestamp_and_anchor_invalidate_cache(self):
        await self.client.get('/api/charts?symbol=BTCUSDT')
        key = next(iter(self.scanner.chart_analysis_cache))
        bars = self.scanner.minutes['BTCUSDT']
        c = bars[-1]
        bars[-1] = Candle(c.t,c.o,c.h+1,c.l,c.c,c.v)
        self.assertEqual((await self.client.get('/api/charts?symbol=BTCUSDT')).status, 200)
        new = next(iter(self.scanner.chart_analysis_cache))
        self.assertNotEqual(new, key)
        self.scanner.config['rules']['anchor_7m'] = 'epoch'
        await self.client.get('/api/charts?symbol=BTCUSDT')
        self.assertNotEqual(next(iter(self.scanner.chart_analysis_cache)), new)

    async def test_script_unknown_symbol_and_empty_feed(self):
        response = await self.client.get('/wave-ui.js')
        self.assertEqual(response.status, 200)
        self.assertIn('drawWaveAnalysis', await response.text())
        self.assertEqual((await self.client.get('/api/charts?symbol=UNKNOWN')).status, 404)
        self.scanner.minutes['BTCUSDT'] = []
        self.scanner.seconds['BTCUSDT'] = []
        self.scanner.context['BTCUSDT'] = []
        data = await (await self.client.get('/api/charts?symbol=BTCUSDT')).json()
        self.assertTrue(all(not a['patterns'] for a in data['analysis'].values()))

    async def test_plan_script_served_and_loaded_before_wave_ui(self):
        response = await self.client.get('/plan-tracker.js')
        self.assertEqual(response.status, 200)
        self.assertIn('const PlanTracker', await response.text())
        html = await (await self.client.get('/')).text()
        self.assertLess(html.index('src="/plan-tracker.js"'), html.index('src="/wave-ui.js"'))
        self.assertEqual((await self.client.get('/plan-tracker.js', headers={'Host': 'evil.example'})).status, 403)


class AggregationAndAnalogsTests(unittest.TestCase):
    def test_no_manufactured_half_minute(self):
        bars = [Candle(t,1,2,0,1) for t in (0,15000,60000)]
        self.assertEqual([c.t for c in aggregate_seconds_30(bars)], [0])

    def test_analogs_support_every_interval_without_future_leak(self):
        import math
        for step in (15000,30000,60000,420000,7200000):
            bars = [Candle(i*step,100,103,97,100+math.sin(i/4)) for i in range(180)]
            matches = analogs(bars,step=step)
            self.assertTrue(matches)
            self.assertTrue(all(m['end']+8*step < bars[-24].t for m in matches))
            broken = list(bars)
            c = broken[-5]
            broken[-5] = Candle(c.t+1,c.o,c.h,c.l,c.c)
            self.assertEqual(analogs(broken,step=step), [])


if __name__ == '__main__':
    unittest.main()
