"""Offline tests only. Never contact Telegram or the private proxy."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp.test_utils import TestClient, TestServer
import server


class ProxyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.scanner = server.Scanner(self.temp.name)
        self.client = TestClient(TestServer(server.application(self.scanner)))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        await self.scanner.close()
        self.temp.cleanup()

    async def save(self, body):
        return await self.client.post('/api/settings', json=body, headers={
            'X-Local-Token': self.scanner.csrf,
            'Origin': str(self.client.make_url('/')).rstrip('/')})

    async def test_save_redacts_preserves_and_clears(self):
        proxy = 'http://fixture:PRIVATE_PROXY_PASS@127.0.0.1:9999'
        self.assertEqual((await self.save({'telegram_proxy': proxy})).status, 200)
        for route in ('/api/settings', '/api/status', '/api/export'):
            response = await self.client.get(route)
            self.assertNotIn('PRIVATE_PROXY_PASS', await response.text())
        body = await (await self.client.get('/api/settings')).json()
        self.assertTrue(body['has_proxy'])
        self.assertEqual(body['telegram_proxy'], '')
        await self.save({'telegram_proxy': ''})
        self.assertEqual(self.scanner.config['telegram_proxy'], proxy)
        await self.save({'clear_proxy': True})
        self.assertEqual(self.scanner.config['telegram_proxy'], '')
        self.assertEqual(server.load_config(self.scanner.config_path)['telegram_proxy'], '')

    async def test_bad_proxy_is_rejected_atomically(self):
        for bad in (None, 4, True, 'socks5://host:1000', 'http://',
                    'http://host:99999', 'http://host:0', 'http://host:bad',
                    'http://host/path', 'http://host?secret=x', 'http://a b:90'):
            before = copy.deepcopy(self.scanner.config)
            response = await self.save({'telegram_proxy': bad, 'scan_enabled': False})
            self.assertEqual(response.status, 400, bad)
            self.assertEqual(before, self.scanner.config)
        self.assertEqual((await self.save({'clear_proxy': 'yes'})).status, 400)

    async def test_telegram_uses_proxy_and_separate_auth(self):
        s = self.scanner
        s.config.update(telegram_token='123:FIXTURE', telegram_chat_id='123',
                        telegram_proxy='http://fixture:p%40ss@127.0.0.1:9999')
        response = MagicMock()
        response.json = AsyncMock(return_value={'ok': True})
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=response)
        context.__aexit__ = AsyncMock(return_value=False)
        s.session = MagicMock()
        s.session.close = AsyncMock()
        s.session.post.return_value = context
        self.assertEqual((await s.telegram('offline'))[0], 'sent')
        kwargs = s.session.post.call_args.kwargs
        self.assertEqual(kwargs['proxy'], 'http://127.0.0.1:9999')
        self.assertEqual(kwargs['proxy_auth'].login, 'fixture')
        self.assertEqual(kwargs['proxy_auth'].password, 'p@ss')
        s.config['telegram_proxy'] = ''
        await s.telegram('offline direct')
        self.assertNotIn('proxy', s.session.post.call_args.kwargs)

    async def test_failure_does_not_leak_or_fall_back(self):
        s = self.scanner
        s.config.update(telegram_token='123:FIXTURE', telegram_chat_id='123')
        s.session = MagicMock()
        s.session.close = AsyncMock()
        s.session.post.side_effect = RuntimeError('SENSITIVE_PROXY_SECRET')
        result = await s.telegram('offline')
        self.assertEqual(result[0], 'unknown')
        self.assertNotIn('SENSITIVE', str(result))
        self.assertEqual(s.session.post.call_count, 1)

    async def test_private_preset_migrates_only_once(self):
        root = Path(self.temp.name)
        preset = root / 'telegram-proxy.private.json'
        proxy = 'http://fixture:password@127.0.0.1:9000'
        preset.write_text(json.dumps({'telegram_proxy': proxy}))
        config = root / 'legacy.json'
        config.write_text(json.dumps({'telegram_token': '123:KEEP', 'rules': {'cci_period': 34}}))
        with patch.object(server, 'ROOT', root):
            loaded = server.load_config(config)
            self.assertEqual(loaded['telegram_proxy'], proxy)
            self.assertEqual(loaded['telegram_token'], '123:KEEP')
            self.assertEqual(loaded['rules']['cci_period'], 34)
            loaded['telegram_proxy'] = ''
            config.write_text(json.dumps(loaded))
            self.assertEqual(server.load_config(config)['telegram_proxy'], '')


if __name__ == '__main__':
    unittest.main()
