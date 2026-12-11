"""Real local API acceptance for scoped flow references; no index mutation."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,json,time,hashlib
from datetime import datetime
from zoneinfo import ZoneInfo
from catalog import atomic,digest

CASES=[
 dict(id='passport_flow_channel_clarification',messages=['我在北京首次办护照，办理流程是什么？','线下'],first_slot='channel',status='answer',sections=['NPFLOW2019:procedure'],terms=[['提交'],['受理'],['审核','审批'],['领取']],scope=True),
 dict(id='hk_replacement_offline_flow',messages=['我在北京，港澳通行证丢了，现场补发的办理流程是什么？'],status='answer',sections=['NHFLOW2023:procedure'],terms=[['提交'],['指纹'],['受理'],['领取']],scope=True),
 dict(id='passport_renewal_flow_and_fee',messages=['我在北京，护照换发，线下办理流程是什么，工本费多少？'],status='answer',sections=['NPFLOW2019:procedure','PP002:fees'],terms=[['120'],['领取']],scope=True),
 dict(id='passport_online_flow_gap',messages=['我在北京换发护照，全程网上办理的具体流程是什么？'],status='needs_review',sections=['OUTBOUND:online_conditions'],terms=[['尚未收录']],forbidden_sections=['NPFLOW2019:procedure']),
 dict(id='passport_extension_conflict',messages=['我是北京户口，在北京首次申请护照，最长多久，特殊情况可以延长30天吗？'],status='needs_review',sections=['NPTIME2019:processing_time','NPALTTIME2019:processing_time'],terms=[['不同'],['不能']]),
 dict(id='normal_time_thirty_year_old',messages=['我30岁，北京户口，在北京首次办护照一般多久？'],status='answer',sections=['PP001:processing_time'],terms=[['7'],['工作日']]),
 dict(id='old_identity_fee_regression',messages=['北京户口在北京到期换领身份证，工本费多少？'],status='answer',sections=['ID003:fees'],terms=[['20']]),
 dict(id='endorsement_stays_unsupported',messages=['北京港澳通行证旅游签注怎么办理？'],status='out_of_scope',sections=[],terms=[['尚未接入']]),
]

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--url',default='http://127.0.0.1:8091');parser.add_argument('--suite',choices=['flow','location','mixed','hk_location','materials','staff','applicant','residence','address','overseas'],default='flow');args=parser.parse_args()
    cases=CASES
    if args.suite=='overseas':
        from overseas_cases import CASES as overseas_cases
        cases=overseas_cases
    if args.suite=='address':
        from address_partial_cases import CASES as address_cases
        cases=address_cases
    if args.suite=='residence':
        from residence_flow_cases import CASES as residence_cases
        cases=residence_cases
    if args.suite=='location':
        from location_cases_v3 import CASES as location_cases
        cases=location_cases
    if args.suite=='mixed':
        from mixed_topic_cases_v2 import CASES as mixed_cases
        cases=mixed_cases
    import requests
    if args.suite=='applicant':
        from applicant_cases import CASES as applicant_cases
        cases=applicant_cases
    if args.suite=='staff':
        from staff_material_cases import CASES as staff_cases
        cases=staff_cases
    if args.suite=='materials':
        from outbound_material_cases_v5 import CASES as material_cases
        cases=material_cases
    if args.suite=='hk_location':
        from hk_location_cases_v3 import CASES as hk_cases
        cases=hk_cases
    client=requests.Session();client.trust_env=False
    output=ROOT/('evaluation/applicant_live.json' if args.suite=='applicant' else 'evaluation/staff_materials_live.json' if args.suite=='staff' else 'evaluation/outbound_materials_live.json' if args.suite=='materials' else 'evaluation/hk_location_live.json' if args.suite=='hk_location' else 'evaluation/mixed_topics_live.json' if args.suite=='mixed' else 'evaluation/citywide_location_live.json' if args.suite=='location' else 'evaluation/outbound_flow_live.json')
    if args.suite=='residence':output=ROOT/'evaluation/residence_flow_live.json'
    if args.suite=='address':output=ROOT/'evaluation/address_partial_live.json'
    if args.suite=='overseas':output=ROOT/'evaluation/overseas_live.json'
    if output.exists():atomic(output.with_name(output.stem+'_'+digest(output.read_bytes())[:12]+'.json'),json.loads(output.read_text(encoding='utf-8')))
    before=(ROOT/'run/active_index.json').read_bytes()
    report=dict(started_at=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),synthetic_messages=True,real_api=True,production_ready=False,
        suite=args.suite,cases_sha256=digest(json.dumps(cases,sort_keys=True,ensure_ascii=False).encode()),code_sha256={p:digest((ROOT/p).read_bytes()) for p in ['dialogue.py','applicant_guard.py','outbound.py','outbound_parts.py','residence_parts.py','residence_flow_cases.py','supplemental_evidence.py','regional_evidence.py','query_builder.py','verify_outbound_flow.py']},records=[],limits='Authored development checks. Scoped references, vector lookup and generation are separate paths; not an independent policy-validity assessment.')
    try:
        for case in cases:
            start=time.perf_counter();responses=[];sid=None
            try:
                for msg in case['messages']:
                    payload=dict(message=msg)
                    if sid:payload['session_id']=sid
                    response=client.post(args.url+'/api/chat',json=payload,timeout=85);response.raise_for_status()
                    result=response.json();responses.append(result);sid=result['session_id']
                answer=responses[-1]['answer'];last=responses[-1];actual={s.get('section_id') for s in last.get('sources',[])}
                checks=dict(status=last['status']==case['status'],sections=set(case['sections']).issubset(actual),terms=all(any(term in answer for term in alternatives) for alternatives in case['terms']),scope=not case.get('scope') or '现场基本流程' in answer,clarification=not case.get('first_slot') or responses[0].get('clarification_field')==case['first_slot'],forbidden=not set(case.get('forbidden_sections',[])).intersection(actual))
                if 'unresolved' in case:checks['unresolved_topics']=set(last.get('unresolved_topics',[]))==set(case['unresolved'])
                if 'topic_statuses' in case:checks['topic_statuses']=all(last.get('topic_results',{}).get(k,{}).get('status')==v for k,v in case['topic_statuses'].items())
                if case.get('empty_conditions'):checks['empty_conditions']=last.get('confirmed_conditions')=={}
                if 'absent_conditions' in case:checks['absent_conditions']=not any(key in last.get('confirmed_conditions',{}) for key in case['absent_conditions'])
                if 'empty_condition_turns' in case:checks['empty_condition_turns']=all(responses[i].get('clarification_field')=='applicant' and responses[i].get('confirmed_conditions')=={} for i in case['empty_condition_turns'])
                if 'forbidden_answer_terms' in case:checks['forbidden_answer_terms']=not any(term in answer for term in case['forbidden_answer_terms'])
                if 'turn_sections' in case:checks['turn_sections']=len(responses)==len(case['turn_sections']) and all(set(expected)=={s['section_id'] for s in response.get('sources',[])} for response,expected in zip(responses,case['turn_sections']))
                if 'required_turn_sections' in case:checks['required_turn_sections']=len(responses)==len(case['required_turn_sections']) and all(set(expected).issubset({s['section_id'] for s in response.get('sources',[])}) for response,expected in zip(responses,case['required_turn_sections']))
                if 'forbidden_turn_sections' in case:checks['forbidden_turn_sections']=len(responses)==len(case['forbidden_turn_sections']) and all(not set(forbidden).intersection({s['section_id'] for s in response.get('sources',[])}) for response,forbidden in zip(responses,case['forbidden_turn_sections']))
                bound={s['source_id']:s for s in last.get('sources',[])}
                if case.get('materials_original_only'):
                    material_ids={sid for sid,s in bound.items() if s['section_kind']=='materials'}
                    material_items=[item for item in last.get('evidence_items',[]) if any(ref['source_id'] in material_ids for ref in item.get('evidence',[]))]
                    checks['materials_original_only']=bool(material_items) and all(len(item['evidence'])==1 and item['text'].endswith(item['evidence'][0]['quote']) for item in material_items)
                if 'complete_source' in case:
                    scoped=bound.get(case['complete_source'])
                    checks['complete_conditional_clauses']=bool(scoped) and all(line in answer for line in scoped['text'].splitlines() if line.strip())
                checks['reference_binding']=len(bound)==len(last.get('sources',[])) and all(ref['source_id'] in bound and ref['quote'] in bound[ref['source_id']]['text'] for item in last.get('evidence_items',[]) for ref in item.get('evidence',[]))
                row=dict(id=case['id'],case=case,passed=all(checks.values()),checks=checks,responses=responses)
            except Exception as exc:
                row=dict(id=case['id'],case=case,passed=False,error_type=type(exc).__name__,responses=responses)
                if isinstance(exc,requests.HTTPError) and exc.response is not None:
                    row['http_status']=exc.response.status_code
                    try:row['error_detail']=exc.response.json().get('detail')
                    except ValueError:pass
            row['seconds']=time.perf_counter()-start;report['records'].append(row);atomic(output,report)
            print(case['id'],row['passed'],row.get('checks',row.get('error_type')),flush=True)
        report.update(passed=sum(r['passed'] for r in report['records']),cases=len(cases),active_pointer_unchanged=(ROOT/'run/active_index.json').read_bytes()==before)
        report['all_passed']=report['passed']==report['cases'] and report['active_pointer_unchanged'];atomic(output,report)
        print(json.dumps({k:report[k] for k in ['passed','cases','all_passed','active_pointer_unchanged']}))
    finally:client.close()
    return 0 if report['all_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
