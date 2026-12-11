import copy,json,threading,unittest,uuid
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
from contextlib import contextmanager
from fastapi.testclient import TestClient
from server import create_app
from mysql_store import MySQLRepository,StorageUnavailable


class CountingEngine:
    include_drafts=True
    def __init__(self):self.calls=0
    def respond(self,state,message):
        self.calls+=1;state.history.append({'role':'user','content':message})
        return dict(status='clarify',answer='请补充办理条件。',sources=[])


class RequestRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.engine=CountingEngine();self.app=create_app(engine=self.engine)
        self.client=TestClient(self.app);self.rid=str(uuid.uuid4())

    def test_saved_initial_request_is_read_without_reposting(self):
        original=self.client.post('/api/chat',json=dict(message='测试问题',request_id=self.rid)).json()
        for _ in range(2):
            response=self.client.get('/api/requests/'+self.rid)
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.headers['cache-control'],'no-store')
            self.assertEqual(response.json()['response'],original)
        self.assertEqual(self.engine.calls,1)
        self.assertEqual(len(self.app.state.sessions.sessions[original['session_id']].results),1)

    def test_followup_needs_its_original_session(self):
        initial=self.client.post('/api/chat',json=dict(message='第一轮',request_id=self.rid)).json()
        rid=str(uuid.uuid4())
        second=self.client.post('/api/chat',json=dict(message='第二轮',request_id=rid,session_id=initial['session_id'])).json()
        self.assertEqual(self.client.get('/api/requests/'+rid).status_code,404)
        response=self.client.get('/api/requests/'+rid,params={'session_id':initial['session_id']})
        self.assertEqual(response.json()['response'],second);self.assertEqual(self.engine.calls,2)

    def test_unknown_lookup_does_not_create_session(self):
        response=self.client.get('/api/requests/'+self.rid)
        self.assertEqual(response.status_code,404)
        self.assertEqual(response.headers['cache-control'],'no-store')
        self.assertFalse(self.app.state.sessions.sessions);self.assertEqual(self.engine.calls,0)

    def test_busy_session_returns_immediately_without_engine_call(self):
        session=self.app.state.sessions.get(creation_key=self.rid)
        session.lock.acquire()
        try:
            response=self.client.get('/api/requests/'+self.rid)
            self.assertEqual(response.status_code,202)
            self.assertEqual(response.json()['status'],'session_busy')
        finally:session.lock.release()
        self.assertEqual(self.engine.calls,0)

    def test_missing_result_is_not_recomputed(self):
        self.app.state.sessions.get(creation_key=self.rid)
        response=self.client.get('/api/requests/'+self.rid)
        self.assertEqual(response.status_code,202);self.assertEqual(response.json()['status'],'not_saved')
        self.assertEqual(self.engine.calls,0)

    def test_other_session_cannot_read_saved_result(self):
        original=self.client.post('/api/chat',json=dict(message='测试问题',request_id=self.rid)).json()
        other=self.app.state.sessions.get()
        response=self.client.get('/api/requests/'+self.rid,params={'session_id':other.session_id})
        self.assertEqual(response.status_code,202);self.assertNotIn('response',response.json())
        self.assertEqual(self.engine.calls,1)

    def test_expired_session_is_not_revived(self):
        self.client.post('/api/chat',json=dict(message='测试问题',request_id=self.rid))
        store=self.app.state.sessions;store.clock=lambda:10**20
        response=self.client.get('/api/requests/'+self.rid)
        self.assertEqual(response.status_code,404);self.assertEqual(self.engine.calls,1)

    def test_storage_failure_keeps_response_private_and_is_retryable(self):
        initial=self.client.post('/api/chat',json=dict(message='测试问题',request_id=self.rid)).json()
        with patch.object(self.app.state.sessions,'saved_result',side_effect=StorageUnavailable('secret')):
            response=self.client.get('/api/requests/'+self.rid)
        self.assertEqual(response.status_code,503);self.assertNotIn('secret',response.text)
        self.assertEqual(response.headers['cache-control'],'no-store')
        self.assertEqual(self.client.get('/api/requests/'+self.rid).json()['response'],initial)
        self.assertEqual(self.engine.calls,1)

    def test_invalid_uuid_has_no_side_effect(self):
        self.assertEqual(self.client.get('/api/requests/not-a-uuid').status_code,422)
        self.assertEqual(self.engine.calls,0);self.assertFalse(self.app.state.sessions.sessions)

    def test_repository_read_is_scoped_by_session_and_request(self):
        repository=MySQLRepository();cursor=MagicMock()
        cursor.fetchone.return_value={'result_json':json.dumps({'answer':'saved'})}
        connection=MagicMock();connection.cursor.return_value.__enter__.return_value=cursor
        @contextmanager
        def opened():yield connection
        with patch.object(repository,'connection',opened):
            self.assertEqual(repository.saved_result('session','request'),{'answer':'saved'})
        query,params=cursor.execute.call_args.args
        self.assertIn('session_id=%s AND request_id=%s',query);self.assertEqual(params,('session','request'))
        connection.commit.assert_not_called()


if __name__=='__main__':unittest.main()
