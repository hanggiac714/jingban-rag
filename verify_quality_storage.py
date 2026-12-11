"""Exercise feedback snapshots in a disposable, explicitly owned MySQL schema."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,time,uuid,re
from catalog import atomic
from dialogue import Conversation
from mysql_store import MySQLRepository

def main():
    name='beijing_guide_quality_'+uuid.uuid4().hex[:12];repo=MySQLRepository(name);created=False;completed=False;checks={}
    try:
        repo.initialize();created=True
        now=time.time()-7200;session=str(uuid.uuid4());state,revision,_=repo.create_session(session,now,60)
        ids=[];source=dict(source_id='S1',doc_id='QUALITY_TEST',version_id='test-old',title='隔离合成来源',url='https://www.beijing.gov.cn/',text='隔离合成原文')
        for index in range(12):
            rid=str(uuid.uuid4());ids.append(rid)
            response=dict(request_id=rid,turn_id=rid,session_id=session,status='answer',answer=f'隔离合成回答{index+1}',sources=[source])
            _,state,revision=repo.save_turn(session,revision,state,f'隔离合成问题{index+1}',response,now,60)
        repo.save_feedback(session,ids[10],'unhelpful','隔离合成反馈，不代表真实答案质量')
        repo.save_feedback(session,ids[0],'helpful','分页测试')
        try:repo.load_session(session,time.time());checks['session_expired']=False
        except KeyError:checks['session_expired']=True
        page=repo.feedback_page('unhelpful',0,1);checks['rating_filter']=page['total']==1 and page['items'][0]['turn_id']==ids[10]
        checks['pagination']=len(repo.feedback_page('all',1,1)['items'])==1
        repo.register_versions([dict(source,version_id='test-new',text='新版隔离合成原文')])
        detail=repo.feedback_detail(ids[10]);checks['expired_feedback_readable']=detail['question']=='隔离合成问题11'
        checks['original_version']=detail['response']['sources'][0]['version_id']=='test-old'
        checks['bounded_context']=detail['context_truncated'] and len(detail['context'])==10
        checks['no_future_turn']=detail['context'][-1]['turn_id']==ids[10] and ids[11] not in {r['turn_id'] for r in detail['context']}
        checks['context_order']=detail['context'][0]['turn_id']==ids[1]
        try:repo.feedback_detail(str(uuid.uuid4()));checks['missing_feedback']=False
        except KeyError:checks['missing_feedback']=True
        completed=True
    finally:
        if created:
            if repo.database!=name or not re.fullmatch(r'beijing_guide_quality_[0-9a-f]{12}',name):raise RuntimeError('Unsafe test schema cleanup')
            repo.check_ready()
            with repo.connection(server_only=True) as conn:
                with conn.cursor() as cursor:cursor.execute(f'DROP DATABASE `{name}`')
            checks['isolated_schema_removed']=True
        atomic(ROOT/'evaluation/quality_storage_live.json',dict(all_passed=completed and bool(checks) and all(checks.values()),checks=checks,synthetic_data=True,database=name,limits='Disposable schema with synthetic turns; no model or Milvus calls. Project feedback and course data unchanged.'))
    print(dict(all_passed=all(checks.values()),checks=checks))
    return 0 if all(checks.values()) else 1

if __name__=='__main__':raise SystemExit(main())
