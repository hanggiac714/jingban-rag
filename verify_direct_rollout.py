"""Real API + fresh MySQL checks across pilot restart and hybrid rollback."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,json,time,uuid
from pathlib import Path
import requests
from catalog import atomic,digest
from mysql_store import MySQLRepository
from e2e_field_cases import CASES

HOME=ROOT/'evaluation/direct_rollout_v1'

def api(client,url,path,payload=None):
    r=client.get(url+path,timeout=30) if payload is None else client.post(url+path,json=payload,timeout=150)
    r.raise_for_status();return r.json()

def bound(response):
    return all(any(s['source_id']==ref['source_id'] and ref['quote'] in s['text'] for s in response['sources']) for item in response.get('evidence_items',[]) for ref in item.get('evidence',[]))

def check_case(c,rs):
    last=rs[-1];sections={s['section_id'] for s in last['sources']};ids={s['source_id'] for s in last['sources']}
    checks=dict(statuses=[r['status'] for r in rs]==c['statuses'],sources=set(c['sections'])<=sections,forbidden_sections=not set(c.get('forbidden_sections',[]))&sections,forbidden_sources=not set(c.get('forbidden_sources',[]))&ids,terms=all(t in last['answer'] for t in c.get('terms',[])),policy=all(r['retrieval_policy']=='direct_fields' for r in rs),citations=all(bound(r) for r in rs))
    if 'clarifications' in c:checks['clarifications']=[r.get('clarification_field') for r in rs]==c['clarifications']
    if 'unresolved' in c:checks['unresolved']=set(last.get('unresolved_topics',[]))==set(c['unresolved'])
    return checks

def stage(phase,url):
    HOME.mkdir(parents=True,exist_ok=True);path=HOME/'report.json'
    if phase=='seed':
        if path.exists():raise FileExistsError('Preserve first rollout report')
        report=dict(records=[],stages={},pointer_sha256=digest((ROOT/'run/active_index.json').read_bytes()),code_hashes={p:digest((ROOT/p).read_bytes()) for p in ['verify_direct_rollout.py','live_retriever.py','settings.py','server.py','e2e_field_cases.py']},production_ready=False)
    else:report=json.loads(path.read_text(encoding='utf-8'))
    if any(digest((ROOT/p).read_bytes())!=v for p,v in report['code_hashes'].items()):raise ValueError('Rollout code changed')
    repo=MySQLRepository();checks={}
    with requests.Session() as client:
        client.trust_env=False;health=api(client,url,'/health')
        expected='hybrid' if phase=='rollback' else 'direct_fields'
        checks['configured_policy']=health['retrieval_mode']==expected
        checks['mysql']=health['session_storage']=='mysql'
        if phase=='seed':
            for case in [c for c in CASES if c.get('drafts',True)]:
                row=dict(id=case['id'],payloads=[],responses=[]);sid=None
                for msg in case['messages']:
                    payload=dict(message=msg,request_id=str(uuid.uuid4()))
                    if sid:payload['session_id']=sid
                    row['payloads'].append(payload)
                    response=api(client,url,'/api/chat',payload);row['responses'].append(response);sid=response['session_id']
                row['checks']=check_case(case,row['responses']);row['passed']=all(row['checks'].values());report['records'].append(row)
                atomic(path,report);print(case['id'],row['passed'],flush=True)
            checks['all_cases']=len(report['records'])==7 and all(r['passed'] for r in report['records'])
            checks['no_embedding_model_loaded']=not api(client,url,'/health')['vector_model_loaded']
        elif phase=='resume':
            for row in report['records']:
                responses=row['responses'];sid=responses[-1]['session_id'];restored=api(client,url,'/api/sessions/'+sid);stored=repo.list_turns(sid)
                checks[row['id']+'_stored']=len(stored)==len(responses) and all(t['response']==r for t,r in zip(stored,responses))
                checks[row['id']+'_api_history']=len(restored['turns'])==len(responses) and restored['confirmed_conditions']==responses[-1]['confirmed_conditions']
            first=report['records'][0];payload=dict(first['payloads'][0],session_id=first['responses'][0]['session_id'])
            checks['idempotent_replay']=api(client,url,'/api/chat',payload)==first['responses'][0]
            row=next(r for r in report['records'] if r['id']=='district_switch_fee');sid=row['responses'][-1]['session_id']
            payload=dict(message='那西城呢',session_id=sid,request_id=str(uuid.uuid4()))
            response=api(client,url,'/api/chat',payload);report['resumed_turn']=dict(payload=payload,response=response)
            checks['continued_district']=response['confirmed_conditions'].get('district')=='西城区' and {'BJHMXC_OFFICE:office_reference','HM003:fees'}<={s['section_id'] for s in response['sources']}
            checks['continued_policy']=response['retrieval_policy']=='direct_fields' and bound(response)
            checks['continued_saved']=repo.list_turns(sid)[-1]['response']==response
            checks['no_embedding_model_loaded']=not api(client,url,'/health')['vector_model_loaded']
        elif phase=='published':
            checks['published_mode']=health['data_mode']=='published'
            payload=dict(message=CASES[0]['messages'][0],request_id=str(uuid.uuid4()))
            response=api(client,url,'/api/chat',payload);report['published_probe']=dict(payload=payload,response=response)
            checks['no_draft_leak']=response['status']=='no_published_data' and response['sources']==[] and response['retrieval_policy']=='direct_fields'
            checks['published_saved']=repo.list_turns(response['session_id'])[-1]['response']==response
        else:
            first=report['records'][0];sid=first['responses'][0]['session_id']
            before=len(repo.list_turns(sid));payload=dict(first['payloads'][0],session_id=sid)
            checks['old_direct_turn_unchanged']=api(client,url,'/api/chat',payload)==first['responses'][0] and len(repo.list_turns(sid))==before
            payload=dict(message=CASES[0]['messages'][0],session_id=sid,request_id=str(uuid.uuid4()))
            response=api(client,url,'/api/chat',payload);report['rollback_probe']=dict(payload=payload,response=response)
            checks['new_turn_uses_hybrid']=response['retrieval_policy']=='hybrid' and response['status']=='answer' and 'ID003:fees' in {s['section_id'] for s in response['sources']} and bound(response)
            checks['new_turn_saved']=repo.list_turns(sid)[-1]['response']==response
            checks['hybrid_model_loaded']=api(client,url,'/health')['vector_model_loaded']
        checks['index_pointer_unchanged']=digest((ROOT/'run/active_index.json').read_bytes())==report['pointer_sha256']
        report['stages'][phase]=dict(all_passed=all(checks.values()),checks=checks,health=health)
        report['all_passed']=set(report['stages'])=={'seed','resume','published','rollback'} and all(s['all_passed'] for s in report['stages'].values())
        atomic(path,report);print(dict(phase=phase,all_passed=all(checks.values()),checks=checks))
    return 0 if all(checks.values()) else 1

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['seed','resume','published','rollback']);p.add_argument('--url',default='http://127.0.0.1:8092');a=p.parse_args();raise SystemExit(stage(a.phase,a.url))
