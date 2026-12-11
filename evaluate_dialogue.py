"""Frozen end-to-end development checks; semantic review is explicitly separate."""
from runtime_paths import configure_runtime, ROOT
configure_runtime()
import argparse, json, time, uuid
from pathlib import Path
from datetime import datetime, timezone
from catalog import atomic, digest
from supplemental_evidence import load_sources
from runtime_identity import require_runtime_identity,RuntimeIdentityError

REGISTRIES = ['identity','outbound','beijing_locations','hk_locations','outbound_materials','residence_flow','overseas','outbound_online_v2']

def read_cases(home):
    cases=[json.loads(line) for line in (home/'cases.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    if not cases or len({c['id'] for c in cases})!=len(cases): raise ValueError('Empty or duplicate cases')
    for c in cases:
        if c.get('origin')!='assistant_authored_development':
            raise ValueError('This runner currently accepts development labels only; do not relabel independent data')
        if not c.get('messages') or len(c['messages'])!=len(c.get('expected_turns',[])): raise ValueError('One label per turn required')
        for t in c['expected_turns']:
            if not t.get('status') or 'facts' not in t or 'evidence_groups' not in t: raise ValueError('Incomplete turn labels')
    return cases

def inputs(home):
    m=json.loads((ROOT/'run/active_index.json').read_text(encoding='utf-8'))
    paths={'run/active_index.json',m['documents_path'],m['sections_path'],'config/project.ini'}
    paths.update(m['input_hashes'])
    paths.update(p.relative_to(ROOT).as_posix() for p in ROOT.glob('*.py'))
    for name in REGISTRIES:
        paths.add(f'review/{name}/sources.json')
        paths.update(s['snapshot_path'] for s in load_sources(ROOT/'review'/name))
    docs=json.loads((ROOT/m['documents_path']).read_text(encoding='utf-8'))
    paths.update(d['snapshot_path'] for d in docs)
    return dict(files={p:digest((ROOT/p).read_bytes()) for p in sorted(paths)},cases_sha256=digest((home/'cases.jsonl').read_bytes()))

def freeze(home):
    read_cases(home)
    if (home/'freeze.json').exists(): raise FileExistsError('Do not overwrite frozen inputs')
    atomic(home/'freeze.json',dict(created_at=datetime.now(timezone.utc).isoformat(),inputs=inputs(home),independent_evaluation=False,policy='hybrid',data_mode='draft',model='qwen-plus',rubric_version=1,runtime_identity_protocol=1))

def verify(home):
    f=json.loads((home/'freeze.json').read_text(encoding='utf-8'))
    if f['inputs']!=inputs(home): raise ValueError('Frozen inputs changed; retain first results and create a new version')
    return f

def source_catalog():
    m=json.loads((ROOT/'run/active_index.json').read_text(encoding='utf-8'))
    rows=[json.loads(l) for l in (ROOT/m['sections_path']).read_text(encoding='utf-8').splitlines()]
    catalog={s['doc_id']+':'+s['section_kind']:dict(text=s['text'],version_id=s['version_id']) for s in rows}
    for name in REGISTRIES:
        for s in load_sources(ROOT/'review'/name):
            catalog[s['source_id']+':'+s['section_kind']]=dict(text=s['text'],version_id=s['snapshot_sha256'])
    return catalog

def score_turn(label, response, catalog):
    sources=response.get('sources',[]); ids=[s.get('source_id') for s in sources]
    by_id={s.get('source_id'):s for s in sources}; sections={s.get('section_id') for s in sources}
    groups=label['evidence_groups']; covered=sum(bool(set(g)&sections) for g in groups)
    checks=dict(status=response.get('status')==label['status'],
        facts=all(type(response.get('confirmed_conditions',{}).get(k)) is type(v) and response['confirmed_conditions'][k]==v for k,v in label['facts'].items()),
        evidence_groups=covered==len(groups),
        forbidden_sections=not sections.intersection(label.get('forbidden_sections',[])),
        unresolved_topics=set(label.get('unresolved_topics',[]))<=set(response.get('unresolved_topics',[])),
        unique_source_ids=len(ids)==len(set(ids)),
        source_versions=all(s.get('section_id') in catalog and s.get('text')==catalog[s['section_id']]['text'] and s.get('version_id')==catalog[s['section_id']]['version_id'] for s in sources))
    if 'clarification_field' in label: checks['clarification']=response.get('clarification_field')==label['clarification_field']
    refs=[r for item in response.get('evidence_items',[]) for r in item.get('evidence',[])]
    valid=sum(isinstance(r.get('quote'),str) and bool(r['quote']) and r.get('source_id') in by_id and r['quote'] in by_id[r['source_id']].get('text','') for r in refs)
    checks['quote_bindings']=valid==len(refs)
    if groups: checks['nonempty_claim_evidence']=bool(refs)
    if label.get('no_sources'): checks['no_sources']=not sources and not refs
    if 'absent_facts' in label:
        checks['absent_facts']=all(k not in response.get('confirmed_conditions',{}) for k in label['absent_facts'])
    if 'forbidden_topics' in label:
        checks['forbidden_topics']=isinstance(response.get('topic_results'),dict) and not set(label['forbidden_topics']).intersection(response['topic_results'])
    # Literal probes are diagnostic only: occurrence does not establish semantic support.
    return dict(checks=checks,structural_passed=all(checks.values()),evidence_groups_covered=covered,evidence_groups_required=len(groups),valid_quote_bindings=valid,quote_bindings=len(refs),literal_probes={p:p in response.get('answer','') for p in label.get('literal_probes',[])},semantic_review='pending')

def summarize(records):
    scored=[t for r in records for t in r['turns'] if 'score' in t]
    errors=sum('error' in t for r in records for t in r['turns'])
    return dict(completed_turns=len(scored),error_turns=errors,
        structural_passed_turns=sum(t['score']['structural_passed'] for t in scored),
        dimensions={k:dict(passed=sum(t['score']['checks'][k] for t in scored if k in t['score']['checks']),total=sum(k in t['score']['checks'] for t in scored)) for k in sorted({k for t in scored for k in t['score']['checks']})},
        evidence_groups=dict(covered=sum(t['score']['evidence_groups_covered'] for t in scored),required=sum(t['score']['evidence_groups_required'] for t in scored)),
        quote_bindings=dict(valid=sum(t['score']['valid_quote_bindings'] for t in scored),total=sum(t['score']['quote_bindings'] for t in scored)),
        semantic_review_pending=len(scored),independent_evaluation=False)

def check_report(home):
    """Read saved development checks, without live API or current-code verification.

    0 = structural checks passed, 2 = failed/skipped turns, 3 = invalid report.
    This is neither a semantic judge nor a tamper-proof report signature.
    """
    try:
        cases=read_cases(home)
        frozen=json.loads((home/'freeze.json').read_text(encoding='utf-8'))
        report=json.loads((home/'report.json').read_text(encoding='utf-8'))
        if frozen['inputs']['cases_sha256']!=digest((home/'cases.jsonl').read_bytes()):
            raise ValueError('case_hash_mismatch')
        if report['freeze_sha256']!=digest((home/'freeze.json').read_bytes()):
            raise ValueError('freeze_hash_mismatch')
        if report.get('inputs_unchanged') is not True or report.get('independent_evaluation') is not False:
            raise ValueError('missing_completion_or_wrong_scope')
        if frozen.get('runtime_identity_protocol')==1:
            if report.get('runtime_identity_verified_before_and_after') is not True:
                raise ValueError('runtime_identity_not_verified')
            require_runtime_identity(frozen,report['health'])
            require_runtime_identity(frozen,report['final_health'])
        planned=sum(len(c['messages']) for c in cases)
        records=report['records']
        if (type(report.get('planned_turns')) is not int or report['planned_turns']!=planned
                or report.get('completed_cases')!=len(cases)
                or [r['id'] for r in records]!=[c['id'] for c in cases]):
            raise ValueError('case_manifest_mismatch')
        failures=[];skipped=0
        for case,row in zip(cases,records):
            turns=row['turns']
            if not turns or len(turns)>len(case['messages']): raise ValueError('invalid_turn_count')
            skipped+=len(case['messages'])-len(turns)
            for index,turn in enumerate(turns):
                if turn['payload']['message']!=case['messages'][index]: raise ValueError('message_mismatch')
                if 'error' in turn:
                    if 'score' in turn or index!=len(turns)-1: raise ValueError('invalid_error_turn')
                    failures.append(dict(case_id=case['id'],turn=index+1,checks=['execution_error']))
                    continue
                if turn.get('http_status')!=200 or not isinstance(turn.get('response'),dict):
                    raise ValueError('missing_success_response')
                score=turn['score'];checks=score['checks'];label=case['expected_turns'][index]
                required={'status','facts','evidence_groups','forbidden_sections','unresolved_topics',
                          'unique_source_ids','source_versions','quote_bindings'}
                if label['evidence_groups']: required.add('nonempty_claim_evidence')
                if 'clarification_field' in label: required.add('clarification')
                if label.get('no_sources'): required.add('no_sources')
                if 'absent_facts' in label: required.add('absent_facts')
                if 'forbidden_topics' in label: required.add('forbidden_topics')
                if not required<=checks.keys() or any(type(v) is not bool for v in checks.values()):
                    raise ValueError('incomplete_or_invalid_checks')
                if type(score['structural_passed']) is not bool or score['structural_passed']!=all(checks.values()):
                    raise ValueError('inconsistent_turn_result')
                bad=[k for k,v in checks.items() if not v]
                if bad: failures.append(dict(case_id=case['id'],turn=index+1,checks=bad))
            if len(turns)<len(case['messages']) and 'error' not in turns[-1]:
                raise ValueError('unexplained_missing_turns')
        summary=summarize(records)
        if report['summary']!=summary: raise ValueError('summary_mismatch')
        code=2 if failures or skipped else 0
        return code,dict(exit_code=code,scope='saved_development_structural_checks',
            planned_turns=planned,skipped_turns=skipped,summary=summary,failures=failures,
            semantic_correctness='not_assessed',current_runtime='not_assessed')
    except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError):
        return 3,dict(exit_code=3,scope='saved_development_structural_checks',
                      error='invalid_or_incomplete_report',semantic_correctness='not_assessed')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['freeze','run','check'])
    p.add_argument('--home',type=Path,default=ROOT/'evaluation/dialogue_v1')
    p.add_argument('--url',default='http://127.0.0.1:8091')
    a=p.parse_args(argv)
    if a.action=='freeze':
        freeze(a.home)
        return 0
    if a.action=='run':
        try:
            run(a.home,a.url.rstrip('/'))
        except RuntimeIdentityError as exc:
            print(json.dumps(dict(exit_code=3,error=str(exc),scope='runtime_code_version_preflight_or_postcheck')))
            return 3
        except Exception:
            print(json.dumps(dict(exit_code=3,error='evaluation_interrupted_or_invalid_inputs',
                                  scope='development_structural_checks')))
            return 3
    code,result=check_report(a.home)
    print(json.dumps(result,ensure_ascii=False))
    return code

def run(home,url):
    import requests
    from urllib.parse import urlparse
    parsed=urlparse(url)
    if parsed.scheme!='http' or parsed.hostname!='127.0.0.1' or parsed.path not in {'','/'}: raise ValueError('Only local evaluation API is supported')
    cases=read_cases(home); frozen=verify(home); cat=source_catalog()
    for c in cases:
        for t in c['expected_turns']:
            if any(not g or not set(g)<=set(cat) for g in t['evidence_groups']): raise ValueError('Unknown expected evidence')
    report=dict(records=[],independent_evaluation=False,freeze_sha256=digest((home/'freeze.json').read_bytes()),model_configuration_scope='health model name and frozen client code; provider internals not pinned')
    with requests.Session() as client:
        client.trust_env=False
        h=client.get(url+'/health',timeout=30);h.raise_for_status();health=h.json()
        if any(health.get(k)!=v for k,v in dict(retrieval_mode=frozen['policy'],data_mode=frozen['data_mode'],model=frozen['model'],session_storage='mysql').items()): raise ValueError('Service configuration differs from freeze')
        pointer=json.loads((ROOT/'run/active_index.json').read_text(encoding='utf-8'))
        if health.get('loaded_collection')!=pointer['collection']: raise ValueError('Running service uses a different collection')
        try:
            require_runtime_identity(frozen,health)
        except RuntimeIdentityError as exc:
            with (home/'preflight_rejections.jsonl').open('a',encoding='utf-8') as handle:
                handle.write(json.dumps(dict(checked_at=datetime.now(timezone.utc).isoformat(),reason=str(exc),chat_requests=0,model_calls=0))+'\n')
            raise
        # Preflight rejection is retryable after restart; an actual run remains exclusive.
        with (home/'started.json').open('x',encoding='utf-8') as handle:
            json.dump(dict(started_at=datetime.now(timezone.utc).isoformat(),freeze_sha256=digest((home/'freeze.json').read_bytes())),handle)
        report['health']=health
        for c in cases:
            row=dict(id=c['id'],category=c['category'],turns=[]);report['records'].append(row);sid=None
            for msg,label in zip(c['messages'],c['expected_turns']):
                payload=dict(message=msg,request_id=str(uuid.uuid4()))
                if sid:payload['session_id']=sid
                turn=dict(payload=payload);row['turns'].append(turn);start=time.perf_counter()
                try:
                    resp=client.post(url+'/api/chat',json=payload,timeout=150)
                    turn['http_status']=resp.status_code
                    if resp.status_code!=200:
                        turn['error']='http_failure';turn['error_response']=resp.json();break
                    result=resp.json();sid=result['session_id'];turn['response']=result;turn['score']=score_turn(label,result,cat)
                except requests.RequestException as exc:
                    turn['error']=type(exc).__name__;break
                finally:
                    turn['http_wall_seconds']=time.perf_counter()-start
                    report['summary']=summarize(report['records']);atomic(home/'report.json',report)
            print(c['id'],flush=True)
        final=client.get(url+'/health',timeout=30);final.raise_for_status()
        report['final_health']=final.json()
        try:require_runtime_identity(frozen,report['final_health'])
        except RuntimeIdentityError as exc:
            report['runtime_postcheck_error']=str(exc);atomic(home/'report.json',report);raise
        report['runtime_identity_verified_before_and_after']=True
    verify(home)
    report['completed_cases']=len(report['records']);report['planned_turns']=sum(len(c['messages']) for c in cases)
    report['inputs_unchanged']=True;report['summary']=summarize(report['records']);atomic(home/'report.json',report)
    review=[dict(case_id=r['id'],turn=i+1,request_id=t['response']['request_id'],status='pending',claim_support=None,critical_facts=None,severe_errors=None,notes='',reviewer='',reviewer_relationship='') for r in report['records'] for i,t in enumerate(r['turns']) if 'response' in t]
    atomic(home/'semantic_review.json',dict(independent_review=False,instructions='Read each response claim against frozen evidence and labels; literal matches and quote substrings are not semantic scores. Do not modify first-run report.',items=review))
    print(json.dumps(report['summary'],ensure_ascii=False))

if __name__=='__main__':
    raise SystemExit(main())
