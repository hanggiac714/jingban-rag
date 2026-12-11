"""Fresh MySQL readback for scoped overseas applicant evidence."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,time
from mysql_store import MySQLRepository
from catalog import atomic,digest

def main():
    report=json.loads((ROOT/'evaluation/overseas_live.json').read_text(encoding='utf-8'))
    checks=dict(real_api=report.get('all_passed') is True,index_unchanged=report.get('active_pointer_unchanged') is True)
    repo=MySQLRepository()
    for row in report['records']:
        responses=row.get('responses',[])
        if not responses:checks[row['id']]=False;continue
        sid=responses[-1]['session_id'];turns=repo.list_turns(sid);state,_,_=repo.load_session(sid,time.time())
        checks[row['id']+'_stored']=len(turns)==len(responses) and all(all(t['response'].get(k)==r.get(k) for k in ['sources','confirmed_conditions','unresolved_topics','topic_results','clarification_field']) for t,r in zip(turns,responses))
        ids={s['source_id'] for s in turns[-1]['response'].get('sources',[])}
        if row['id'].startswith('overseas_'):
            checks[row['id']+'_scoped']=state.facts.get('applicant_group')=='overseas_settled' and 'BJOVERSEAS2026' in ids
            checks[row['id']+'_no_ordinary_materials']=not any(s['section_id'] in {'HM001:materials','HM002:materials','HM003:materials'} for s in turns[-1]['response'].get('sources',[]))
        else:checks[row['id']+'_no_scoped_reference']='BJOVERSEAS2026' not in ids
    source=json.loads((ROOT/'review/overseas/sources.json').read_text(encoding='utf-8'))['sources'][0]
    with repo.connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute('SELECT version_id FROM source_versions WHERE doc_id=%s',('BJOVERSEAS2026',))
            checks['version_registered']=source['snapshot_sha256'] in {r['version_id'] for r in cursor.fetchall()}
    result=dict(all_passed=all(checks.values()),checks=checks,production_ready=False,restoration_method='Fresh MySQL reads',files={p:digest((ROOT/p).read_bytes()) for p in ['dialogue.py','outbound.py','outbound_parts.py','overseas_evidence.py','review/overseas/sources.json','evaluation/overseas_live.json']})
    atomic(ROOT/'evaluation/overseas_storage.json',result)
    print(dict(all_passed=result['all_passed'],checks=checks))
    return 0 if result['all_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
