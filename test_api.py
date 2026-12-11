import unittest
import uuid
from runtime_paths import configure_runtime
configure_runtime()

from fastapi.testclient import TestClient
from dialogue import Conversation
from server import SessionStore,create_app

class FakeEngine:
    include_drafts = True
    def respond(self,conversation,message):
        conversation.history.append({'role':'user','content':message})
        return {'status':'clarify','answer':'请确认办理事项。','sources':[]}

class APITests(unittest.TestCase):
    def test_chat_page_assets_and_api_root_can_coexist(self):
        client=TestClient(create_app(engine=FakeEngine()))
        self.assertEqual(client.get('/').json()['chat_ui'],'/chat')
        page=client.get('/chat')
        self.assertEqual(page.status_code,200)
        self.assertIn('text/html',page.headers['content-type'])
        self.assertIn('chat-form',page.text)
        for asset in ['answer-groups.js','chat.js','chat.css']:
            self.assertEqual(client.get('/assets/'+asset).status_code,200)
        self.assertEqual(client.get('/assets/../server.py').status_code,404)

    def test_sessions_are_isolated_and_unknown_ids_not_created(self):
        client = TestClient(create_app(engine=FakeEngine()))
        a = client.post('/api/chat',json={'message':'A的提问'}).json()
        b = client.post('/api/chat',json={'message':'B的提问'}).json()
        self.assertNotEqual(a['session_id'],b['session_id'])
        history = client.get('/api/sessions/'+a['session_id']).json()['history']
        self.assertEqual([x['content'] for x in history],['A的提问'])
        response = client.post('/api/chat',json={'message':'未知会话','session_id':str(uuid.uuid4())})
        self.assertEqual(response.status_code,404)

    def test_empty_message_and_unknown_parameters_rejected(self):
        client = TestClient(create_app(engine=FakeEngine()))
        for data in [{'message':'  '},{'message':'提问','api_key':'should not be accepted'}]:
            self.assertEqual(client.post('/api/chat',json=data).status_code,422)

    def test_expired_sessions_removed_and_capacity_bounded(self):
        now = [0.0]
        store = SessionStore(max_sessions=1,ttl=10,clock=lambda:now[0])
        first = store.get()
        with self.assertRaises(OverflowError):
            store.get()
        now[0] = 11
        with self.assertRaises(KeyError):
            store.get(first.session_id)
        second = store.get()
        self.assertNotEqual(first.session_id,second.session_id)

if __name__=='__main__':
    unittest.main()
