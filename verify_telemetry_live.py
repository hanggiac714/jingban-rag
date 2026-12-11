"""Real API telemetry and fresh MySQL readback; no private prompt logging."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,json,uuid
import requests
from catalog import atomic,digest
from mysql_store import MySQLRepository

HOME=ROOT/'evaluation/telemetry_v1'

def request(client,url,path,payload=None):
    r=client.get(url+path,timeout=30) if payload is None else client.post(url+path,json=payload,timeout=150)
    r.raise_for_status();return r.json()

def verify(phase,url):
    HOME.mkdir(parents=True,exist_ok=True);path=HOME/'report.json';repo=MySQLRepository()
    if phase=='direct':
        if path.exists():raise FileExistsError('Preserve first-run report')
        report=dict(records=[],stages={},pointer_sha256=digest((ROOT/'run/active_index.json').read_bytes()),code_hashes={p:digest((ROOT/p).read_bytes()) for p in ['telemetry.py','llm_client.py','live_retriever.py','dialogue.py','server.py','supplemental_evidence.py','verify_telemetry_live.py']})
    else:report=json.loads(path.read_text(encoding='utf-8'))
    if any(digest((ROOT/p).read_bytes())!=v for p,v in report['code_hashes'].items()):raise ValueError('Telemetry code changed')
    checks={}
    with requests.Session() as client:
        client.trust_env=False;health=request(client,url,'/health')
        expected='direct_fields' if phase=='direct' else 'hybrid'
        checks['policy']=health['retrieval_mode']==expected
        cases=[('fee',['北京户口在北京，身份证到期换领，工本费多少？']),('office',['北京海淀港澳通行证办公地点和时间是什么？']),('clarifications',['我在北京首次办理普通护照，需要哪些材料？','成年人','普通内地居民']),('guard',['北京港澳通行证旅游签注怎么办？']),('mixed',['北京海淀港澳通行证丢失补发，办公地点和工本费多少？'])] if phase=='direct' else [('hybrid_fee',['北京户口在北京，身份证到期换领，工本费多少？'])]
        for name,messages in cases:
            sid=None;responses=[];payloads=[]
            for msg in messages:
                payload=dict(message=msg,request_id=str(uuid.uuid4()))
                if sid:payload['session_id']=sid
                response=request(client,url,'/api/chat',payload);sid=response['session_id'];responses.append(response);payloads.append(payload)
                t=response['telemetry'];checks[name+'_'+str(len(responses))+'_request_id']=t['request_id']==response['request_id'] and t['counts_complete'] and not t['dropped_events']
                checks[name+'_'+str(len(responses))+'_private_content_absent']=msg not in json.dumps(t,ensure_ascii=False) and not any(word in json.dumps(t) for word in ['api_key','base_url','payload','messages'])
            last=responses[-1];t=last['telemetry'];paths=set(t['paths_attempted'])
            if name in {'fee','hybrid_fee'}:
                checks[name+'_actual_path']=expected in paths and last['status']=='answer'
                checks[name+'_usage']=t['model_calls']>=2 and t['token_totals_complete'] and t['known_token_totals']['total_tokens']>0
                first=dict(payloads[0],session_id=sid);checks[name+'_idempotent_profile']=request(client,url,'/api/chat',first)==responses[0]
            elif name=='office':checks['reference_without_vector']=paths=={'scoped_reference'} and t['model_calls']==1
            elif name=='clarifications':checks['per_request_counts']=responses[0]['status']=='clarify' and responses[1]['status']=='clarify' and last['status']=='answer' and [r['telemetry']['model_calls'] for r in responses[:2]]==[1,1] and 'direct_fields' in paths
            elif name=='guard':checks['zero_call_guard']=t['model_calls']==0 and t['known_token_totals']['total_tokens']==0 and last['status']=='out_of_scope'
            else:checks['mixed_paths']=paths=={'direct_fields','scoped_reference'}
            stored=repo.list_turns(sid);checks[name+'_mysql_profile']=len(stored)==len(responses) and all(s['response']['telemetry']==r['telemetry'] for s,r in zip(stored,responses))
            report['records'].append(dict(id=name,payloads=payloads,responses=responses));atomic(path,report)
            print(name,flush=True)
        if phase=='hybrid':
            for row in report['records']:
                sid=row['responses'][-1]['session_id'];restored=request(client,url,'/api/sessions/'+sid)
                checks[row['id']+'_restored_api']=len(restored['turns'])==len(row['responses']) and all(t['response']['telemetry']==r['telemetry'] for t,r in zip(restored['turns'],row['responses']))
        checks['index_unchanged']=digest((ROOT/'run/active_index.json').read_bytes())==report['pointer_sha256']
        report['stages'][phase]=dict(all_passed=all(checks.values()),checks=checks)
        report['all_passed']=set(report['stages'])=={'direct','hybrid'} and all(v['all_passed'] for v in report['stages'].values())
        atomic(path,report);print(dict(phase=phase,all_passed=all(checks.values()),checks=checks))
    return 0 if all(checks.values()) else 1

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['direct','hybrid']);p.add_argument('--url',default='http://127.0.0.1:8092');a=p.parse_args();raise SystemExit(verify(a.phase,a.url))
