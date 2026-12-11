"""Read back residence-flow turns and source versions from fresh MySQL connections."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,time,argparse
from mysql_store import MySQLRepository
from catalog import atomic,digest

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite',choices=['residence','address'],default='residence')
    args=parser.parse_args()
    report_path='evaluation/address_partial_live.json' if args.suite=='address' else 'evaluation/residence_flow_live.json'
    output_path='evaluation/address_partial_storage.json' if args.suite=='address' else 'evaluation/residence_storage_live.json'
    report=json.loads((ROOT/report_path).read_text(encoding='utf-8'))
    repo=MySQLRepository();checks=dict(real_api_cases=report.get('all_passed') is True,index_unchanged=report.get('active_pointer_unchanged') is True)
    for row in report['records']:
        responses=row.get('responses',[])
        if not responses:checks[row['id']]=False;continue
        sid=responses[-1]['session_id'];turns=repo.list_turns(sid)
        checks[row['id']+'_stored']=len(turns)==len(responses) and all(all(t['response'].get(k)==r.get(k) for k in ['sources','topic_results','unresolved_topics','confirmed_conditions']) for t,r in zip(turns,responses))
        if row['id'] in {'initial_flow_channel','endorsement_channel_followup','address_channel_followup'}:
            state,_,_=repo.load_session(sid,time.time())
            expected='offline' if row['id']=='initial_flow_channel' else 'online'
            checks[row['id']+'_channel_topic_restored']=state.facts.get('channel')==expected and state.topics==['procedure'] and 'proxy' not in state.facts
        if row['id']=='online_materials_all_fields':
            state,_,_=repo.load_session(sid,time.time())
            checks['mixed_requested_topics_restored']=set(state.topics)=={'materials','procedure','fees','channels'} and state.facts.get('channel')=='online'
            checks['mixed_material_gap_preserved']=set(turns[-1]['response'].get('unresolved_topics',[]))=={'materials','procedure'}
            ids=[s['section_id'] for s in turns[-1]['response'].get('sources',[])]
            checks['mixed_channel_reference_not_duplicated']=ids.count('BJ002:endorsement_channels')==1 and 'BJ002:offline_materials' not in ids
        if args.suite=='address':
            state,_,_=repo.load_session(sid,time.time())
            checks[row['id']+'_no_unnecessary_proxy']=state.facts.get('matter')=='address_change' and 'proxy' not in state.facts
            ids={s['section_id'] for s in turns[-1]['response'].get('sources',[])}
            checks[row['id']+'_no_fallback_materials']='BJ003:materials' not in ids
            if row['id'].startswith('expired_'):
                checks[row['id']+'_expired_restored']=state.facts.get('permit_valid') is False
                checks[row['id']+'_no_invented_duration']='expiry_status' not in state.facts
                checks[row['id']+'_no_normal_flow_or_time']=not ids.intersection({'RCGENERAL2020:procedure','BJ003:processing_time'})
    with repo.connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute('SELECT doc_id FROM source_versions WHERE doc_id IN (%s,%s,%s)',('RCFLOW2016','RCONLINE2026','RCGENERAL2020'))
            checks['reference_versions_registered']={r['doc_id'] for r in cursor.fetchall()}=={'RCFLOW2016','RCONLINE2026','RCGENERAL2020'}
    result=dict(all_passed=all(checks.values()),checks=checks,restoration_method='fresh MySQL repository reads',production_ready=False,files={p:digest((ROOT/p).read_bytes()) for p in ['dialogue.py','residence_parts.py','review/residence_flow/sources.json',report_path]})
    atomic(ROOT/output_path,result)
    print(dict(all_passed=result['all_passed'],checks=checks))
    return 0 if result['all_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
