"""Read-only retrieval comparison on the frozen 10-guide baseline corpus."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse
import gc
import hashlib
import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from settings import SETTINGS
from vector_experiment import embeddings,model_identity,measure,MAX_LENGTH

def sha(data):
    return hashlib.sha256(data).hexdigest()

def validate_cases(cases,chunks):
    by_id={c['doc_id']+':'+c['section_kind']:c for c in chunks}
    if len({c['case_id'] for c in cases})!=len(cases):
        raise ValueError('Duplicate case ID')
    for case in cases:
        if case['type']!='evidence_lookup':
            continue
        if not case['target_section_ids'] or len(case['target_doc_ids'])!=1:
            raise ValueError('Missing retrieval target')
        for target in case['target_section_ids']:
            if target not in by_id or by_id[target]['doc_id'] not in case['target_doc_ids']:
                raise ValueError('Unknown or inconsistent target: '+target)

def score(cases,rankings):
    result=measure(cases,rankings)
    result['all_sections_at_3']=sum(set(c['target_section_ids']).issubset({h['section_id'] for h in hits[:3]})
                                   for c,hits in zip(cases,rankings))/len(cases)
    return result

def normalize_hits(hits,by_id):
    result=[]
    for hit in hits:
        local=by_id.get(hit['id'])
        entity=hit['entity']
        if not local or entity['doc_id']!=local['doc_id'] or entity['text']!=local['text'] or entity['section_id']!=local['doc_id']+':'+local['section_kind']:
            raise ValueError('Milvus evidence does not match active snapshot')
        result.append(dict(entity,id=hit['id'],score=float(hit['distance'])))
    return result

def bm25_rank(chunks,queries,doc_filters):
    from rank_bm25 import BM25Okapi
    from retrieval_baseline import tokenize
    model=BM25Okapi([tokenize(c['title']+' '+c['heading']+' '+c['text']) for c in chunks])
    result=[]
    for query,doc in zip(queries,doc_filters):
        scores=model.get_scores(tokenize(query))
        ranked=[dict(doc_id=c['doc_id'],section_id=c['doc_id']+':'+c['section_kind'],id=c['chunk_id'],score=float(s))
                for c,s in zip(chunks,scores) if s>0 and (doc is None or c['doc_id']==doc)]
        result.append(sorted(ranked,key=lambda h:(-h['score'],h['id']))[:10])
    return result

def run(bm25_only=False):
    started=time.perf_counter()
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false')
    from live_retriever import LiveRetriever
    baseline='index/3b4efa23d4293f9f/index_manifest.json'
    retriever=LiveRetriever(baseline)
    active=json.loads((ROOT/baseline).read_text(encoding='utf-8'))
    chunks=[json.loads(line) for line in (ROOT/active['sections_path']).read_text(encoding='utf-8').splitlines()]
    case_path=ROOT/'evaluation/expanded_retrieval_cases.jsonl'
    all_cases=[json.loads(line) for line in case_path.read_text(encoding='utf-8').splitlines()]
    validate_cases(all_cases,chunks)
    cases=[c for c in all_cases if c['type']=='evidence_lookup']
    queries=[c['question'] for c in cases]
    scopes={'global':[None]*len(cases),'known_matter':[c['target_doc_ids'][0] for c in cases]}
    rankings={scope:{'bm25':bm25_rank(chunks,queries,filters)} for scope,filters in scopes.items()}
    timings={}
    metadata={}
    if not bm25_only:
        client=retriever.connect()
        count=client.query(collection_name=retriever.collection,filter='',output_fields=['count(*)'])[0]['count(*)']
        if count!=len(chunks):
            raise ValueError('Active index count mismatch')
        model_path=SETTINGS.models_dir/'bge-m3'
        fingerprint=model_identity(model_path)
        if fingerprint!=active['model_fingerprint']:
            raise ValueError('Embedding model changed; rebuild active index first')
        query_key=sha(json.dumps({'queries':queries,'model':fingerprint,'max_length':MAX_LENGTH},sort_keys=True,ensure_ascii=False).encode())
        query_cache=ROOT/'cache'/f'eval10_queries_{query_key[:16]}.json.gz'
        metadata['query_cache_used']=query_cache.exists()
        before=time.perf_counter()
        encoded=embeddings([],queries,model_path,4,query_cache)
        metadata['query_device']=encoded['device']
        timings['query_encoding_wall_seconds']=time.perf_counter()-before
        from pymilvus import AnnSearchRequest,WeightedRanker
        before=time.perf_counter()
        for scope,filters in scopes.items():
            rankings[scope].update(dense=[],hybrid=[])
            for query,vector,doc in zip(queries,encoded['queries'],filters):
                expr='corpus_hash == '+json.dumps(retriever.corpus_hash)
                if doc:
                    expr+=' and doc_id == '+json.dumps(doc)
                fields=['doc_id','section_id','text']
                dense=client.search(collection_name=retriever.collection,data=[vector['dense']],anns_field='dense_vector',
                    search_params={'metric_type':'IP','params':{}},filter=expr,limit=10,output_fields=fields,timeout=15)[0]
                requests=[AnnSearchRequest([vector['dense']],'dense_vector',{'metric_type':'IP','params':{}},10,expr=expr),
                    AnnSearchRequest([{int(k):float(v) for k,v in vector['sparse'].items()}],'sparse_vector',{'metric_type':'IP','params':{}},10,expr=expr)]
                hybrid=client.hybrid_search(collection_name=retriever.collection,reqs=requests,ranker=WeightedRanker(.7,.3),
                    limit=10,output_fields=fields,timeout=15)[0]
                for name,hits in [('dense',dense),('hybrid',hybrid)]:
                    rankings[scope][name].append(normalize_hits(hits,{c['chunk_id']:c for c in chunks}))
            print('Retrieved '+scope,flush=True)
        timings['vector_search_wall_seconds']=time.perf_counter()-before
        client.close()
        by_id={c['chunk_id']:c['title']+' '+c['heading']+' '+c['text'] for c in chunks}
        pairs={}
        for methods in rankings.values():
            for qi,hits in enumerate(methods['hybrid']):
                for hit in hits:
                    pairs[(qi,hit['id'])]=[queries[qi],by_id[hit['id']]]
        rerank_path=SETTINGS.models_dir/'bge-reranker-v2-m3'
        identity=model_identity(rerank_path)
        keys=sorted(pairs)
        rerank_key=sha(json.dumps({'pairs':keys,'queries':queries,'corpus':retriever.corpus_hash,'model':identity,'max_length':MAX_LENGTH},sort_keys=True,ensure_ascii=False).encode())
        rerank_cache=ROOT/'cache'/f'eval10_rerank_{rerank_key[:16]}.json'
        metadata['rerank_cache_used']=rerank_cache.exists()
        before=time.perf_counter()
        if rerank_cache.exists():
            cached=json.loads(rerank_cache.read_text(encoding='utf-8'))
        else:
            import torch
            from sentence_transformers import CrossEncoder
            torch.set_num_threads(4)
            model=CrossEncoder(str(rerank_path),device='cpu',max_length=MAX_LENGTH,local_files_only=True)
            cached={'scores':[],'max_pair_tokens':0}
            for start in range(0,len(keys),8):
                batch=[pairs[k] for k in keys[start:start+8]]
                maximum=max(len(model.tokenizer(q,t)['input_ids']) for q,t in batch)
                if maximum>MAX_LENGTH:
                    raise ValueError('Rerank input would be truncated')
                cached['max_pair_tokens']=max(cached['max_pair_tokens'],maximum)
                cached['scores'].extend(model.predict(batch,batch_size=2,show_progress_bar=False).reshape(-1).tolist())
                print(f'Reranked {min(start+8,len(keys))}/{len(keys)} unique pairs',flush=True)
            rerank_cache.write_text(json.dumps(cached),encoding='utf-8')
            del model
            gc.collect()
        if len(keys)!=len(cached['scores']):
            raise ValueError('Incomplete rerank cache')
        rerank_scores={key:float(value) for key,value in zip(keys,cached['scores'])}
        timings['rerank_wall_seconds']=time.perf_counter()-before
        for methods in rankings.values():
            methods['hybrid_rerank']=[sorted([dict(h,rerank_score=rerank_scores[(qi,h['id'])]) for h in hits],
                                           key=lambda h:(-h['rerank_score'],h['id'])) for qi,hits in enumerate(methods['hybrid'])]
        metadata.update(embedding_model=fingerprint,rerank_model=identity,max_embedding_tokens=encoded['max_input_tokens'],
                        max_rerank_tokens=cached['max_pair_tokens'],unique_reranked_pairs=len(keys))
    report=dict(checked_at=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),corpus_sha256=retriever.corpus_hash,
        cases_sha256=sha(case_path.read_bytes()),collection=retriever.collection,documents=len(retriever.documents),sections=len(chunks),
        evidence_cases=len(cases),excluded_cases=[c for c in all_cases if c['type']!='evidence_lookup'],
        methods={scope:{name:score(cases,hits) for name,hits in methods.items()} for scope,methods in rankings.items()},
        model_metadata=metadata,timings=dict(timings,total_wall_seconds=time.perf_counter()-started),
        generation_model_called=False,answer_accuracy_evaluated=False,index_mutated=False,
        protocol={'top_k':3,'candidate_count':10,'dense_weight':.7,'sparse_weight':.3,'field_backfill':False,
                  'known_matter':'Oracle correct document filter; not an evaluation of the actual dialogue router.',
                  'supplemental_evidence_in_corpus':False,'queries':'Original authored questions; no target labels, query rewriting or parameter search.'})
    name='expanded_retrieval_bm25' if bm25_only else 'expanded_retrieval_report'
    (ROOT/f'evaluation/{name}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# 十份指南的检索对比','',f'{len(cases)}个人工构造直接证据问题，{len(chunks)}章节；资料仍为开发草稿。',
           '', 'global在全部章节检索；known_matter预先给定正确事项，是理想路由对照，不是实际路由准确率。两组均禁用字段补取及补充政策证据；不调用生成模型。',
           '', '| 范围 | 方法 | 事项Top1 | Hit@3 | Recall@3 | 全部证据@3 | MRR@3 |', '|---|---|---:|---:|---:|---:|---:|']
    for scope,methods in report['methods'].items():
        for method,m in methods.items():
            lines.append(f'| {scope} | {method} | {m["doc_hit_at_1"]:.3f} | {m["section_hit_at_3"]:.3f} | {m["mean_section_recall_at_3"]:.3f} | {m["all_sections_at_3"]:.3f} | {m["mean_reciprocal_rank_at_3"]:.3f} |')
    lines+=['','## 未完整召回的案例','']
    for scope,methods in report['methods'].items():
        for method,m in methods.items():
            failed=[d['case_id'] for d in m['details'] if not set(d['target_section_ids']).issubset(set(d['retrieved_section_ids']))]
            lines.append(f'- {scope}/{method}：'+('、'.join(failed) if failed else '无'))
    lines+=['','## 解释边界','',
            '同一材料章节往往包含多个条件分支，命中章节不等于正确理解否定、年龄或户籍，也不等于最终答案正确。题集为开发者编写，未用真实用户独立测试；未根据本轮结果调权重或挑题。',
            '已知事项组的事项Top1接近必然命中，主要用于比较章节排序；不能用它证明事项识别能力。重排只重排混合召回前10条，无法挽回候选之外的证据。',
            '计时包含本机模型加载/推理或缓存读取，缓存是否使用已记录；不是并发或生产性能基准。完整逐题结果、文件hash、模型指纹及排除用例见同名JSON。']
    (ROOT/f'evaluation/{name}.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps({'report':name,'cases':len(cases),'sections':len(chunks)},ensure_ascii=False))
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bm25-only',action='store_true')
    run(parser.parse_args().bm25_only)
