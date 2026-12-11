"""Authored outbound development scenarios with real model and vector retrieval."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,json,time,re
from catalog import atomic,digest

CASES=[
 dict(id='passport_initial_fee',messages=['我在北京首次办普通护照多少钱？'],status='answer',section='PP001:fees',terms=['120']),
 dict(id='passport_renewal_materials',messages=['我在北京，普通内地居民，30岁，护照快到期了换发需要什么材料？'],status='answer',section='PP002:materials',terms=['护照','复印件']),
 dict(id='passport_damaged_materials',messages=['我在北京，普通内地居民，30岁，护照损毁补发需要什么材料？'],status='answer',section='PP003:materials',terms=['损毁']),
 dict(id='passport_minor_materials',messages=['在北京，给14岁孩子首次办护照，普通内地居民，要准备什么材料？'],status='answer',section='PP001:materials',terms=['监护','陪同','复印件','2019','免']),
 dict(id='passport_time_clarification',messages=['我在北京首次办护照多久拿到？','北京户口'],status='answer',section='PP001:processing_time',terms=['7','工作日'],first_clarification='hukou'),
 dict(id='passport_crossprovince_time',messages=['河北户口在北京首次办护照多久？'],status='answer',section='PP001:processing_time',terms=['20日'],forbidden=['20个工作日','20工作日']),
 dict(id='hk_initial_fee',messages=['我在北京首次申请港澳通行证，本证多少钱？'],status='answer',section='HM001:fees',terms=['60']),
 dict(id='hk_expired_reapply',messages=['我在北京，30岁普通内地居民，港澳通行证已经过期失效，重新申请要什么材料？'],status='answer',section='HM001:materials',terms=['原','通行证']),
 dict(id='hk_damaged_renewal',messages=['我在北京，30岁普通内地居民，港澳通行证损坏了，换发要什么材料？'],status='answer',section='HM002:materials',terms=['通行证']),
 dict(id='hk_lost_replacement',messages=['我在北京，30岁普通内地居民，有效的港澳通行证丢失了，补发要什么材料？'],status='answer',section='HM003:materials',terms=['身份证']),
 dict(id='hk_minor_materials',messages=['在北京，给14岁孩子首次办港澳通行证，普通内地居民，需要什么材料？'],status='answer',section='HM001:materials',terms=['监护','陪同','2019','免']),
 dict(id='hk_crossprovince_time',messages=['河北户口在北京首次申请港澳通行证多久能拿到？'],status='answer',section='HM001:processing_time',terms=['20日'],forbidden=['20个工作日','20工作日']),
 dict(id='passport_unspecified_operation',messages=['我在北京办护照需要什么材料？','首次申请','成年人','普通内地居民'],status='answer',section='PP001:materials',terms=['身份证'],first_clarification='outbound_operation'),
 dict(id='passport_channels',messages=['我在北京，护照换发可以网上预约吗？'],status='needs_review',section='OUTBOUND:channels',terms=['预约','网']),
 dict(id='endorsement_unsupported',messages=['北京港澳通行证旅游签注怎么办？'],status='out_of_scope',terms=['尚未接入']),
]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',required=True)
    parser.add_argument('--output',default='evaluation/outbound_live_report.json')
    args=parser.parse_args()
    from live_retriever import LiveRetriever
    from dialogue import DialogueEngine,Conversation
    from llm_client import JSONModelClient
    pointer=ROOT/'run/active_index.json';before=pointer.read_bytes()
    retriever=LiveRetriever(args.manifest);retriever.check_ready()
    model=JSONModelClient();engine=DialogueEngine(model,retriever,True)
    report=dict(manifest=args.manifest,collection=retriever.collection,synthetic_messages=True,real_model_called=True,real_vector_retrieval=True,production_ready=False,
        scenario_sha256=digest(json.dumps(CASES,ensure_ascii=False,sort_keys=True).encode()),records=[],limits='Authored development checks, not independent accuracy, Ragas scores, or current-policy validation.')
    output=ROOT/args.output
    if output.exists():atomic(output.with_name(output.stem+'_'+digest(output.read_bytes())[:12]+'.json'),json.loads(output.read_text(encoding='utf-8')))
    try:
        for c in CASES:
            state=Conversation();responses=[];start=time.perf_counter()
            try:
                for message in c['messages']:responses.append(engine.respond(state,message))
                last=responses[-1];answer=last['answer'];sources=last.get('sources',[])
                checks=dict(status=last['status']==c['status'],terms=all(t in answer for t in c.get('terms',[])),no_forbidden=all(t not in answer for t in c.get('forbidden',[])),
                    citation=not c.get('section') or any(s.get('section_id')==c['section'] for s in sources),
                    clarification=not c.get('first_clarification') or responses[0].get('clarification_field')==c['first_clarification'])
                record=dict(id=c['id'],case=c,passed=all(checks.values()),checks=checks,responses=responses)
            except Exception as exc:record=dict(id=c['id'],case=c,passed=False,error_type=type(exc).__name__,responses=responses)
            record['seconds']=time.perf_counter()-start;report['records'].append(record);atomic(output,report)
            print(c['id'],record['passed'],record.get('checks',record.get('error_type')),flush=True)
        report.update(active_pointer_unchanged=pointer.read_bytes()==before,passed=sum(r['passed'] for r in report['records']),cases=len(CASES))
        report['all_passed']=report['passed']==len(CASES) and report['active_pointer_unchanged'];atomic(output,report)
        print(json.dumps({k:report[k] for k in ('all_passed','passed','cases','collection','active_pointer_unchanged')},ensure_ascii=False))
    finally:
        model.client.close()
        if retriever.client:retriever.client.close()
    return 0 if report['all_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
