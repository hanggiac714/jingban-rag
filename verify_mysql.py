"""Real MySQL/API tests in a newly created, disposable project test database."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import copy
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from mysql_store import MySQLRepository,StorageConflict,OWNER
from dialogue import Conversation
from server import create_app

class CountingEngine:
    include_drafts=True
    def __init__(self): self.calls=0
    def respond(self,state,message):
        self.calls+=1
        state.facts['step']=state.facts.get('step',0)+1
        answer='开发测试回答第'+str(state.facts['step'])+'轮'
        state.history.extend([dict(role='user',content=message),dict(role='assistant',content=answer)])
        return dict(status='answer',answer=answer,timings={'understanding_seconds':3.7884769000011147},sources=[dict(source_id='S1',doc_id='TEST',
            section_id='TEST:fees',version_id='test-version',title='隔离测试证据',
            url='https://www.beijing.gov.cn/',text='仅用于持久化集成测试。')])

class FailAfterInsert(MySQLRepository):
    @staticmethod
    def _register(cursor,source):
        raise RuntimeError('Injected failure after inserting the turn')

def main():
    database='beijing_guide_test_'+uuid.uuid4().hex[:16]
    repo=MySQLRepository(database)
    checks=[]
    cleanup=False
    def passed(name): checks.append(dict(name=name,passed=True))
    try:
        repo.initialize(); repo.initialize()
        passed('重复执行迁移保持可用')
        engine=CountingEngine()
        client=TestClient(create_app(engine=engine,repository=repo))
        rid=str(uuid.uuid4())
        payload=dict(message='隔离测试：首轮问题',request_id=rid)
        first=client.post('/api/chat',json=payload)
        assert first.status_code==200
        a=first.json(); sid=a['session_id']
        repeated=client.post('/api/chat',json=payload)
        assert repeated.json()==a and engine.calls==1 and repo.statistics()['turns']==1
        passed('首次响应丢失后无会话编号重试也不重复生成或写入')

        changed=client.post('/api/chat',json=dict(payload,message='不同的问题'))
        assert changed.status_code==409 and engine.calls==1
        passed('请求编号复用于不同问题返回409')

        other=client.post('/api/chat',json=dict(message='隔离测试：另一个会话')).json()
        assert other['session_id']!=sid
        forbidden=client.post('/api/feedback',json=dict(session_id=other['session_id'],turn_id=a['turn_id'],rating='helpful'))
        assert forbidden.status_code==404
        history=client.get('/api/sessions/'+sid).json()
        assert [t['message'] for t in history['turns']]==[payload['message']]
        passed('会话历史与反馈不能串到另一个会话')

        restored_engine=CountingEngine()
        restored=TestClient(create_app(engine=restored_engine,repository=MySQLRepository(database)))
        history=restored.get('/api/sessions/'+sid)
        assert history.status_code==200 and history.json()['confirmed_conditions']['step']==1
        assert restored.post('/api/chat',json=payload).json()==a and restored_engine.calls==0
        next_turn=restored.post('/api/chat',json=dict(session_id=sid,message='隔离测试：恢复后追问')).json()
        assert '第2轮' in next_turn['answer'] and restored_engine.calls==1
        passed('重建应用和存储实例后恢复状态、历史与幂等结果')

        feedback=dict(session_id=sid,turn_id=a['turn_id'],rating='helpful',comment='隔离测试反馈')
        assert restored.post('/api/feedback',json=feedback).status_code==200
        feedback.update(rating='unhelpful',comment='隔离测试：修改反馈')
        assert restored.post('/api/feedback',json=feedback).status_code==200
        assert repo.statistics()['feedback']==1
        assert restored.get('/api/sessions/'+sid).json()['turns'][0]['feedback']['rating']=='unhelpful'
        passed('反馈保存、修改与恢复，每个轮次一条反馈')

        duplicate=dict(session_id=sid,message='隔离测试：并发同一请求',request_id=str(uuid.uuid4()))
        calls=restored_engine.calls
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies=list(pool.map(lambda _:restored.post('/api/chat',json=duplicate),range(2)))
        assert all(r.status_code==200 for r in replies) and replies[0].json()==replies[1].json()
        assert restored_engine.calls==calls+1
        passed('单进程并发同一请求只生成并保存一次')

        failing=TestClient(create_app(engine=CountingEngine(),repository=FailAfterInsert(database)))
        broken=dict(message='隔离测试：模拟事务中途失败',request_id=str(uuid.uuid4()))
        before=repo.statistics()
        failure=failing.post('/api/chat',json=broken)
        assert failure.status_code==503
        failed_sid=failure.json()['detail']['session_id']
        state,revision,_=repo.load_session(failed_sid,time.time())
        assert state.facts=={} and state.history==[] and revision==0
        assert repo.statistics()['turns']==before['turns']
        assert restored.post('/api/chat',json=broken).status_code==200
        passed('轮次插入后故障回滚状态与记录，原请求可重试')

        # Two workers may compute concurrently; the revision guard prevents a
        # stale different request from overwriting newer committed state.
        baseline,revision,_=repo.load_session(sid,time.time())
        current=copy.deepcopy(baseline)
        result=dict(session_id=sid,request_id=str(uuid.uuid4()),turn_id=str(uuid.uuid4()),status='answer',answer='乐观锁测试',sources=[])
        repo.save_turn(sid,revision,current,'隔离测试：新提交',result,time.time(),3600)
        result=dict(result,request_id=str(uuid.uuid4()))
        try:
            repo.save_turn(sid,revision,baseline,'隔离测试：过期版本',result,time.time(),3600)
            raise AssertionError('Stale revision was accepted')
        except StorageConflict: pass
        passed('跨实例过期版本不能覆盖新状态')

        expired=str(uuid.uuid4()); repo.create_session(expired,1,1)
        assert restored.get('/api/sessions/'+expired).status_code==404
        passed('过期或未知会话不被自动恢复')
        assert repo.statistics()['turn_sources']>0 and repo.statistics()['source_versions']>0
        passed('对话引用与资料版本在同一事务中登记')
    except Exception as exc:
        checks.append(dict(name='未完成检查',passed=False,error_type=type(exc).__name__,
                           detail=str(exc) if isinstance(exc,AssertionError) else '详查本地实现；不记录连接口令或SQL参数'))
    finally:
        try:
            # Only this invocation's random test database, and only with the
            # expected ownership marker. Never drop the application's database.
            assert database.startswith('beijing_guide_test_') and database!=MySQLRepository().database
            repo.check_ready()
            with repo.connection(server_only=True) as conn:
                with conn.cursor() as cursor: cursor.execute(f'DROP DATABASE `{database}`')
            cleanup=True
        except Exception:
            cleanup=False
        report=dict(database=database,synthetic_data_only=True,generation_model_called=False,
                    checks=checks,all_passed=bool(checks) and all(c['passed'] for c in checks),
                    test_database_removed=cleanup)
        (ROOT/'evaluation/mysql_integration_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report['all_passed'] and cleanup else 1

if __name__=='__main__':
    raise SystemExit(main())
