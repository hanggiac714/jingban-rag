"""Run expanded, authored conversation scenarios against the local API."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()

import json
import argparse
import re
from datetime import datetime
from urllib.request import urlopen
from smoke_chat import BASE,chat

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite',choices=['expanded','identity','temporary'],default='expanded')
    parser.add_argument('--url',default=BASE)
    args=parser.parse_args()
    suite=args.suite
    base=args.url.rstrip('/')
    scenario_file={'identity':'identity_scenarios.json','temporary':'temporary_scenarios.json','expanded':'dialogue_scenarios.json'}[suite]
    report_file=suite+'_chat_report.json'
    if suite=='temporary':
        # These branches read scoped supplemental evidence, not Milvus. Check
        # the API without claiming the full vector-dependent service is ready.
        with urlopen(base+'/',timeout=20) as response:
            api=json.load(response)
        if api.get('service')!='北京证件办事助手':
            raise RuntimeError('Unexpected API service')
        health={'status':'api_reachable','vector_store_required':False,
                'full_health_checked':False,'limits':'This suite uses no vector retrieval; API reachability is not full dependency readiness.'}
    else:
        with urlopen(base+'/health',timeout=20) as response:
            health=json.load(response)
    data=json.loads((ROOT/'evaluation'/scenario_file).read_text(encoding='utf-8'))
    records=[]
    def save():
        report={'kind':suite+'_live_development_acceptance','synthetic_messages':True,
                'scenario_count':len(data['scenarios']),'turn_count':len(records),
                'passed_turns':sum(x['passed'] for x in records),
                'all_passed':len(records)==sum(len(s['turns']) for s in data['scenarios']) and all(x['passed'] for x in records),
                'health_at_start':health,'records':records,
                'limits':'Authored development scenarios with status, evidence and limited text checks; not an independent accuracy measurement.'}
        (ROOT/'evaluation'/report_file).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    previous=ROOT/'evaluation'/report_file
    if previous.exists():
        archive=ROOT/'evaluation/chat_runs'
        archive.mkdir(exist_ok=True)
        (archive/(suite+'_before_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')).write_bytes(previous.read_bytes())
    for scenario in data['scenarios']:
        sid=None
        for index,turn in enumerate(scenario['turns']):
            response=chat(turn['message'],sid,base_url=base)
            sid=response.get('session_id') or sid
            answer=response.get('answer','')
            sections={s.get('section_id') for s in response.get('sources',[])}
            checks={'status':response.get('status')==turn['status']}
            if turn.get('field'):
                checks['clarification']=response.get('clarification_field')==turn['field']
            if turn.get('sections'):
                checks['sources']=set(turn['sections']).issubset(sections)
            checks['excluded_branches']=not any(word in answer for word in turn.get('forbidden',[]))
            checks['required_information']=all(word in answer for word in turn.get('required',[]))
            checks['required_patterns']=all(re.search(pattern,answer) for pattern in turn.get('required_patterns',[]))
            if turn.get('unresolved_topics') is not None:
                checks['unresolved_topics']=set(response.get('unresolved_topics',[]))==set(turn['unresolved_topics'])
            checks['natural_language']=not bool(re.search(r'(?<![A-Za-z0-9_])(?:address_changed|proxy|housing_type|permit_valid)(?![A-Za-z0-9_])',answer,re.I))
            record={'scenario_id':scenario['id'],'name':scenario['name'],'turn':index+1,
                    'message':turn['message'],'expected':turn,'checks':checks,
                    'passed':all(checks.values()),'response':response}
            records.append(record)
            print(json.dumps({k:record[k] for k in ['scenario_id','name','turn','passed','checks']},ensure_ascii=False),flush=True)
            save()
    save()
    raise SystemExit(0 if all(x['passed'] for x in records) else 1)

if __name__=='__main__':
    main()
