"""Read-only query comparison with actual BGE/Milvus and requested-field backfill."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json
from catalog import atomic,digest
from live_retriever import LiveRetriever
from query_builder import build_retrieval_query

CASES=[
    ('passport_fee','普通护照首次申请','北京首次办护照多少钱','北京首次办护照多少钱','PP001',['fees']),
    ('passport_mixed','普通护照首次申请','北京成年人首次办护照材料和费用','北京成年人首次办护照材料和费用','PP001',['materials','fees']),
    ('hk_fee','往来港澳通行证换发','北京港澳通行证换发费用','北京港澳通行证换发费用','HM002',['fees']),
    ('identity_fee','居民身份证到期换领','北京身份证到期换领多少钱','北京身份证到期换领多少钱','ID003',['fees']),
    ('followup_age','普通护照首次申请','北京护照材料','成年人','PP001',['materials']),
    ('followup_correction','普通护照换发','北京首次护照费用','不是首次，是换发','PP002',['fees']),
]

def main():
    before=(ROOT/'run/active_index.json').read_bytes();retriever=LiveRetriever();records=[]
    try:
        tokenizer=retriever._load_model().tokenizer
        for name,matter,original,current,doc,kinds in CASES:
            old=' '.join([matter,original,current]);new=build_retrieval_query(matter,original,current)
            old_sources=retriever.retrieve(old,doc,kinds,True)
            new_sources=retriever.retrieve(new,doc,kinds,True)
            signature=lambda sources:{s['section_id']:digest(s['text'].encode()) for s in sources}
            expected={doc+':'+k for k in kinds}
            records.append(dict(id=name,doc_id=doc,requested_kinds=kinds,old_query=old,new_query=new,old_tokens=len(tokenizer.encode(old)),new_tokens=len(tokenizer.encode(new)),same_evidence=signature(old_sources)==signature(new_sources),all_requested_fields_present=expected.issubset(signature(new_sources)),sections=list(signature(new_sources)),distinct_followup_preserved=original==current or current in new))
            print(name,records[-1]['same_evidence'],records[-1]['old_tokens'],records[-1]['new_tokens'],flush=True)
        report=dict(real_bge_milvus=True,field_backfill=True,known_document_filter=True,collection=retriever.collection,corpus_sha256=retriever.corpus_hash,query_builder_sha256=digest((ROOT/'query_builder.py').read_bytes()),cases_sha256=digest(json.dumps(CASES,ensure_ascii=False).encode()),records=records,old_tokens=sum(r['old_tokens'] for r in records),new_tokens=sum(r['new_tokens'] for r in records),active_pointer_unchanged=before==(ROOT/'run/active_index.json').read_bytes(),limits='Small authored development comparison with known document filters and requested-field backfill; not raw vector recall, routing accuracy or a latency benchmark.')
        report['all_passed']=report['active_pointer_unchanged'] and all(r['same_evidence'] and r['all_requested_fields_present'] and r['distinct_followup_preserved'] and r['new_tokens']<=r['old_tokens'] for r in records)
        atomic(ROOT/'evaluation/query_dedup_live.json',report)
        print({k:report[k] for k in ['old_tokens','new_tokens','all_passed','active_pointer_unchanged']})
        return 0 if report['all_passed'] else 1
    finally:
        if retriever.client:retriever.client.close()

if __name__=='__main__':raise SystemExit(main())
