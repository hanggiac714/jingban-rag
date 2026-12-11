"""Restore conditional evidence and age corrections through fresh MySQL reads."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,time
import requests
from catalog import atomic,digest
from mysql_store import MySQLRepository

def main():
    report=json.loads((ROOT/'evaluation/outbound_materials_live.json').read_text(encoding='utf-8'))
    repository=MySQLRepository();checks=dict(live_14_passed=report.get('all_passed') is True and report.get('cases')==14,index_unchanged=report.get('active_pointer_unchanged') is True);examples=[]
    for name,minor in [('minor_materials_fee_office',True),('parent_and_child_ages',True),('correct_minor_to_sixteen',False)]:
        row=next(r for r in report['records'] if r['id']==name);final=row['responses'][-1];sid=final['session_id']
        state,revision,_=repository.load_session(sid,time.time());turns=repository.list_turns(sid)
        checks[name+'_age']=state.facts.get('age_under16') is minor
        checks[name+'_all_turn_data']=len(turns)==len(row['responses']) and all(all(stored['response'].get(key)==response.get(key) for key in ['sources','topic_results','unresolved_topics','evidence_items']) for stored,response in zip(turns,row['responses']))
        checks[name+'_conditional_source']=any(s['source_id']=='NHMINOR2023' for s in turns[-1]['response']['sources']) is minor
        examples.append(dict(id=name,session_id=sid,revision=revision,facts=state.facts,turn_sections=[[s['section_id'] for s in turn['response']['sources']] for turn in turns]))
    with requests.Session() as client:
        client.trust_env=False;r=client.get('http://127.0.0.1:8091/health',timeout=20);r.raise_for_status();health=r.json()
    checks['health']=health['status']=='ok' and health['session_storage']=='mysql' and health['data_mode']=='draft'
    checks['active_collection']=health['loaded_collection']==json.loads((ROOT/'run/active_index.json').read_text(encoding='utf-8'))['collection']
    output=dict(all_passed=all(checks.values()),checks=checks,examples=examples,health=health,counts=repository.statistics(),restoration_method='Fresh repository connections read exact persisted turn data; no extra API restart in this probe.',files={p:digest((ROOT/p).read_bytes()) for p in ['dialogue.py','supplemental_evidence.py','review/outbound_materials/sources.json','review/outbound_materials/evidence/NIA_HK_MINOR.txt','evaluation/outbound_materials_live.json','run/outbound_materials_tests_final.log']})
    atomic(ROOT/'evaluation/outbound_materials_rollout.json',output)
    print(dict(all_passed=output['all_passed'],checks=checks,source_versions=output['counts']['source_versions']))
    return 0 if output['all_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
