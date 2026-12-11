"""Offline synthetic tests. No exchange/Telegram/proxy access."""
import asyncio
import copy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
import server
from event_contract import digest, percentiles
import test_manual_candidates as fixture_module


class ObservationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await fixture_module.ManualCandidateTests.asyncSetUp(self)

    async def asyncTearDown(self):
        await fixture_module.ManualCandidateTests.asyncTearDown(self)

    async def send(self):
        with patch('server.asyncio.sleep', new=AsyncMock()):
            await self.s.notify_manual_candidate()

    def events(self, table='manual_candidates'):
        return self.s.records(table)

    def journal(self, kind):
        return [j for j in self.s.latency_report()['journal'] if j['kind'] == kind]

    def create(self):
        self.s.evaluate('EULUSDT')
        return self.events()[0]

    async def test_new_types_evidence_and_frozen_hash(self):
        c = self.create()
        b = self.events('signals')[0]
        self.assertEqual(c['event_type'], 'manual_candidate')
        self.assertNotIn('entry', c)
        self.assertFalse(c['entry_confirmed'])
        self.assertEqual(b['event_type'], 'baseline_code_entry')
        self.assertEqual(b['provenance']['rules_hash'], digest(b['rules']))
        self.assertIsNone(b['provenance']['actual_fill'])
        self.assertIsNone(b['observed_times']['exchange_event_at'])
        self.assertIsNone(b['observed_times']['received_at'])
        self.assertEqual(b['observed_times']['bar_close_at'], b['time'])
        self.assertIn('fresh_close_cross', b['trigger_evidence']['reason_codes'])
        line = b['trigger_evidence']['local_line']
        self.assertEqual(line['available_at'], [a['confirmed_at']+15000 for a in line['anchors']])
        self.assertIsNone(b['price_semantics']['executable_entry'])

    async def test_legacy_unknown_no_reconstruction_or_db_mutation(self):
        for table in ('signals','manual_candidates'):
            payload = {'symbol':'OLD','setup_id':'old','time':1,'rules':{'p3_strict':False}}
            raw = json.dumps(payload)
            self.s.db.execute(f'INSERT INTO {table}(symbol,setup_id,t,payload,delivery) VALUES(?,?,?,?,?)', ('OLD','old',1,raw,'off'))
            self.s.db.commit()
            e = self.events(table)[0]
            self.assertEqual(e['schema_version'],'legacy_unknown')
            self.assertIsNone(e['trigger_evidence'])
            self.assertIsNone(e['provenance']['rules_hash'])
            self.assertTrue(all(x is None for x in e['observed_times'].values()))
            self.assertIsNone(e['assessments']['p3']['value'])
            self.assertEqual(self.s.db.execute(f'SELECT payload FROM {table}').fetchone()[0], raw)

    async def test_api_ui_exports_share_projection(self):
        self.create()
        await self.send()
        req = SimpleNamespace(app={'scanner':self.s})
        exported = json.loads((await server.export_events(req)).text)
        status = self.s.status()
        self.assertEqual(exported['manual_candidates'], status['manual_candidates'])
        self.assertEqual(exported['signals'], status['signals'])
        self.assertEqual(json.loads((await server.export(req)).text), exported['signals'])
        latency = json.loads((await server.export_latency(req)).text)
        self.assertEqual(latency['events'][1]['notification']['api_acceptance'], 'accepted')
        self.assertEqual(self.events()[0]['notification']['status'], 'api_accepted')
        self.assertEqual(self.events()[0]['notification']['human_delivery'], 'unknown')
        self.assertIn('notificationLabel', (server.ROOT/'index.html').read_text())

    async def test_429_then_success_retains_both_attempts_and_retry(self):
        self.create()
        self.s.telegram.side_effect = [('pending','rate limit',7),('sent','accepted',0)]
        await self.send()
        self.assertEqual(self.events()[0]['delivery'], 'pending')
        await self.send()
        attempts = self.journal('send_finished')
        self.assertEqual([j['state'] for j in attempts], ['pending','sent'])
        self.assertEqual(attempts[0]['outcome'], 'override_result_uninstrumented')
        self.assertEqual(attempts[0]['retry_after_s'], 7)
        self.assertIsNone(attempts[0]['telegram_ack_at'])
        self.assertIsNotNone(attempts[1]['telegram_ack_at'])
        self.assertEqual(len(self.journal('send_started')),2)
        self.assertEqual(self.s.latency_report()['summary']['attempt_duration']['n'],2)

    async def test_failures_and_unknown_do_not_create_ack(self):
        for state in ('failed','unknown'):
            with self.subTest(state=state):
                self.setup['id'] = 'case:'+state
                c = self.create()
                self.s.telegram.return_value = (state,'safe reason',0)
                await self.send()
                self.assertEqual(self.events()[-1]['notification']['api_acceptance'],'unknown')
                self.assertIsNone(self.journal('send_finished')[-1]['telegram_ack_at'])

    async def test_restart_sending_unknown_preserves_metadata(self):
        c = self.create()
        for table in ('signals','manual_candidates'):
            self.s.db.execute(f"UPDATE {table} SET delivery='sending'")
        self.s.db.commit()
        reopened = server.Scanner(self.temp.name)
        try:
            e = reopened.records('manual_candidates')[0]
            self.assertEqual(e['delivery'],'unknown')
            self.assertEqual(e['notification']['api_acceptance'],'unknown')
            self.assertEqual(e['provenance'],c['provenance'])
            self.assertTrue(any(j['kind']=='notification_transition' and j.get('current')=='unknown' for j in reopened.latency_report()['journal']))
        finally:
            await reopened.close()

    async def test_crash_after_durable_ack_before_delivery_update(self):
        c = self.create()
        self.s.db.execute("UPDATE manual_candidates SET delivery='sending'")
        self.s.db.commit()
        await self.s.observed_telegram(c,'manual_candidates',c['id'],'synthetic')
        reopened = server.Scanner(self.temp.name)
        try:
            e = reopened.records('manual_candidates')[0]
            self.assertEqual(e['delivery'],'unknown')  # original recovery policy unchanged
            self.assertEqual(e['notification']['status'],'api_accepted')
            self.assertEqual(e['notification']['lifecycle_status'],'acceptance_unknown')
            self.assertEqual(e['notification']['acceptance_provenance'],'durable_attempt_journal')
        finally:
            await reopened.close()

    async def test_input_snapshot_hash_and_history_immutable(self):
        c = self.create()
        req = SimpleNamespace(app={'scanner':self.s})
        evidence = json.loads((await server.export_evidence(req)).text)['inputs']
        self.assertEqual(len(evidence),2)
        stored = next(e for e in evidence if e['table']=='manual_candidates')
        self.assertEqual(digest(stored['input_prefix']),c['provenance']['input_prefix_hash'])
        self.s.minutes['EULUSDT'] = []
        self.s.seconds['EULUSDT'] = []
        self.s.config['rules']['p3_strict']=True
        self.assertEqual(self.events()[0], c)
        self.assertEqual(json.loads((await server.export_evidence(req)).text)['inputs'],evidence)

    async def test_enrichment_failure_records_end_without_blocking(self):
        c = self.create()
        self.s.session = AsyncMock()
        self.s.fetch_klines = AsyncMock(side_effect=TimeoutError('must not be stored'))
        data = json.loads(self.s.db.execute('SELECT payload FROM manual_candidates').fetchone()[0])
        await self.s.enrich_notification_liquidity(data,'manual_candidates',c['id'])
        self.assertEqual(data['mtf_liquidity']['status'],'unavailable')
        self.assertEqual(len(self.journal('enrichment_finished')),1)
        self.assertNotIn('must not be stored',json.dumps(self.s.latency_report()))
        self.assertEqual(self.events()[0]['delivery'],'pending')

    async def test_cancelled_attempt_not_auto_retried(self):
        c = self.create()
        self.s.telegram.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.s.observed_telegram(c,'manual_candidates',c['id'],'synthetic')
        self.assertEqual(len(self.journal('send_interrupted')),1)
        self.assertEqual(len(self.journal('send_finished')),0)

    async def test_negative_wall_deltas_not_silently_zeroed(self):
        self.create()
        self.clock -= 100000
        c = self.events()[0]
        await self.s.observed_telegram(c,'manual_candidates',c['id'],'synthetic')
        summary = self.s.latency_report()['summary']
        self.assertGreater(summary['negative_wall_clock_deltas_excluded'],0)
        self.assertEqual(summary['queue_to_attempt']['n'],0)

    async def test_terminal_statuses_project_without_fill(self):
        c = self.create()
        for state, status in [('expired','expired'),('revoked','revoked'),('p3_filtered','experimental_p3_filtered'),('sent_revoked','api_accepted_revoked')]:
            self.s.db.execute('UPDATE manual_candidates SET delivery=? WHERE id=?',(state,c['id']))
            self.s.db.commit()
            n = self.events()[0]['notification']
            self.assertEqual(n['status'], status)
            self.assertEqual(n['execution'],'unknown')

    async def test_real_telegram_method_mocked_transport_acceptance_429_timeout(self):
        self.s.config['telegram_token']='dummy-offline-token'
        self.s.config['telegram_chat_id']='dummy'
        class Response:
            status=200
            def __init__(self, body): self.body=body
            async def __aenter__(self): return self
            async def __aexit__(self,*args): pass
            async def json(self,**kwargs): return self.body
        class Session:
            def __init__(self, body): self.body=body
            def post(self,*args,**kwargs):
                if isinstance(self.body,Exception): raise self.body
                return Response(self.body)
            async def close(self): pass
        for body, expected in [({'ok':True},'sent'),({'ok':False,'error_code':429,'parameters':{'retry_after':13}},'pending'),({'ok':False,'error_code':403},'failed'),(TimeoutError('dummy-offline-token'),'unknown')]:
            self.s.session=Session(body)
            state,detail,retry=await server.Scanner.telegram(self.s,'offline')
            self.assertEqual(state,expected)
            self.assertNotIn('dummy-offline-token',detail)
            if state=='pending': self.assertEqual(retry,13)

    async def test_local_configuration_failure_not_api_request(self):
        c = self.create()
        self.s.telegram = server.Scanner.telegram.__get__(self.s)
        self.s.config['telegram_token']=''
        self.s.config['telegram_chat_id']=''
        await self.send()
        attempt = self.journal('send_finished')[-1]
        self.assertEqual(attempt['outcome'],'local_configuration_error')
        self.assertIsNone(attempt['transport']['request_started_at'])
        self.assertIsNone(attempt['telegram_ack_at'])
        self.assertEqual(self.events()[0]['notification']['status'],'send_failed')
        self.assertEqual(self.s.latency_report()['summary']['api_request_duration']['n'],0)

    async def test_deleted_row_cannot_inherit_old_ack_or_inputs(self):
        c = self.create()
        await self.send()
        self.s.db.execute('DELETE FROM manual_candidates')
        self.s.db.commit()
        self.assertEqual(self.s.db.execute("SELECT count(*) FROM observation_inputs WHERE table_name='manual_candidates'").fetchone()[0],0)
        self.setup['id'] += ':replacement'
        replacement = self.create()
        self.assertEqual(replacement['id'],c['id'])  # SQLite reuses the now-empty table's id
        self.assertEqual(replacement['notification']['api_acceptance'],'unknown')
        self.assertIsNone(replacement['notification']['last_attempt'])

    async def test_loopback_http_exports_only_no_external_services(self):
        from aiohttp.test_utils import TestClient, TestServer
        self.create()
        async with TestClient(TestServer(server.application(self.s))) as client:
            for route, key in [('/api/events-export','signals'),('/api/latency-export','journal'),('/api/evidence-export','inputs')]:
                response = await client.get(route)
                self.assertEqual(response.status,200)
                self.assertIn(key,await response.json())
                self.assertEqual(response.headers['Cache-Control'],'no-store')
                self.assertIn('attachment',response.headers['Content-Disposition'])

    def test_percentiles_empty_and_sample(self):
        self.assertIsNone(percentiles([])['p95_ms'])
        self.assertEqual(percentiles([10,20,30])['p50_ms'],20)
