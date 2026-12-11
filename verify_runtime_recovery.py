"""Two real API turns and durable history after dependency recovery."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse
import uuid
import requests
from catalog import atomic,read

def main():
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['seed','resume']);args=parser.parse_args()
    path=ROOT/'evaluation/runtime_recovery_live.json'
    with requests.Session() as client:
        client.trust_env=False
        if args.phase=='seed':
            health=client.get('http://127.0.0.1:8091/health',timeout=20);health.raise_for_status()
            payload=dict(message='我在北京，身份证到期换领，收费多少？',request_id=str(uuid.uuid4()))
            response=client.post('http://127.0.0.1:8091/api/chat',json=payload,timeout=120);response.raise_for_status()
            result=response.json()
            history=client.get('http://127.0.0.1:8091/api/sessions/'+result['session_id'],timeout=10);history.raise_for_status()
            report=dict(health=health.json(),seed=result,seed_history=history.json(),synthetic_messages=True,
                        checks=[dict(name='真实API首轮追问并保存MySQL',passed=result['status']=='clarify' and len(history.json()['turns'])==1)])
            atomic(path,report)
        else:
            report=read(path);sid=report['seed']['session_id']
            payload=dict(message='北京户口',session_id=sid,request_id=str(uuid.uuid4()))
            response=client.post('http://127.0.0.1:8091/api/chat',json=payload,timeout=120);response.raise_for_status()
            result=response.json();report['followup']=result
            history=client.get('http://127.0.0.1:8091/api/sessions/'+sid,timeout=10);history.raise_for_status()
            report['final_history']=history.json()
            report['checks'].append(dict(name='补充户籍后真实检索与回答',passed=result['status']=='answer' and any(s.get('section_id')=='ID003:fees' for s in result.get('sources',[]))))
            report['checks'].append(dict(name='两轮历史保存在MySQL',passed=len(history.json()['turns'])==2 and history.json()['session_storage']=='mysql'))
            report['all_passed']=all(row['passed'] for row in report['checks']);atomic(path,report)
        print({row['name']:row['passed'] for row in report['checks']})

if __name__=='__main__':main()
