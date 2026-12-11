"""Offline review checklist validation, not an automatic semantic judge."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,json
from pathlib import Path
from catalog import digest,encoded
from evaluate_dialogue import check_report

DIMENSIONS=('claim_support','critical_facts','severe_errors')

def response_hash(response):
    return digest(json.dumps(response,ensure_ascii=False,sort_keys=True).encode())

def context(home):
    code,gate=check_report(home)
    if code==3:raise ValueError('Invalid structural report')
    report=json.loads((home/'report.json').read_text(encoding='utf-8'))
    rows=[]
    for case in report['records']:
        for index,turn in enumerate(case['turns'],1):
            if 'response' not in turn:continue
            response=turn['response']
            if response['request_id']!=turn['payload']['request_id']:raise ValueError('Response request mismatch')
            rows.append(dict(case_id=case['id'],turn=index,request_id=response['request_id'],response_sha256=response_hash(response)))
    binding={name:digest((home/name).read_bytes()) for name in ('cases.jsonl','freeze.json','report.json')}
    return code,gate,rows,binding

def prepare(home,path):
    _,_,rows,binding=context(home)
    value=dict(schema_version=1,bindings=binding,
        instructions='逐条对照回答、冻结依据和关键业务条件。claim_support/critical_facts为true表示通过；severe_errors为true表示存在严重错误。待复核不得填为通过。',
        items=[dict(row,status='pending',claim_support=None,critical_facts=None,severe_errors=None,
                    notes='',reviewer='',reviewer_relationship='') for row in rows])
    # Never replace an old review or create directories for a misspelled home.
    with path.open('xb') as handle:handle.write(encoded(value))
    return value

def check(home,path):
    scope='saved_development_review_checklist'
    try:
        structural_code,gate,expected,binding=context(home)
        if not path.exists():
            return 2,dict(exit_code=2,scope=scope,status='review_missing',planned_turns=gate['planned_turns'],
                structural_exit_code=structural_code,independent_evaluation=False)
        review=json.loads(path.read_text(encoding='utf-8'))
        if type(review.get('schema_version')) is not int or review['schema_version']!=1 or review['bindings']!=binding:
            raise ValueError('Review binding mismatch')
        items=review['items']
        if not isinstance(items,list) or len(items)!=len(expected):raise ValueError('Incomplete or extra review rows')
        pending=0;failures=[];relationships={};reviewed=0
        for wanted,row in zip(expected,items):
            if any(type(row.get(k)) is not type(v) or row.get(k)!=v for k,v in wanted.items()):
                raise ValueError('Wrong turn or response hash')
            if row['status']=='pending':
                if any(row.get(k) is not None for k in DIMENSIONS):raise ValueError('Pending verdict must be null')
                pending+=1;continue
            if row['status']!='reviewed' or any(type(row.get(k)) is not bool for k in DIMENSIONS):
                raise ValueError('Invalid verdict')
            if any(not isinstance(row.get(k),str) or not row[k].strip() for k in ('notes','reviewer')):
                raise ValueError('Review needs explanation and reviewer')
            relation=row['reviewer_relationship']
            if relation not in {'developer','independent'}:raise ValueError('Reviewer relationship required')
            relationships[relation]=relationships.get(relation,0)+1;reviewed+=1
            if not row['claim_support'] or not row['critical_facts'] or row['severe_errors']:
                failures.append(dict(case_id=row['case_id'],turn=row['turn']))
        code=2 if structural_code!=0 or pending or failures else 0
        return code,dict(exit_code=code,scope=scope,status='review_checklist_passed' if code==0 else 'review_required_or_failed',
            structural_exit_code=structural_code,planned_turns=gate['planned_turns'],successful_turns=len(expected),
            reviewed_turns=reviewed,pending_turns=pending,failed_turns=failures,
            declared_reviewer_relationships=relationships,independent_evaluation=False,
            limitation='Checks recorded human/developer verdicts and bindings; does not judge semantics or authenticate reviewer identity, approve policies, or validate current runtime.')
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return 3,dict(exit_code=3,scope=scope,error='invalid_or_stale_review_or_report',independent_evaluation=False)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','check'])
    parser.add_argument('--home',type=Path,required=True)
    parser.add_argument('--review',type=Path)
    args=parser.parse_args(argv);path=args.review or args.home/'semantic_review_checklist.json'
    if args.action=='prepare':
        try:
            value=prepare(args.home,path)
            print(json.dumps(dict(prepared=True,review=str(path),pending_turns=len(value['items']),model_calls=0),ensure_ascii=False))
            return 0
        except (OSError,ValueError,KeyError,TypeError):
            print(json.dumps(dict(exit_code=3,error='cannot_prepare_review_without_overwriting_or_invalid_report')))
            return 3
    code,value=check(args.home,path);print(json.dumps(value,ensure_ascii=False));return code

if __name__=='__main__':raise SystemExit(main())
