import unittest
import uuid
from fastapi.testclient import TestClient
from server import create_app
from test_api import FakeEngine
from mysql_store import MySQLRepository,version_record

class PersistenceContractTests(unittest.TestCase):
    def test_legacy_database_names_are_refused(self):
        for name in ['subjects_kg','mysql','beijing_guide_dev`; DROP DATABASE mysql']:
            with self.assertRaises(ValueError): MySQLRepository(name)

    def test_memory_development_backend_has_same_replay_contract(self):
        engine=FakeEngine(); client=TestClient(create_app(engine=engine))
        payload=dict(message='回放测试',request_id=str(uuid.uuid4()))
        first=client.post('/api/chat',json=payload).json()
        self.assertEqual(client.post('/api/chat',json=payload).json(),first)
        session=client.get('/api/sessions/'+first['session_id']).json()
        self.assertEqual(len(session['history']),1)
        changed=client.post('/api/chat',json=dict(payload,message='不同的问题'))
        self.assertEqual(changed.status_code,409)

    def test_feedback_checks_turn_ownership_and_payload(self):
        client=TestClient(create_app(engine=FakeEngine()))
        a=client.post('/api/chat',json=dict(message='A')).json()
        b=client.post('/api/chat',json=dict(message='B')).json()
        self.assertEqual(client.post('/api/feedback',json=dict(session_id=b['session_id'],turn_id=a['turn_id'],rating='helpful')).status_code,404)
        self.assertEqual(client.post('/api/feedback',json=dict(session_id=a['session_id'],turn_id=a['turn_id'],rating='invalid')).status_code,422)

    def test_missing_version_fallback_ignores_display_number(self):
        source=dict(doc_id='D',title='来源',text='原文',url='https://www.beijing.gov.cn/')
        self.assertEqual(version_record(source),version_record(dict(source,citation_number=2)))

if __name__=='__main__':
    unittest.main()
