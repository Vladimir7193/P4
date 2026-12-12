from causal_test_support import materialize
"""Offline regression tests for 1.2.2 runtime fixes. No exchange calls."""
import asyncio
import copy
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import server
from engine import Candle
from test_engine import entry_fixture


class RuntimeReleaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        with patch.object(server, 'ROOT', Path(self.temp.name)):
            self.s = server.Scanner(self.temp.name)

    async def asyncTearDown(self):
        await self.s.close()
        self.temp.cleanup()

    def prepare(self):
        s = self.s
        bars, setup, rules = entry_fixture()
        s.symbols = ['TESTUSDT']
        s.tickers['TESTUSDT'] = {'turnover24h':'1'}
        s.ready.add('TESTUSDT')
        s.seconds['TESTUSDT'] = bars
        s.now = lambda: bars[-1].t+18000
        s.offset = 0
        s.last_sync = time.monotonic()
        s.minutes['TESTUSDT'] = [Candle(780000,100,101,99,100,1)]
        s.config['rules'] = rules
        materialize(s, 'TESTUSDT')
        return bars,setup,rules

    async def test_clock_forward_jump_uses_corrected_boundary(self):
        s=self.s
        s.symbols=['TESTUSDT']
        s.offset=0
        response=MagicMock(status=200)
        response.json=AsyncMock(return_value={'retCode':0,'time':1000000})
        connection=MagicMock()
        connection.__aenter__=AsyncMock(return_value=response)
        connection.__aexit__=AsyncMock(return_value=False)
        s.session=MagicMock()
        s.session.get.return_value=connection
        s.session.close=AsyncMock()
        mono=time.monotonic()
        with patch.object(server.time,'time',return_value=4600), patch.object(server.time,'monotonic',return_value=mono):
            await s.get('/offline-fixture')
            self.assertEqual(s.now(),1000000)
            self.assertEqual(s.allowed_from['TESTUSDT'],1005000)
            s.now=lambda:1010000
            s.trade({'s':'TESTUSDT','T':1006000,'p':'100','v':'1'})
            self.assertIn(1005000,s.builders['TESTUSDT'])

    async def test_async_result_persists_once_without_blocking_loop(self):
        bars,setup,rules=self.prepare()
        s=self.s
        ticks=[]
        def calculate(*args):
            time.sleep(.10)
            result,reason=server.entry_15s(bars,setup,rules)
            return (('fixture',),setup,'fixture'),(setup,'fixture',result,reason)
        async def pulse():
            for _ in range(4):
                await asyncio.sleep(.01)
                ticks.append(time.monotonic())
        with patch.object(s,'calculate_snapshot',side_effect=calculate):
            await asyncio.gather(s.evaluate_async('TESTUSDT'),pulse())
            await s.evaluate_async('TESTUSDT')
        self.assertEqual(len(ticks),4)
        self.assertEqual(s.db.execute('SELECT COUNT(*) FROM signals').fetchone()[0],1)

    async def test_rule_change_while_calculating_cannot_emit(self):
        bars,setup,rules=self.prepare()
        s=self.s
        def calculate(*args):
            time.sleep(.05)
            result,reason=server.entry_15s(bars,setup,rules)
            return (('fixture',),setup,'fixture'),(setup,'fixture',result,reason)
        async def change():
            await asyncio.sleep(.01)
            s.config['rules']={**rules,'min_rr':999}
        with patch.object(s,'calculate_snapshot',side_effect=calculate):
            await asyncio.gather(s.evaluate_async('TESTUSDT'),change())
        self.assertEqual(s.db.execute('SELECT COUNT(*) FROM signals').fetchone()[0],0)
        self.assertIn('обновились',s.reasons['TESTUSDT'])

    async def test_reconnect_while_calculating_cannot_emit(self):
        bars,setup,rules=self.prepare()
        s=self.s
        def calculate(*args):
            time.sleep(.05)
            result,reason=server.entry_15s(bars,setup,rules)
            return (('fixture',),setup,'fixture'),(setup,'fixture',result,reason)
        async def reconnect():
            await asyncio.sleep(.01)
            s.invalidate_streams()
        with patch.object(s,'calculate_snapshot',side_effect=calculate):
            await asyncio.gather(s.evaluate_async('TESTUSDT'),reconnect())
        self.assertEqual(s.db.execute('SELECT COUNT(*) FROM signals').fetchone()[0],0)

    async def test_worker_survives_one_symbol_exception(self):
        s=self.s
        s.symbols=['BADUSDT','GOODUSDT']
        finished=asyncio.Event()
        async def evaluate(symbol, **kwargs):
            if symbol=='BADUSDT':
                raise ValueError('SECRET_MUST_NOT_BE_LOGGED')
            finished.set()
        s.evaluate_async=evaluate
        worker=asyncio.create_task(s.scan_worker())
        s.tasks.append(worker)
        s.queue_symbol('BADUSDT')
        s.queue_symbol('GOODUSDT')
        await asyncio.wait_for(finished.wait(),2)
        self.assertFalse(worker.done())
        self.assertEqual(s.runtime_errors,1)
        messages=str(s.db.execute('SELECT message FROM events').fetchall())
        self.assertNotIn('SECRET',messages)

    async def test_queue_deduplicates_symbols(self):
        self.s.queue_symbol('TESTUSDT')
        self.s.queue_symbol('TESTUSDT')
        self.assertEqual(self.s.scan_queue.qsize(),1)

    async def test_failed_task_is_visible_in_status(self):
        s=self.s
        async def failed():
            raise RuntimeError('controlled failure')
        s.finalizer_task=asyncio.create_task(failed())
        await asyncio.sleep(0)
        # Consume the exception as shutdown would; task remains visibly failed.
        self.assertIsInstance(s.finalizer_task.exception(),RuntimeError)
        state=s.status()
        self.assertFalse(state['diagnostics']['finalizer_ok'])
        self.assertIn('Ошибка',state['boot'])

    async def test_finalizer_survives_malformed_symbol(self):
        s=self.s
        s.now=lambda:100000
        s.offset=0
        s.last_sync=time.monotonic()
        s.builders={'BADUSDT':{60000:{'t':60000}},
                    'GOODUSDT':{60000:{'t':60000,'o':1,'h':2,'l':1,'c':2,'v':1}}}
        task=asyncio.create_task(s.finalizer())
        s.tasks.append(task)
        await asyncio.sleep(1.15)
        self.assertFalse(task.done())
        self.assertEqual(s.runtime_errors,1)
        self.assertEqual(len(s.seconds['GOODUSDT']),1)


if __name__=='__main__':
    unittest.main()
