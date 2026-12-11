"""Two-phase real API probe: run seed, restart the service, then run resume."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse
import json
import uuid
import time
from urllib.request import Request,urlopen
from settings import SETTINGS

BASE=f'http://127.0.0.1:{SETTINGS.port}'
PROBE=ROOT/'run/mysql_live_probe.json'
REPORT=ROOT/'evaluation/mysql_live_report.json'

def get(path):
    with urlopen(BASE+path,timeout=20) as response: return json.load(response)

def post(path,payload):
    request=Request(BASE+path,data=json.dumps(payload,ensure_ascii=False).encode(),
                    headers={'Content-Type':'application/json'},method='POST')
    with urlopen(request,timeout=180) as response: return json.load(response)

def main(phase):
    if phase=='seed':
        if REPORT.exists():
            archive=ROOT/'evaluation/mysql_runs'
            archive.mkdir(exist_ok=True)
            marker=str(time.time_ns())
            (archive/(marker+'_report.json')).write_bytes(REPORT.read_bytes())
            if PROBE.exists(): (archive/(marker+'_probe.json')).write_bytes(PROBE.read_bytes())
        probe=dict(seed_payload=dict(message='我在北京，身份证到期换领，收费多少？',request_id=str(uuid.uuid4())))
        report=dict(real_model_called=True,checks=[],all_passed=False)
        # Record the request before sending; an interrupted seed can be replayed.
        PROBE.write_text(json.dumps(probe,ensure_ascii=False,indent=2),encoding='utf-8')
    else:
        probe=json.loads(PROBE.read_text(encoding='utf-8'))
        report=json.loads(REPORT.read_text(encoding='utf-8'))
        if any(not row['passed'] for row in report['checks']):
            archive=ROOT/'evaluation/mysql_runs'; archive.mkdir(exist_ok=True)
            (archive/(str(time.time_ns())+'_resume_failed.json')).write_bytes(REPORT.read_bytes())
        report['checks']=[row for row in report['checks'] if row['name']=='真实模型首轮追问写入MySQL' and row['passed']]
        report['all_passed']=False
    try:
        health=get('/health')
        assert health['session_storage']=='mysql'
        if phase=='seed':
            result=post('/api/chat',probe['seed_payload'])
            probe['seed_response']=result
            assert result['status']=='clarify' and result['clarification_field']=='hukou'
            report['checks'].append(dict(name='真实模型首轮追问写入MySQL',passed=True))
        else:
            first=probe['seed_response']; sid=first['session_id']
            history=get('/api/sessions/'+sid)
            assert len(history['turns']) in (1,2)
            if len(history['turns'])==1: assert history['pending_question']=='hukou'
            else: assert history['confirmed_conditions']['hukou']=='beijing'
            assert history['confirmed_conditions']['matter']=='id_renewal'
            report['checks'].append(dict(name='实际服务进程重启后恢复追问与状态',passed=True))
            assert post('/api/chat',probe['seed_payload'])==first
            report['checks'].append(dict(name='重启后首轮请求回放不追加对话',passed=True))
            if len(history['turns'])==2:
                probe['followup_payload']=dict(session_id=sid,message='北京户口',request_id=history['turns'][-1]['response']['request_id'])
            payload=probe.setdefault('followup_payload',dict(session_id=sid,message='北京户口',request_id=str(uuid.uuid4())))
            PROBE.write_text(json.dumps(probe,ensure_ascii=False,indent=2),encoding='utf-8')
            second=post('/api/chat',payload)
            probe['second_response']=second
            assert second['status']=='answer' and any(s['section_id']=='ID003:fees' for s in second['sources'])
            assert '20' in second['answer']
            report['checks'].append(dict(name='重启后继续追问并得到真实检索引用回答',passed=True))
            assert post('/api/chat',payload)==second
            assert len(get('/api/sessions/'+sid)['turns'])==2
            report['checks'].append(dict(name='真实回答重复请求不重复保存',passed=True))
            feedback=dict(session_id=sid,turn_id=second['turn_id'],rating='helpful',comment='开发验证：重启后条件与费用来源一致')
            assert post('/api/feedback',feedback)['saved']
            history=get('/api/sessions/'+sid)
            assert history['turns'][-1]['feedback']['rating']=='helpful'
            report['checks'].append(dict(name='真实回答反馈保存并可重新读取',passed=True))
            report['all_passed']=all(row['passed'] for row in report['checks'])
        report['health']=health
    except Exception as exc:
        report['checks'].append(dict(name=phase+'未完成',passed=False,error_type=type(exc).__name__))
        report['all_passed']=False
    PROBE.write_text(json.dumps(probe,ensure_ascii=False,indent=2),encoding='utf-8')
    REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if (phase=='seed' and 'seed_response' in probe and all(c['passed'] for c in report['checks'])) or report['all_passed'] else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=['seed','resume'])
    raise SystemExit(main(parser.parse_args().phase))
