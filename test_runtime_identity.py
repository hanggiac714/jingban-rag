import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from runtime_identity import RuntimeCodeIdentity,RuntimeIdentityError,code_digest,require_runtime_identity
import evaluate_dialogue as ev

class RuntimeIdentityTests(unittest.TestCase):
    def test_startup_identity_is_stable_and_detects_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'app.py';path.write_text('old',encoding='utf-8')
            identity=RuntimeCodeIdentity(root);before=identity.status()
            (root/'notes.md').write_text('not Python',encoding='utf-8')
            self.assertEqual(before,identity.status())
            path.write_text('new',encoding='utf-8');after=identity.status()
            self.assertFalse(after['code_matches_disk'])
            self.assertEqual(before['startup_code_sha256'],after['startup_code_sha256'])
            self.assertNotEqual(before['disk_code_sha256'],after['disk_code_sha256'])

    def test_file_addition_removal_and_missing_sources_are_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'a.py').write_text('a',encoding='utf-8');identity=RuntimeCodeIdentity(root)
            extra=root/'b.py';extra.write_text('b',encoding='utf-8')
            self.assertFalse(identity.status()['code_matches_disk'])
            extra.unlink();self.assertTrue(identity.status()['code_matches_disk'])
            (root/'a.py').unlink();self.assertIsNone(identity.status()['disk_code_sha256'])

    def test_frozen_code_mismatch_and_legacy_health_are_rejected(self):
        frozen=dict(inputs=dict(files={'a.py':'one','config/project.ini':'ignored'}))
        digest=code_digest(frozen['inputs']['files'])
        valid=dict(runtime_identity=dict(schema_version=1,startup_code_sha256=digest,disk_code_sha256=digest,code_matches_disk=True))
        self.assertEqual(require_runtime_identity(frozen,valid),digest)
        for health in [{},dict(runtime_identity=dict(valid['runtime_identity'],code_matches_disk=False)),
            dict(runtime_identity=dict(valid['runtime_identity'],startup_code_sha256='different'))]:
            with self.assertRaises(RuntimeIdentityError):require_runtime_identity(frozen,health)

    def fixture(self,home):
        case=dict(id='one',origin='assistant_authored_development',category='scope',messages=['q'],
            expected_turns=[dict(status='out_of_scope',facts={},evidence_groups=[],no_sources=True)])
        (home/'cases.jsonl').write_text(json.dumps(case)+'\n',encoding='utf-8')
        frozen=dict(inputs=dict(files={'a.py':'one'},cases_sha256=ev.digest((home/'cases.jsonl').read_bytes())),
            policy='hybrid',data_mode='draft',model='qwen-plus',runtime_identity_protocol=1)
        (home/'freeze.json').write_text(json.dumps(frozen),encoding='utf-8')
        pointer={'collection':'beijing_guide_pilot_identity_fixture'}
        (home/'run').mkdir()
        (home/'run/active_index.json').write_text(json.dumps(pointer),encoding='utf-8')
        digest=code_digest(frozen['inputs']['files'])
        health=dict(retrieval_mode='hybrid',data_mode='draft',model='qwen-plus',session_storage='mysql',
            loaded_collection=pointer['collection'],runtime_identity=dict(schema_version=1,startup_code_sha256=digest,disk_code_sha256=digest,code_matches_disk=True))
        return frozen,health

    def session(self,health,final=None):
        class Response:
            status_code=200
            def __init__(self,value):self.value=value
            def raise_for_status(self):pass
            def json(self):return self.value
        class Session:
            def __init__(self):self.posts=0;self.gets=0
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def get(self,*args,**kwargs):
                self.gets+=1;return Response(final if self.gets>1 and final is not None else health)
            def post(self,url,json,timeout):
                self.posts+=1
                return Response(dict(status='out_of_scope',answer='超范围',sources=[],confirmed_conditions={},
                    request_id=json['request_id'],session_id='test-session'))
        return Session()

    def run_mock(self,home,frozen,session):
        with patch.object(ev,'ROOT',home),patch.object(ev,'verify',return_value=frozen),patch.object(ev,'source_catalog',return_value={}),patch('requests.Session',return_value=session):
            ev.run(home,'http://127.0.0.1:8091')

    def test_preflight_rejection_has_no_chat_and_is_retryable_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp);frozen,valid=self.fixture(home)
            bad=dict(valid);bad.pop('runtime_identity');session=self.session(bad)
            with self.assertRaises(RuntimeIdentityError):self.run_mock(home,frozen,session)
            self.assertEqual(session.posts,0);self.assertFalse((home/'started.json').exists())
            self.assertTrue((home/'preflight_rejections.jsonl').exists())
            session=self.session(valid);self.run_mock(home,frozen,session)
            self.assertEqual(session.posts,1);self.assertEqual(ev.check_report(home)[0],0)
            with self.assertRaises(FileExistsError):self.run_mock(home,frozen,self.session(valid))

    def test_mid_run_drift_preserves_responses_without_claiming_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp);frozen,valid=self.fixture(home)
            final=dict(valid,runtime_identity=dict(valid['runtime_identity'],code_matches_disk=False))
            session=self.session(valid,final)
            with self.assertRaises(RuntimeIdentityError):self.run_mock(home,frozen,session)
            report=json.loads((home/'report.json').read_text(encoding='utf-8'))
            self.assertEqual(session.posts,1)
            self.assertIn('response',report['records'][0]['turns'][0])
            self.assertNotIn('inputs_unchanged',report)
            self.assertEqual(ev.check_report(home)[0],3)

    def test_new_protocol_report_requires_both_health_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp);frozen,valid=self.fixture(home)
            self.run_mock(home,frozen,self.session(valid))
            report=json.loads((home/'report.json').read_text(encoding='utf-8'));report.pop('final_health')
            (home/'report.json').write_text(json.dumps(report),encoding='utf-8')
            self.assertEqual(ev.check_report(home)[0],3)

    def test_health_reports_startup_and_disk_identity(self):
        from server import create_app
        from fastapi.testclient import TestClient
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'a.py';path.write_text('a',encoding='utf-8');identity=RuntimeCodeIdentity(root)
            ret=SimpleNamespace(connect=lambda:None,documents={},chunks={},model=None)
            engine=SimpleNamespace(retriever=ret,model=SimpleNamespace(model='test'),include_drafts=True)
            with patch('server.PROCESS_CODE',identity):
                client=TestClient(create_app(engine=engine))
                before=client.get('/health').json()['runtime_identity'];self.assertTrue(before['code_matches_disk'])
                path.write_text('changed',encoding='utf-8')
                after=client.get('/health').json()['runtime_identity'];self.assertFalse(after['code_matches_disk'])
                self.assertEqual(before['startup_code_sha256'],after['startup_code_sha256'])

if __name__=='__main__':unittest.main()
