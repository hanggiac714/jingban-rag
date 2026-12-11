"""Frozen current-corpus raw retrieval baseline; never call generation or activate an index."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,json,time,os
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from catalog import atomic,digest
from supplemental_evidence import load_sources
from retrieval_metrics import score_groups
from evaluate_expanded import bm25_rank,normalize_hits
from vector_experiment import embeddings,model_identity,MAX_LENGTH
from settings import SETTINGS

HOME=ROOT/'evaluation/current_v1'
REGISTRIES=['identity','outbound','beijing_locations','hk_locations','outbound_materials','residence_flow','overseas','outbound_online_v2']

def select_home(path):
    selected=(ROOT/path).resolve()
    if not selected.is_relative_to((ROOT/'evaluation').resolve()):
        raise ValueError('Evaluation directory must be inside project evaluation directory')
    return selected

def load_inputs():
    manifest=json.loads((ROOT/'run/active_index.json').read_text(encoding='utf-8'))
    chunks=[json.loads(l) for l in (ROOT/manifest['sections_path']).read_text(encoding='utf-8').splitlines()]
    cases=[json.loads(l) for l in (HOME/'cases.jsonl').read_text(encoding='utf-8').splitlines()]
    known={c['doc_id']+':'+c['section_kind'] for c in chunks}
    if len(known)!=len(chunks) or len({c['case_id'] for c in cases})!=len(cases):raise ValueError('Duplicate section/case identity')
    groups={}
    for c in cases:
        if c['type']!='evidence_lookup' or c['split'] not in {'development','reserve'}:raise ValueError('Invalid retrieval case')
        if not c['required_evidence_groups'] or any(not g or not set(g)<=known or any(s.split(':')[0]!=c['oracle_doc_id'] for s in g) for g in c['required_evidence_groups']):raise ValueError('Invalid target group')
        groups.setdefault(c['template_group'],set()).add(c['split'])
    if any(len(v)!=1 for v in groups.values()):raise ValueError('Template group leaked across splits')
    return manifest,chunks,cases

def fingerprints(manifest):
    paths={'run/active_index.json',(HOME/'cases.jsonl').relative_to(ROOT).as_posix(),manifest['documents_path'],manifest['sections_path'],'evaluate_current.py','retrieval_metrics.py','evaluate_expanded.py','vector_experiment.py','live_retriever.py','retrieval_baseline.py','query_builder.py','dialogue.py','outbound_parts.py','residence_parts.py','settings.py'}
    paths.update(manifest['input_hashes'])
    for name in REGISTRIES:
        paths.add(f'review/{name}/sources.json')
        paths.update(s['snapshot_path'] for s in load_sources(ROOT/'review'/name))
    paths.update(['outbound.py','outbound_online_parts.py','overseas_evidence.py','supplemental_evidence.py','regional_evidence.py','temporary_guidance.py','applicant_guard.py'])
    paths.add((HOME/'path_catalog.json').relative_to(ROOT).as_posix())
    paths.update(['runtime_paths.py','connections.py'])
    return {p:digest((ROOT/p).read_bytes()) for p in sorted(paths)}

def freeze():
    m,chunks,cases=load_inputs();path=HOME/'freeze.json'
    if path.exists():raise FileExistsError('Frozen version exists; do not overwrite after seeing results')
    atomic(path,dict(created_at=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),hashes=fingerprints(m),embedding_model=model_identity(SETTINGS.models_dir/'bge-m3'),corpus_sha256=m['corpus_sha256'],cases=len(cases),development=sum(c['split']=='development' for c in cases),reserve=sum(c['split']=='reserve' for c in cases),ks=[1,3,5],candidate_count=10,hybrid_weights=[.7,.3],independent_evaluation=False))
    print('Frozen '+HOME.relative_to(ROOT).as_posix()+'; reserve set will not run by default.')

def verify_freeze(m):
    f=json.loads((HOME/'freeze.json').read_text(encoding='utf-8'))
    if f['hashes']!=fingerprints(m):raise ValueError('Frozen inputs changed; use a new version or restore inputs')
    if f['embedding_model']!=model_identity(SETTINGS.models_dir/'bge-m3'):raise ValueError('Embedding model changed')
    return f

def run(mode,split):
    m,chunks,all_cases=load_inputs();f=verify_freeze(m)
    cases=[c for c in all_cases if c['split']==split];queries=[c['question'] for c in cases]
    scopes={'global':[None]*len(cases),'oracle_matter':[c['oracle_doc_id'] for c in cases]}
    rankings={};bm25_timings={}
    for scope,filters in scopes.items():
        bm25_start=time.perf_counter();rankings[scope]={'bm25':bm25_rank(chunks,queries,filters)}
        bm25_timings[scope]=time.perf_counter()-bm25_start
    metadata={};latencies={};start=time.perf_counter()
    if mode=='vectors':
        os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false')
        from live_retriever import LiveRetriever
        from pymilvus import AnnSearchRequest,WeightedRanker
        ret=LiveRetriever();client=ret.connect()
        try:
            if ret.corpus_hash!=m['corpus_sha256'] or m['model_fingerprint']!=f['embedding_model']:raise ValueError('Index/model scope mismatch')
            if client.query(collection_name=ret.collection,filter='',output_fields=['count(*)'])[0]['count(*)']!=len(chunks):raise ValueError('Index row count mismatch')
            key=digest(json.dumps(dict(queries=queries,model=f['embedding_model'],max_length=MAX_LENGTH),sort_keys=True,ensure_ascii=False).encode())
            cache=ROOT/'cache'/f'current_v1_queries_{key[:20]}.json.gz'
            metadata['query_cache_used']=cache.exists();encoding_start=time.perf_counter()
            vectors=embeddings([],queries,SETTINGS.models_dir/'bge-m3',4,cache)
            metadata.update(query_encoding_wall_seconds=time.perf_counter()-encoding_start,device=vectors['device'],max_query_tokens=vectors['max_input_tokens'])
            by_id={c['chunk_id']:c for c in chunks}
            for scope,filters in scopes.items():
                rankings[scope].update(dense=[],learned_sparse=[],hybrid=[]);latencies[scope]={name:[] for name in ['dense','learned_sparse','hybrid']}
                for vector,doc in zip(vectors['queries'],filters):
                    expr='corpus_hash == '+json.dumps(ret.corpus_hash)+((' and doc_id == '+json.dumps(doc)) if doc else '')
                    dense=vector['dense'];sparse={int(k):float(v) for k,v in vector['sparse'].items()}
                    for name in ['dense','learned_sparse','hybrid']:
                        t=time.perf_counter()
                        if name=='hybrid':
                            reqs=[AnnSearchRequest([dense],'dense_vector',{'metric_type':'IP','params':{}},10,expr=expr),AnnSearchRequest([sparse],'sparse_vector',{'metric_type':'IP','params':{}},10,expr=expr)]
                            hits=client.hybrid_search(collection_name=ret.collection,reqs=reqs,ranker=WeightedRanker(.7,.3),limit=10,output_fields=['doc_id','section_id','text'],timeout=15)[0]
                        else:
                            hits=client.search(collection_name=ret.collection,data=[dense if name=='dense' else sparse],anns_field='dense_vector' if name=='dense' else 'sparse_vector',search_params={'metric_type':'IP','params':{}},filter=expr,limit=10,output_fields=['doc_id','section_id','text'],timeout=15)[0]
                        latencies[scope][name].append(time.perf_counter()-t)
                        rankings[scope][name].append(normalize_hits(hits,by_id))
                print('Retrieved '+scope,flush=True)
        finally:client.close()
    verify_freeze(m)
    report=dict(created_at=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),freeze_sha256=digest((HOME/'freeze.json').read_bytes()),split=split,cases=len(cases),corpus_sections=len(chunks),corpus_documents=m['documents'],methods={scope:{name:score_groups(cases,hits) for name,hits in methods.items()} for scope,methods in rankings.items()},query_metadata=metadata,search_only_latencies_seconds=latencies,vector_phase_wall_seconds=time.perf_counter()-start,independent_evaluation=False,generation_model_called=False,index_mutated=False,field_backfill=False,supplemental_sources_scored=False,protocol='Raw rankings only; oracle_matter supplies correct document ID, not actual route prediction. Search times exclude encoding and model load; no end-to-end speed claim. No rerank or query rewriting.')
    report['bm25_batch_wall_seconds']=bm25_timings
    output=HOME/f'{split}_{mode}.json'
    if output.exists():atomic(output.with_name(output.stem+'_'+digest(output.read_bytes())[:12]+'.json'),json.loads(output.read_text(encoding='utf-8')))
    atomic(output,report)
    lines=['# 当前语料原始检索开发基线','',f'{len(cases)}条{split}题；{len(chunks)}章节。非独立评估，未调用生成模型。','',report['protocol'],'','| 范围 | 方法 | Hit@5 | Recall@5 | MRR@5 | 全部证据@5 |','|---|---|---:|---:|---:|---:|']
    for scope,methods in report['methods'].items():
        for name,scores in methods.items():
            v=scores['at_k']['5'];lines.append(f'| {scope} | {name} | {v["hit"]:.3f} | {v["recall"]:.3f} | {v["mrr"]:.3f} | {v["all_evidence"]:.3f} |')
    output.with_suffix('.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(report=output.relative_to(ROOT).as_posix(),cases=len(cases),mode=mode,index_mutated=False)))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--home',type=Path,default=HOME);p.add_argument('--freeze',action='store_true');p.add_argument('--mode',choices=['bm25','vectors'],default='bm25');p.add_argument('--split',choices=['development','reserve'],default='development');a=p.parse_args()
    HOME=select_home(a.home)
    freeze() if a.freeze else run(a.mode,a.split)
