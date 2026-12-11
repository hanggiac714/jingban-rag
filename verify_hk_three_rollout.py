"""Verify stored multi-district citations and current development API health."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,time
import requests
from mysql_store import MySQLRepository
from catalog import atomic,digest

def main():
    report=json.loads((ROOT/'evaluation/hk_location_live.json').read_text(encoding='utf-8'))
    mixed=json.loads((ROOT/'evaluation/mixed_topics_live.json').read_text(encoding='utf-8'))
    repository=MySQLRepository();checks=dict(hk_12_passed=report.get('all_passed') is True and report.get('cases')==12,mixed_12_passed=mixed.get('all_passed') is True and mixed.get('cases')==12,index_unchanged=report.get('active_pointer_unchanged') and mixed.get('active_pointer_unchanged'));examples=[]
    for name,district in [('hk_three_district_followups','朝阳区'),('hk_from_gap_back_to_collected','通州区'),('tongzhou_hk_replacement_fee','通州区')]:
        row=next(r for r in report['records'] if r['id']==name)
        final=row['responses'][-1];sid=final['session_id']
        state,revision,_=repository.load_session(sid,time.time())
        turns=repository.list_turns(sid)
        checks[name+'_all_turns']=len(turns)==len(row['responses']) and all(all(stored['response'].get(key)==response.get(key) for key in ['sources','topic_results','unresolved_topics']) for stored,response in zip(turns,row['responses']))
        checks[name+'_district']=state.facts.get('district')==district
        examples.append(dict(id=name,session_id=sid,revision=revision,facts=state.facts,turn_sections=[[s['section_id'] for s in turn['response']['sources']] for turn in turns]))
    with requests.Session() as client:
        client.trust_env=False;response=client.get('http://127.0.0.1:8091/health',timeout=20);response.raise_for_status();health=response.json()
    checks['health']=health['status']=='ok' and health['session_storage']=='mysql' and health['knowledge_documents']==17 and health['knowledge_sections']==136
    checks['collection']=health['loaded_collection']==json.loads((ROOT/'run/active_index.json').read_text(encoding='utf-8'))['collection']
    output=dict(all_passed=all(checks.values()),checks=checks,examples=examples,health=health,counts=repository.statistics(),restoration_method='Fresh MySQLRepository connections; reads exact turn citation/topic data without another service restart.',files={p:digest((ROOT/p).read_bytes()) for p in ['outbound_parts.py','review/hk_locations/sources.json','evaluation/hk_location_live.json','evaluation/mixed_topics_live.json','run/hk_three_district_tests_final.log']})
    atomic(ROOT/'evaluation/hk_three_rollout.json',output)
    print(dict(all_passed=output['all_passed'],checks=checks,source_versions=output['counts']['source_versions']))
    return 0 if output['all_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
