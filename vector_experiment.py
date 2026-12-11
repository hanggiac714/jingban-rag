"""Compare the fixed BM25 dev set with local BGE-M3 / Milvus / reranker.

Only writes a content-addressed beijing_guide_pilot_* collection. Data remains
unverified development evidence, not published current official guidance.
"""
import argparse
import configparser
import gc
import gzip
import hashlib
import json
import os
import time
from pathlib import Path

from runtime_paths import configure_runtime
from settings import SETTINGS
from connections import milvus_connection
configure_runtime()

ROOT = Path(__file__).resolve().parent
COURSE = SETTINGS.course_root
MAX_LENGTH = 2048
CANDIDATES = 10
FIELDS = ['doc_id', 'section_id', 'text', 'source_url', 'city']
PROBE = '北京居住证签注，地址没有变化需要什么材料？'

def log(message):
    print(message, flush=True)

def digest(value):
    return hashlib.sha256(value).hexdigest()

def model_identity(path):
    return {'path': str(path), 'files': {
        p.name: {'bytes': p.stat().st_size, 'mtime_ns': p.stat().st_mtime_ns}
        for p in sorted(path.iterdir()) if p.is_file()
        and p.suffix in ('.bin', '.pt', '.json', '.safetensors', '.model')
    }}

def measure(cases, rankings):
    if not cases or len(cases) != len(rankings):
        raise ValueError('Evaluation requires one ranking for every non-empty case')
    if any(not c['target_section_ids'] for c in cases):
        raise ValueError('Evidence retrieval cases must have target sections')
    details = []
    for case, hits in zip(cases, rankings):
        sections = [h['section_id'] for h in hits[:3]]
        targets = set(case['target_section_ids'])
        details.append({
            'case_id': case['case_id'], 'question': case['question'],
            'target_section_ids': case['target_section_ids'],
            'retrieved_section_ids': sections,
            'doc_hit_at_1': bool(hits and hits[0]['doc_id'] in case['target_doc_ids']),
            'section_hit_at_3': bool(targets.intersection(sections)),
            'section_recall_at_3': len(targets.intersection(sections))/len(targets),
            'reciprocal_rank_at_3': next((1/(i+1) for i,s in enumerate(sections) if s in targets), 0.0),
        })
    avg = lambda field: sum(d[field] for d in details)/len(details)
    return {'evaluated_case_count': len(details),
            'doc_hit_at_1': avg('doc_hit_at_1'),
            'section_hit_at_3': avg('section_hit_at_3'),
            'mean_section_recall_at_3': avg('section_recall_at_3'),
            'mean_reciprocal_rank_at_3': avg('reciprocal_rank_at_3'),
            'details': details}

def embeddings(texts, queries, model_path, threads, cache_path):
    if cache_path.exists():
        log('Using cached dense/sparse encodings')
        with gzip.open(cache_path, 'rt', encoding='utf-8') as stream:
            return json.load(stream)
    import torch
    from FlagEmbedding import BGEM3FlagModel
    torch.set_num_threads(threads)
    device = 'cuda:0' if torch.cuda.is_available() else 'cpu'
    log('Loading local BGE-M3 on '+device)
    model = BGEM3FlagModel(str(model_path), devices=device, use_fp16=False,
                          batch_size=2, passage_max_length=MAX_LENGTH,
                          query_max_length=MAX_LENGTH, return_colbert_vecs=False)
    lengths = [len(model.tokenizer.encode(t)) for t in texts+queries]
    if max(lengths) > MAX_LENGTH:
        raise ValueError(f'Input would be truncated: max tokens {max(lengths)} > {MAX_LENGTH}')
    log(f'Token lengths checked: max {max(lengths)}; no embedding truncation')
    result = {'device': device, 'max_input_tokens': max(lengths), 'documents': [], 'queries': []}
    start = time.perf_counter()
    for name, values in [('documents', texts), ('queries', queries)]:
        for i in range(0, len(values), 2):
            method = model.encode_corpus if name=='documents' else model.encode_queries
            output = method(values[i:i+2], batch_size=2, max_length=MAX_LENGTH,
                            return_dense=True, return_sparse=True, return_colbert_vecs=False)
            for dense, sparse in zip(output['dense_vecs'], output['lexical_weights']):
                result[name].append({'dense': dense.tolist(),
                                     'sparse': {str(k): float(v) for k,v in sparse.items() if float(v)!=0}})
            log(f'Encoded {name}: {min(i+2,len(values))}/{len(values)}')
    result['encoding_seconds'] = time.perf_counter()-start
    with gzip.open(cache_path, 'wt', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False)
    del model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return result

def run(threads=4):
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['TOKENIZERS_PARALLELISM'] = 'false'
    from validate_dataset import validate
    checked = validate()
    if not checked['integrity_checks_passed']:
        raise ValueError(checked['errors'])
    from pymilvus import MilvusClient, DataType, AnnSearchRequest, WeightedRanker
    client = MilvusClient(**milvus_connection().kwargs(15))
    log('Milvus connected; existing collections: '+str(client.list_collections(timeout=10)))
    corpus_bytes = (ROOT/'draft/sections.jsonl').read_bytes()
    corpus_hash = digest(corpus_bytes)
    case_bytes = (ROOT/'evaluation/cases.jsonl').read_bytes()
    chunks = [json.loads(line) for line in corpus_bytes.decode('utf-8').splitlines()]
    cases = [c for c in map(json.loads, case_bytes.decode('utf-8').splitlines()) if c['type']=='evidence_lookup']
    texts = [c['title']+' '+c['heading']+' '+c['text'] for c in chunks]
    queries = [c['question'] for c in cases] + [PROBE]
    model_path = SETTINGS.models_dir/'bge-m3'
    rerank_path = SETTINGS.models_dir/'bge-reranker-v2-m3'
    identity = {'embedding': model_identity(model_path), 'reranker': model_identity(rerank_path)}
    settings = {'corpus_hash': corpus_hash, 'queries': queries,
                'embedding_model': identity['embedding'], 'max_length': MAX_LENGTH,
                'input_format': 'title + heading + complete section v1', 'fp16': False}
    cache_key = digest(json.dumps(settings, sort_keys=True, ensure_ascii=False).encode('utf-8'))
    cache_dir = ROOT/'cache'
    cache_dir.mkdir(exist_ok=True)
    embedding_cache = cache_dir/f'embeddings_{cache_key[:16]}.json.gz'
    embedding_cache_used = embedding_cache.exists()
    encoded = embeddings(texts, queries, model_path, threads, embedding_cache)
    collection = 'beijing_guide_pilot_'+corpus_hash[:8]+'_'+cache_key[:8]
    if not collection.startswith('beijing_guide_pilot_'):
        raise ValueError('Invalid development collection name')
    marker = 'beijing-development-evidence:'+cache_key
    dim = len(encoded['documents'][0]['dense'])
    if client.has_collection(collection):
        info = client.describe_collection(collection)
        if info.get('description') != marker:
            raise ValueError('Existing collection does not have the expected ownership marker')
    else:
        schema = client.create_schema(auto_id=False, enable_dynamic_field=False, description=marker)
        schema.add_field('id', DataType.VARCHAR, is_primary=True, max_length=128)
        schema.add_field('dense_vector', DataType.FLOAT_VECTOR, dim=dim)
        schema.add_field('sparse_vector', DataType.SPARSE_FLOAT_VECTOR)
        for name, length in [('doc_id',16),('section_id',100),('text',16000),('source_url',1024),('city',32),('corpus_hash',64)]:
            schema.add_field(name, DataType.VARCHAR, max_length=length)
        schema.add_field('production_ready', DataType.BOOL)
        index = client.prepare_index_params()
        # Exact dense search is sufficient for this small corpus; IVF training is unnecessary.
        index.add_index('dense_vector', index_type='FLAT', metric_type='IP')
        index.add_index('sparse_vector', index_type='SPARSE_INVERTED_INDEX', metric_type='IP', params={'drop_ratio_build':0.0})
        client.create_collection(collection_name=collection, schema=schema, index_params=index, consistency_level='Strong')
    rows = []
    for c, vector in zip(chunks, encoded['documents']):
        rows.append({'id': c['chunk_id'], 'dense_vector': vector['dense'],
                     'sparse_vector': {int(k):float(v) for k,v in vector['sparse'].items()},
                     'doc_id': c['doc_id'], 'section_id': c['doc_id']+':'+c['section_kind'],
                     'text': c['text'], 'source_url': c['source_url'], 'city': c['city'],
                     'corpus_hash':corpus_hash, 'production_ready':False})
    inserted = client.upsert(collection_name=collection, data=rows)
    client.flush(collection_name=collection)
    client.load_collection(collection_name=collection)
    count = client.query(collection_name=collection, filter='', output_fields=['count(*)'])[0]['count(*)']
    if count != len(chunks):
        raise ValueError(f'Collection row count mismatch: {count} vs {len(chunks)}')
    log(f'Indexed {count} draft sections in {collection}')
    rankings = {'dense': [], 'hybrid': [], 'hybrid_rerank': []}
    search_seconds = {'dense': [], 'hybrid': []}
    filter_expr = f'city == "北京市" and corpus_hash == "{corpus_hash}" and production_ready == false'
    for vector in encoded['queries']:
        start = time.perf_counter()
        dense = client.search(collection_name=collection, data=[vector['dense']], anns_field='dense_vector',
                              search_params={'metric_type':'IP','params':{}}, filter=filter_expr,
                              limit=CANDIDATES, output_fields=FIELDS)[0]
        search_seconds['dense'].append(time.perf_counter()-start)
        start = time.perf_counter()
        requests = [
            AnnSearchRequest([vector['dense']], 'dense_vector', {'metric_type':'IP','params':{}}, CANDIDATES, expr=filter_expr),
            AnnSearchRequest([{int(k):float(v) for k,v in vector['sparse'].items()}], 'sparse_vector',
                             {'metric_type':'IP','params':{}}, CANDIDATES, expr=filter_expr),
        ]
        hybrid = client.hybrid_search(collection_name=collection, reqs=requests,
                                      ranker=WeightedRanker(0.7,0.3), limit=CANDIDATES,
                                      output_fields=FIELDS)[0]
        search_seconds['hybrid'].append(time.perf_counter()-start)
        for name, hits in [('dense',dense),('hybrid',hybrid)]:
            rankings[name].append([dict(h['entity'], id=h['id'], score=float(h['distance'])) for h in hits])
    rerank_key = digest(json.dumps({'queries':queries, 'candidate_ids':[[h['id'] for h in hs] for hs in rankings['hybrid']],
                                   'corpus_hash':corpus_hash,'model':identity['reranker'],'max_length':MAX_LENGTH}, sort_keys=True).encode())
    rerank_cache = cache_dir/f'rerank_{rerank_key[:16]}.json'
    rerank_cache_used = rerank_cache.exists()
    if rerank_cache.exists():
        rerank_result = json.loads(rerank_cache.read_text(encoding='utf-8'))
        score_groups = rerank_result['scores']
        log('Using cached reranking scores')
    else:
        import torch
        from sentence_transformers import CrossEncoder
        torch.set_num_threads(threads)
        log('Loading local BGE reranker')
        model = CrossEncoder(str(rerank_path), device=encoded['device'], max_length=MAX_LENGTH, local_files_only=True)
        score_groups = []
        start = time.perf_counter()
        max_pair_tokens = 0
        for i,(query,hits) in enumerate(zip(queries,rankings['hybrid'])):
            # Keep model input format identical to embeddings and BM25 corpus.
            by_chunk = {c['chunk_id']:text for c,text in zip(chunks,texts)}
            pairs = [[query,by_chunk[h['id']]] for h in hits]
            lengths = [len(model.tokenizer(q,t)['input_ids']) for q,t in pairs]
            max_pair_tokens = max(max_pair_tokens,max(lengths))
            if max_pair_tokens > MAX_LENGTH:
                raise ValueError('Reranker input would be truncated')
            scores = model.predict(pairs, batch_size=2, show_progress_bar=False).reshape(-1).tolist()
            score_groups.append(scores)
            log(f'Reranked query {i+1}/{len(queries)}')
        rerank_result = {'scores':score_groups,'seconds':time.perf_counter()-start,'max_pair_tokens':max_pair_tokens}
        rerank_cache.write_text(json.dumps(rerank_result),encoding='utf-8')
        del model
        gc.collect()
    for hits,scores in zip(rankings['hybrid'],score_groups):
        ordered = sorted(zip(scores,hits),key=lambda pair:(-pair[0],pair[1]['id']))
        rankings['hybrid_rerank'].append([dict(hit,rerank_score=float(score)) for score,hit in ordered])
    from retrieval_baseline import RetrievalBaseline
    bm = RetrievalBaseline(include_drafts=True)
    methods = {'bm25':measure(cases,[bm.search(q,k=3) for q in queries[:-1]])}
    methods.update({name:measure(cases,hits[:-1]) for name,hits in rankings.items()})
    report = {
        'corpus_sha256':corpus_hash,'cases_sha256':digest(case_bytes), 'collection':collection,
        'milvus_uri':uri,'database':database,'rows':count,'embedding_dimension':dim,
        'device':encoded['device'],'model_identity':identity,
        'dense_weight':0.7,'sparse_weight':0.3,'candidate_count':CANDIDATES,'top_k':3,
        'max_embedding_tokens':encoded['max_input_tokens'],'max_rerank_tokens':rerank_result['max_pair_tokens'],
        'encoding_seconds':encoded['encoding_seconds'],'reranking_seconds':rerank_result['seconds'],
        'embedding_cache_used':embedding_cache_used,'rerank_cache_used':rerank_cache_used,
        'timing_note':'Encoding/reranking durations are original measured inference costs; when cache_used=true this run reused those values.',
        'search_seconds':search_seconds,'methods':methods,
        'manual_probe':{'question':PROBE,'expected_section':'BJ002:offline_materials',
                        'rankings':{name:[h['section_id'] for h in hits[-1][:3]] for name,hits in rankings.items()},
                        'included_in_metrics':False},
        'generation_run':False,'answer_accuracy_evaluated':False,'production_ready':False,
        'limitations':['3 related documents, 27 sections; 16 synthetic development questions.',
                       'No tuning of weights, candidate count or queries using target labels.',
                       'Validity conflicts remain unresolved; retrieval metrics do not establish current guidance.',
                       'Model fingerprint records file size/mtime, not full weight checksum.',
                       'Timing is for this small CPU experiment, not a concurrency benchmark.'],
    }
    (ROOT/'evaluation/vector_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    md = ['# 检索对比：固定开发集', '',
          f'Milvus 集合：{collection}；{count} 章节；16 个直接证据问题；设备：{encoded["device"]}。', '',
          '资料为开发草稿。这是检索指标，不是最终问答正确率。未评估澄清、多轮或范围判断。', '',
          '| 方法 | 正确事项 Top1 | 目标章节 Hit@3 | 章节 Recall@3 | MRR@3 |',
          '|---|---:|---:|---:|---:|']
    for name,m in methods.items():
        md.append(f'| {name} | {m["doc_hit_at_1"]:.3f} | {m["section_hit_at_3"]:.3f} | {m["mean_section_recall_at_3"]:.3f} | {m["mean_reciprocal_rank_at_3"]:.3f} |')
    md += ['', '## 额外手工探针（不计入指标）', '', PROBE, '']
    for name,values in report['manual_probe']['rankings'].items():
        md.append(f'- {name}: {", ".join(values)}')
    md += ['', '## 各方法未命中目标章节的案例', '']
    for name,m in methods.items():
        failed = [d['case_id'] for d in m['details'] if not d['section_hit_at_3']]
        md.append(f'- {name}: {", ".join(failed) if failed else "无"}')
    md += ['', '全文输入未截断；混合权重与原课程相同（0.7/0.3），未搜索调参。重排在混合召回的前10条上执行。',
           '', '完整逐题结果、模型路径、文件指纹与耗时见 vector_report.json。']
    (ROOT/'evaluation/vector_report.md').write_text('\n'.join(md),encoding='utf-8')
    client.close()
    log(json.dumps({'collection':collection,'rows':count,'metrics':{n:{k:v for k,v in m.items() if k!='details'} for n,m in methods.items()}},ensure_ascii=False,indent=2))
    return report

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--threads',type=int,default=4)
    args = parser.parse_args()
    run(threads=args.threads)
