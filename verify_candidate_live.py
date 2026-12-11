"""Real development-only candidate retrieval and model acceptance, no activation."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse
import copy
import json
import time
from catalog import Catalog,atomic,digest

CASES=[
    dict(id='renewal_fee',message='我在北京，北京户口，身份证到期换领要多少钱？',section='ID003:fees',terms=['20']),
    dict(id='damaged_fee',message='我是北京户口，在北京身份证损坏换领，工本费是多少？',section='ID003:fees',terms=['40']),
    dict(id='minor_materials',message='我给14岁孩子在北京换领到期身份证，孩子是北京户口，需要带什么材料？',section='ID003:materials',terms=['监护人']),
    dict(id='processing_time',message='我是北京户口，在北京换领到期的身份证，多久可以领取？',section='ID003:processing_time',terms=['10','工作日']),
]

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('candidate');args=parser.parse_args()
    catalog=Catalog();catalog.load(args.candidate)
    manifest='index/candidate_'+args.candidate+'/index_manifest.json'
    selected=catalog.local(manifest)
    pointer=ROOT/'run/active_index.json';before=pointer.read_bytes()
    from live_retriever import LiveRetriever
    from dialogue import DialogueEngine,Conversation
    from llm_client import JSONModelClient
    retriever=LiveRetriever(manifest_path=manifest);retriever.check_ready()
    model=JSONModelClient();engine=DialogueEngine(model,retriever,include_drafts=True)
    report=dict(candidate_id=args.candidate,manifest_path=manifest,manifest_sha256=digest(selected.read_bytes()),
        collection=retriever.collection,real_model_called=True,real_vector_retrieval=True,synthetic_messages=True,
        production_ready=False,records=[],limits='Authored development checks, not independent accuracy or policy-validity assessment.')
    try:
        for case in CASES:
            start=time.perf_counter()
            try:
                response=engine.respond(Conversation(),case['message'])
                sources=response.get('sources',[])
                cited=any(s.get('section_id')==case['section'] for s in sources)
                passed=response.get('status')=='answer' and cited and all(t in response.get('answer','') for t in case['terms'])
                report['records'].append(dict(case=case,message=case['message'],passed=passed,response=response,wall_seconds=time.perf_counter()-start))
            except Exception as exc:
                report['records'].append(dict(case=case,passed=False,error_type=type(exc).__name__,wall_seconds=time.perf_counter()-start))
            atomic(ROOT/'evaluation/candidate_live_report.json',report)
        report['active_pointer_unchanged']=pointer.read_bytes()==before
        report['all_passed']=len(report['records'])==len(CASES) and all(r['passed'] for r in report['records']) and report['active_pointer_unchanged']
        atomic(ROOT/'evaluation/candidate_live_report.json',report)
        print(json.dumps(dict(all_passed=report['all_passed'],cases=len(report['records']),passed=sum(r['passed'] for r in report['records']),collection=retriever.collection,active_pointer_unchanged=report['active_pointer_unchanged']),ensure_ascii=False))
    finally:
        model.client.close()
        if retriever.client: retriever.client.close()
    return 0 if report['all_passed'] else 1

if __name__=='__main__': raise SystemExit(main())
