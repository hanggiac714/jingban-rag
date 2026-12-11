"""Read back five-district office citations and source versions from MySQL."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,time
from mysql_store import MySQLRepository
from supplemental_evidence import load_sources
from catalog import atomic,digest

def main():
    report=json.loads((ROOT/'evaluation/hk_location_live.json').read_text(encoding='utf-8'))
    coverage=json.loads((ROOT/'evaluation/knowledge_coverage.json').read_text(encoding='utf-8'))
    repo=MySQLRepository();checks=dict(real_16_cases=report.get('all_passed') is True and report.get('cases')==16,index_unchanged=report.get('active_pointer_unchanged') is True,office_coverage=coverage.get('hk_office_districts')==5 and len(coverage.get('missing_hk_office_districts',[]))==11)
    for row in report['records']:
        responses=row.get('responses',[])
        if not responses:checks[row['id']]=False;continue
        sid=responses[-1]['session_id'];turns=repo.list_turns(sid)
        checks[row['id']+'_stored']=len(turns)==len(responses) and all(all(t['response'].get(k)==r.get(k) for k in ['sources','confirmed_conditions','topic_results','unresolved_topics']) for t,r in zip(turns,responses))
        if row['id']=='hk_new_district_followups':
            state,_,_=repo.load_session(sid,time.time())
            checks['new_district_restored']=state.facts.get('district')=='丰台区'
            checks['new_turn_citations_independent']=[[s['source_id'] for s in t['response']['sources']] for t in turns]==[['BJHMHD_OFFICE'],['BJHMXC_OFFICE'],['BJHMFT_OFFICE']]
    for s in load_sources(ROOT/'review/hk_locations'):
        if s['district'] not in {'西城区','丰台区'}:continue
        with repo.connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT version_id FROM source_versions WHERE doc_id=%s',(s['source_id'],))
                checks[s['source_id']+'_version']=s['snapshot_sha256'] in {r['version_id'] for r in cursor.fetchall()}
    result=dict(all_passed=all(checks.values()),checks=checks,production_ready=False,restoration_method='Fresh MySQL reads',files={p:digest((ROOT/p).read_bytes()) for p in ['review/hk_locations/sources.json','review/hk_locations/manifest.json','evaluation/hk_location_live.json','evaluation/knowledge_coverage.json']})
    atomic(ROOT/'evaluation/hk_five_rollout.json',result)
    print(dict(all_passed=result['all_passed'],checks=checks))
    return 0 if result['all_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
