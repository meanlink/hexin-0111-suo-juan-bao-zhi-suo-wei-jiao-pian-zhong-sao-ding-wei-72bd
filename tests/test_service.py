"""Integration exercises through the same command entry point as HTTP and CLI."""
from app import demo, seed
from domain.seed import load
from runtime.storage import connect
from tests.base import ScenarioCase


class ServiceTests(ScenarioCase):
    def test_seed_preserves_business_rows(self):
        with connect(self.db) as db:
            previous = list(db.iterdump())
        seed(self.db)
        with connect(self.db) as db:
            current = list(db.iterdump())
        self.assertEqual(previous,current)

    def test_wal_and_foreign_keys_are_enabled(self):
        with connect(self.db) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_cli_day_replays_expected_outcomes(self):
        recorded = demo()
        for label, _, _, _, _, values in load()["scenario"]:
            with self.subTest(label=label):
                for key, value in values.items():
                    self.assertEqual(recorded[label][key], value)

    def test_day_commands_revalidate_state(self):
        for label, command, role, body, status, values in load()["scenario"]:
            with self.subTest(label=label):
                if status == 200:
                    response = self.call(command, body, role, key="shift")
                    for field, value in values.items():
                        self.assertEqual(response[field], value)
                else:
                    self.rejected(status, command, body, role, values.get("error"))

    def test_no_replies_when_command_needs_live_policy(self):
        _, command, role, body, _, _ = load()["scenario"][0]
        self.call(command, body, role, key="repeat")
        with connect(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM service_replies").fetchone()[0],0)

    def test_unknown_command_fails(self):
        self.rejected(404, "unregistered-command", {})


from contextlib import closing, redirect_stdout, redirect_stderr
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from io import StringIO
import json
import os
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from app import main
from domain.commands import OPERATIONS
from runtime import dispatch, services, storage
from runtime.web import Handler


class TransportTests(ScenarioCase):
    def setUp(self):
        super().setUp()
        environment = patch.dict(os.environ, {
            'SERVICE_DATABASE':str(self.db),
            'SERVICE_PASSWORD_ADMIN':'test-admin-password',
            'SERVICE_PASSWORD_OPERATOR':'test-operator-password',
            'SERVICE_PASSWORD_VIEWER':'test-viewer-password',
        })
        environment.start()
        self.addCleanup(environment.stop)
        self.server = ThreadingHTTPServer(('127.0.0.1',0), Handler)
        self.addCleanup(self.server.server_close)
        worker = Thread(target=self.server.serve_forever, kwargs={'poll_interval':0.02},daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, raw=None, headers=None):
        headers = dict(headers or {})
        if body is not None:
            headers['Content-Type'] = 'application/json'
            raw = json.dumps(body,ensure_ascii=False).encode()
        with closing(HTTPConnection('127.0.0.1',self.server.server_port,timeout=2)) as call:
            call.request(method,path,body=raw,headers=headers)
            answer=call.getresponse()
            content=answer.read()
            self.assertEqual(answer.getheader('Cache-Control'),'no-store')
            self.assertEqual(answer.getheader('Content-Type'),'application/json; charset=utf-8')
            self.assertEqual(int(answer.getheader('Content-Length')),len(content))
            return answer.status,json.loads(content)

    def authorize(self, role):
        status, response = self.request('POST','/session',{'role':role,'password':f'test-{role}-password'})
        self.assertEqual(status,200)
        self.assertEqual(response['role'],role)
        self.assertGreater(response['valid_seconds'],0)
        return {'Authorization':'Bearer '+response['token']}

    def test_health_does_not_require_credentials(self):
        status, result = self.request('GET','/health')
        self.assertEqual(status,200)
        self.assertEqual(result['status'],'ok')

    def test_role_visibility_matches_real_route_permissions(self):
        observed = {}
        for role in ('viewer','operator','admin'):
            with self.subTest(role=role):
                status, payload = self.request('GET','/commands',headers=self.authorize(role))
                self.assertEqual(status,200)
                observed[role] = set(payload['commands'])
                expected = {name for name, (_, roles) in OPERATIONS.items() if role in roles}
                self.assertEqual(observed[role],expected)
        self.assertLess(observed['viewer'], observed['operator'])
        self.assertLess(observed['operator'], observed['admin'])

    def test_bad_and_missing_credentials_are_rejected(self):
        attempts = (
            ('POST','/session',{'role':'admin','password':'bad'},{}),
            ('POST','/session',{'role':'wrong','password':'bad'},{}),
            ('GET','/commands',None,{}),
            ('GET','/commands',None,{'Authorization':'Bearer unreadable'}),
        )
        for method,path,body,headers in attempts:
            with self.subTest(method=method,path=path):
                status,result = self.request(method,path,body,headers=headers)
                self.assertEqual(status,401)
                self.assertEqual(result['error'],'authentication')

    def test_non_object_session_is_rejected(self):
        status,result = self.request('POST','/session',['viewer','test-viewer-password'])
        self.assertEqual(status,400)
        self.assertEqual(result['error'],'business_rule')

    def test_object_required_for_authorized_command(self):
        headers=self.authorize('admin')
        command=next(iter(OPERATIONS))
        status,result=self.request('POST','/commands/'+command,['hello','there'],headers=headers)
        self.assertEqual(status,400)
        self.assertEqual(result['detail'],'Command body must be an object')

    def test_unknown_endpoint_and_unknown_command(self):
        headers=self.authorize('operator')
        for method,path,body in (('GET','/something',None),('POST','/commands/unknown',{})):
            status,result=self.request(method,path,body,headers=headers)
            self.assertEqual(status,404)
            self.assertIn('detail',result)

    def test_malformed_json_stays_client_error(self):
        headers=self.authorize('admin')
        command=next(iter(OPERATIONS))
        response=self.request('POST','/commands/'+command,raw=b'[{',headers=headers)
        self.assertEqual(response[0],400)
        self.assertEqual(response[1]['detail'],'Malformed JSON')

    def test_body_size_limit_is_checked_before_reading(self):
        headers=self.authorize('admin')
        headers['Content-Length']=str(256*1024+1)
        status,result=self.request('POST','/commands/'+next(iter(OPERATIONS)),raw=b'',headers=headers)
        self.assertEqual(status,413)
        self.assertIn('limit',result['detail'])

    def test_http_workflow_respects_participating_roles(self):
        roles={role:self.authorize(role) for role in ('viewer','operator','admin')}
        versions_before=self.request('GET','/health')[1]
        for label,name,role,body,expected,fields in load()['scenario']:
            with self.subTest(step=label):
                status,result=self.request('POST','/commands/'+name,body,headers=roles[role])
                self.assertEqual(status,expected)
                for key,value in fields.items():
                    self.assertEqual(result[key],value)
        self.assertEqual(self.request('GET','/health')[1],versions_before)


class LocalOperationsTests(ScenarioCase):
    def invoke_cli(self, *args):
        out,err=StringIO(),StringIO()
        with redirect_stdout(out),redirect_stderr(err):
            status=main(['--database',str(self.db),*args])
        stream=err if status else out
        return status, json.loads(stream.getvalue())

    def test_list_role_commands_via_cli(self):
        status,payload=self.invoke_cli('commands','--role','operator')
        self.assertEqual(status,0)
        self.assertEqual(payload['commands'],dispatch.list_for('operator'))

    def test_cli_failure_exits_nonzero_without_writing_audit(self):
        status,payload=self.invoke_cli('call','unknown-scope','--body','{}')
        self.assertEqual(status,2)
        self.assertEqual(payload['detail'],'Unknown command')
        with closing(storage.connect(self.db)) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM service_events').fetchone()[0],0)

    def test_cli_matches_business_contract(self):
        for label, command, role, body, status, fields in load()['scenario']:
            invocation=('call', command,'--role',role,'--body',json.dumps(body))
            with self.subTest(step=label):
                code,response=self.invoke_cli(*invocation)
                self.assertEqual(code,0 if status==200 else 2)
                for name,value in fields.items():
                    self.assertEqual(response[name],value)

    def test_storage_snapshot_preserves_seed_and_business_state(self):
        with patch.dict(os.environ, {'SERVICE_DATABASE':str(self.db)}):
            _,command,role,body,*_=load()['scenario'][0]
            self.call(command,body,role)
            services.snapshot()
        snapshot=Path(self.db).with_name('latest.snapshot')
        self.assertTrue(snapshot.is_file())
        with closing(storage.connect(snapshot)) as restored, closing(storage.connect(self.db)) as main_db:
            self.assertEqual(restored.execute('PRAGMA quick_check').fetchone()[0],'ok')
            self.assertEqual(list(restored.iterdump()),list(main_db.iterdump()))

    def test_audit_chain_advances_only_through_committed_changes(self):
        with patch.dict(os.environ, {'SERVICE_DATABASE':str(self.db)}):
            _,command,role,body,*_=load()['scenario'][0]
            self.call(command,body,role)
            services.attest()
            self.rejected(404,'nonexistent-command',{})
            services.attest()
        with closing(storage.connect(self.db)) as conn:
            events=list(conn.execute('SELECT * FROM service_events'))
            stamps=list(conn.execute('SELECT * FROM service_attestations'))
            self.assertEqual(len(events),1)
            self.assertEqual(len(stamps),1)
            self.assertEqual(stamps[0]['event'],events[0]['id'])
            self.assertEqual(len(stamps[0]['digest']),64)

    def test_seed_manifest_rolls_back_with_failed_transaction(self):
        with self.assertRaises(RuntimeError):
            with storage.transaction(self.db) as conn:
                conn.execute("INSERT INTO demo_manifest(fixture) VALUES ('temporary')")
                raise RuntimeError('Abort without commit')
        with closing(storage.connect(self.db)) as conn:
            manifests=[row[0] for row in conn.execute('SELECT fixture FROM demo_manifest')]
        self.assertEqual(manifests,['shift'])

    def test_business_foreign_keys_hold_after_full_run(self):
        for _, name, role, body, status, fields in load()['scenario']:
            if status==200:
                self.call(name,body,role)
            else:
                self.rejected(status,name,body,role,fields.get('error'))
        with closing(storage.connect(self.db)) as conn:
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])
            committed=conn.execute('SELECT count(*) FROM service_events').fetchone()[0]
        self.assertEqual(committed,sum(s[4]==200 for s in load()['scenario']))

    def test_separate_databases_do_not_share_workflow_results(self):
        first=load()['scenario'][0]
        self.call(first[1],first[3],first[2])
        other=self.db.with_name('another.sqlite3')
        seed(other)
        with closing(storage.connect(other)) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM service_events').fetchone()[0],0)
        with closing(storage.connect(self.db)) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM service_events').fetchone()[0],1)

    def test_repeat_seed_preserves_post_fixture_business_commands(self):
        _, command, role, body, _, fields=load()['scenario'][0]
        actual=self.call(command,body,role)
        for field,value in fields.items():
            self.assertEqual(actual[field],value)
        with closing(storage.connect(self.db)) as conn:
            before=list(conn.iterdump())
        first=seed(self.db)
        second=seed(self.db)
        self.assertEqual(first,second)
        with closing(storage.connect(self.db)) as conn:
            self.assertEqual(before,list(conn.iterdump()))

    def test_snapshot_refreshes_after_later_commits(self):
        with patch.dict(os.environ, {'SERVICE_DATABASE':str(self.db)}):
            services.snapshot()
            snapshot=Path(self.db).with_name('latest.snapshot')
            with closing(storage.connect(snapshot)) as conn:
                self.assertEqual(conn.execute('SELECT count(*) FROM service_events').fetchone()[0],0)
            _, command, role, body, _, fields=load()['scenario'][0]
            actual=self.call(command,body,role)
            for field,value in fields.items():
                self.assertEqual(actual[field],value)
            services.snapshot()
        with closing(storage.connect(snapshot)) as conn:
            events=conn.execute('SELECT operation,role FROM service_events').fetchall()
            self.assertEqual([tuple(row) for row in events],[(command,role)])

    def test_cli_json_failure_leaves_no_open_transaction(self):
        status,payload=self.invoke_cli('call','unknown-scope','--body','{')
        self.assertEqual(status,2)
        self.assertEqual(payload['error'],'invalid_input')
        with storage.transaction(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM service_events').fetchone()[0],0)
