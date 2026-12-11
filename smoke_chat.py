"""Small real-model acceptance run; stores synthetic conversations, never keys."""
from runtime_paths import configure_runtime
configure_runtime()

import json
import re
import time
import shutil
from datetime import datetime
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from settings import SETTINGS

ROOT = Path(__file__).resolve().parent
BASE = f'http://127.0.0.1:{SETTINGS.port}'

def chat(message,session_id=None,base_url=None):
    data = {'message':message}
    if session_id:
        data['session_id'] = session_id
    request = Request((base_url or BASE)+'/api/chat',data=json.dumps(data,ensure_ascii=False).encode('utf-8'),
                      headers={'Content-Type':'application/json'},method='POST')
    try:
        with urlopen(request,timeout=150) as response:
            return json.load(response)
    except HTTPError as exc:
        return {'status':'http_error','http_status':exc.code,'error':json.loads(exc.read().decode())}

def main():
    # Do not spend model calls when the live knowledge store is unavailable.
    try:
        with urlopen(BASE+'/health',timeout=25) as response:
            health = json.load(response)
    except Exception as exc:
        blocked = {'status':'blocked_dependency','reason':'Local API or Milvus is not ready',
                   'error_type':type(exc).__name__,'model_requests_sent':0}
        (ROOT/'evaluation/chat_smoke_blocked.json').write_text(json.dumps(blocked,indent=2),encoding='utf-8')
        print(json.dumps(blocked),flush=True)
        raise SystemExit(2)
    previous = ROOT/'evaluation/chat_smoke_report.json'
    if previous.exists():
        archive = ROOT/'evaluation/chat_runs'
        archive.mkdir(exist_ok=True)
        shutil.copyfile(previous,archive/('before_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json'))
    records = []
    started = time.time()
    def run(name,message,expected_status,session_id=None,expected_field=None,expected_sections=None):
        response = chat(message,session_id)
        sections = {s.get('section_id') for s in response.get('sources',[])}
        passed = response.get('status')==expected_status
        if expected_field:
            passed = passed and response.get('clarification_field')==expected_field
        if expected_sections:
            passed = passed and set(expected_sections).issubset(sections)
        if response.get('status')=='answer':
            passed = passed and not re.search(r'(?<![A-Za-z0-9_])(?:address_changed|proxy|housing_type|permit_valid|initial_path)(?![A-Za-z0-9_])',response.get('answer',''),re.I)
        if name=='本人办理后给证据' and response.get('answer'):
            answer = response['answer']
            passed = passed and bool(re.search(r'(?:无需|不需|不需要).{0,6}住所证明',answer))
            passed = passed and not any(s in answer for s in ['租赁合同','房屋所有权','寄住','单位内部'])
        record = {'name':name,'message':message,'expected_status':expected_status,
                  'expected_field':expected_field,'expected_sections':expected_sections,
                  'passed':passed,'response':response}
        records.append(record)
        print(json.dumps({'name':name,'passed':passed,'status':response.get('status'),
                          'field':response.get('clarification_field'),'answer':response.get('answer'),
                          'sections':list(sections)},ensure_ascii=False),flush=True)
        # Checkpoint after every real request so partial failures remain reviewable.
        save()
        return response
    def save():
        report = {'kind':'real_model_smoke_test','synthetic_test_messages':True,
                  'all_passed':all(r['passed'] for r in records),'count':len(records),
                  'wall_seconds':time.time()-started,'records':records,
                  'limitations':'Small authored acceptance set; status/citation presence and narrow branch checks are not full semantic answer scoring.'}
        (ROOT/'evaluation/chat_smoke_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    first = run('签注先问地址','我在北京要线下签注居住证，需要什么材料？','clarify',expected_field='address_changed')
    sid = first.get('session_id')
    if sid:
        run('否定条件承接','地址没变','clarify',sid,expected_field='proxy')
        run('本人办理后给证据','本人办','answer',sid,expected_sections=['BJ002:offline_materials'])
        run('切换事项清除旧条件','改问首次申领，我打算线上办理，需要什么材料？','clarify',sid,expected_field='initial_path')
    run('费用与时限同时覆盖','北京居住证地址变更收费多少、多久能办好？','answer',expected_sections=['BJ003:fees','BJ003:processing_time'])
    run('单位住房材料','我在北京，居住证还有效，搬进单位宿舍，自己办理地址变更，需要哪些材料？','answer',expected_sections=['BJ003:materials'])
    run('其他城市不套北京资料','上海居住证怎么签注？','out_of_scope')
    run('个人进度不伪造','帮我查居住证审批到哪一步了','unsupported')
    run('冲突条件需核对','在北京登记卡五个月，能不能申领居住证？','needs_review')
    save()
    raise SystemExit(0 if all(r['passed'] for r in records) else 1)

if __name__=='__main__':
    main()
