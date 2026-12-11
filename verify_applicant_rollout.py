"""Verify persisted single-applicant reset and old-turn evidence retention."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,time
import requests
from catalog import atomic,digest
from mysql_store import MySQLRepository

def main():
    report=json.loads((ROOT/'evaluation/applicant_live.json').read_text(encoding='utf-8'))
    materials=json.loads((ROOT/'evaluation/outbound_materials_live.json').read_text(encoding='utf-8'))
    repo=MySQLRepository();checks=dict(applicant_8_passed=report.get('all_passed') is True and report.get('cases')==8,materials_14_passed=materials.get('all_passed') is True and materials.get('cases')==14,index_unchanged=report.get('active_pointer_unchanged') and materials.get('active_pointer_unchanged'));examples=[]
    for name in ['fresh_selected_person','switch_minor_to_sister','existing_staff_then_multiple']:
        row=next(r for r in report['records'] if r['id']==name);sid=row['responses'][-1]['session_id'];state,revision,_=repo.load_session(sid,time.time());turns=repo.list_turns(sid)
        checks[name+'_stored_turns']=len(turns)==len(row['responses']) and all(all(stored['response'].get(k)==response.get(k) for k in ['sources','confirmed_conditions','clarification_field']) for stored,response in zip(turns,row['responses']))
        if name=='existing_staff_then_multiple':
            checks[name+'_pending_reset']=state.facts=={} and state.pending_slot=='applicant' and state.topics==[]
            checks[name+'_old_evidence_retained']='NHSTAFF2023' in {s['source_id'] for s in turns[0]['response']['sources']} and turns[-1]['response']['sources']==[]
        else:checks[name+'_fresh_profile']=state.facts.get('age_under16') is False and 'district' not in state.facts and state.facts.get('applicant_group')=='ordinary'
        examples.append(dict(id=name,session_id=sid,revision=revision,facts=state.facts,pending_slot=state.pending_slot,turn_sections=[[s['section_id'] for s in t['response']['sources']] for t in turns]))
    with requests.Session() as client:
        client.trust_env=False;r=client.get('http://127.0.0.1:8091/health',timeout=20);r.raise_for_status();health=r.json()
    checks['health']=health['status']=='ok' and health['session_storage']=='mysql'
    checks['active_collection']=health['loaded_collection']==json.loads((ROOT/'run/active_index.json').read_text(encoding='utf-8'))['collection']
    output=dict(all_passed=all(checks.values()),checks=checks,examples=examples,health=health,restoration_method='Fresh MySQL repository reads, no additional API restart in this probe.',files={p:digest((ROOT/p).read_bytes()) for p in ['applicant_guard.py','dialogue.py','evaluation/business_coverage.json','evaluation/applicant_live.json','evaluation/outbound_materials_live.json','run/applicant_coverage_tests_final.log']})
    atomic(ROOT/'evaluation/applicant_rollout.json',output)
    print(dict(all_passed=output['all_passed'],checks=checks))
    return 0 if output['all_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
