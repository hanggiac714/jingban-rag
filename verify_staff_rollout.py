"""Read persisted group changes and conditional sources after real API checks."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,time
import requests
from catalog import atomic,digest
from mysql_store import MySQLRepository

def main():
    staff=json.loads((ROOT/'evaluation/staff_materials_live.json').read_text(encoding='utf-8'))
    materials=json.loads((ROOT/'evaluation/outbound_materials_live.json').read_text(encoding='utf-8'))
    repository=MySQLRepository();checks=dict(staff_10_passed=staff.get('all_passed') is True and staff.get('cases')==10,materials_14_passed=materials.get('all_passed') is True and materials.get('cases')==14,index_unchanged=staff.get('active_pointer_unchanged') and materials.get('active_pointer_unchanged'));examples=[]
    for name,group,sid_source in [('change_registered_to_ordinary','ordinary',None),('change_military_to_registered','registered_staff','NHSTAFF2023'),('registered_office_fee_materials','registered_staff','NHSTAFF2023')]:
        row=next(r for r in staff['records'] if r['id']==name);final=row['responses'][-1];sid=final['session_id'];state,revision,_=repository.load_session(sid,time.time());turns=repository.list_turns(sid)
        checks[name+'_group']=state.facts.get('applicant_group')==group
        checks[name+'_exact_turns']=len(turns)==len(row['responses']) and all(all(stored['response'].get(k)==response.get(k) for k in ['sources','evidence_items','topic_results','unresolved_topics']) for stored,response in zip(turns,row['responses']))
        ids={s['source_id'] for s in turns[-1]['response']['sources']}
        checks[name+'_selected_source']=sid_source in ids if sid_source else not ids.intersection({'NHMIL2023','NHSTAFF2023'})
        examples.append(dict(id=name,session_id=sid,facts=state.facts,revision=revision,turn_sections=[[s['section_id'] for s in turn['response']['sources']] for turn in turns]))
    with requests.Session() as client:
        client.trust_env=False;r=client.get('http://127.0.0.1:8091/health',timeout=20);r.raise_for_status();health=r.json()
    checks['health']=health['status']=='ok' and health['session_storage']=='mysql' and health['data_mode']=='draft'
    checks['collection']=health['loaded_collection']==json.loads((ROOT/'run/active_index.json').read_text(encoding='utf-8'))['collection']
    report=dict(all_passed=all(checks.values()),checks=checks,examples=examples,health=health,counts=repository.statistics(),restoration_method='New repository connections read exact stored turns without an extra service restart.',files={p:digest((ROOT/p).read_bytes()) for p in ['dialogue.py','supplemental_evidence.py','review/outbound_materials/sources.json','evaluation/staff_materials_live.json','evaluation/outbound_materials_live.json','run/staff_materials_tests_final.log']})
    atomic(ROOT/'evaluation/staff_materials_rollout.json',report)
    print(dict(all_passed=report['all_passed'],checks=checks,source_versions=report['counts']['source_versions']))
    return 0 if report['all_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
