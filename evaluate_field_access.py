"""Component experiment: first real retrieval boundary vs oracle section lookup."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,json,time,statistics,importlib.metadata
from collections import Counter
from catalog import atomic,digest
from evaluate_current import load_inputs,verify_freeze
from live_retriever import LiveRetriever
from dialogue import Conversation,DialogueEngine
from llm_client import JSONModelClient

HOME=ROOT/'evaluation/field_access_v1'

class RetrievalBoundary(Exception):
    def __init__(self,request):self.request=request

class OtherBoundary(Exception):pass

class CaptureRetriever:
    model=None
    def __init__(self,base):self.documents=base.documents
    def has_published_data(self):return False
    def retrieve(self,query,doc_id,kinds,include_drafts=False):
        raise RetrievalBoundary(dict(query=query,doc_id=doc_id,kinds=kinds,include_drafts=include_drafts))
    def review_sources(self,doc_id):raise OtherBoundary('review_sources')

class RoutingModel:
    def __init__(self,base):self.base=base;self.calls=[]
    def complete_json(self,system,payload,max_tokens):
        if 'message' not in payload:raise OtherBoundary('answer_generation_not_evaluated')
        started=time.perf_counter();result=self.base.complete_json(system,payload,max_tokens)
        self.calls.append(dict(result=result,seconds=time.perf_counter()-started))
        return result

def direct_sources(ret,request):
    doc=ret.documents[request['doc_id']]
    if not request['include_drafts'] and not (doc['production_ready'] and doc['effective_status']=='verified_current' and doc['review_state']=='published' and doc['archive_status']=='not_archived'):return []
    ids=list(dict.fromkeys(request['doc_id']+':'+k for k in request['kinds'] if request['doc_id']+':'+k in ret.chunks))
    if not ids:return []
    expr='doc_id == '+json.dumps(request['doc_id'])+' and corpus_hash == '+json.dumps(ret.corpus_hash)+' and section_id in '+json.dumps(ids)
    if not request['include_drafts']:expr+=' and production_ready == true'
    rows=ret.connect().query(collection_name=ret.collection,filter=expr,output_fields=['doc_id','section_id','text','source_url'],timeout=10)
    rows.sort(key=lambda r:ids.index(r['section_id']))
    return [ret._source(row,i+1) for i,row in enumerate(rows)]

def frozen_inputs():
    m,_,cases=load_inputs();verify_freeze(m)
    return m,[c for c in cases if c['split']=='development']

def own_hashes():
    return {p:digest((ROOT/p).read_bytes()) for p in ['evaluate_field_access.py','llm_client.py','runtime_paths.py','evaluation/current_v1/freeze.json']}

def check():
    frozen_inputs();f=json.loads((HOME/'freeze.json').read_text(encoding='utf-8'))
    if f['hashes']!=own_hashes():raise ValueError('Component experiment inputs changed')
    return f

def freeze():
    frozen_inputs();HOME.mkdir(parents=True,exist_ok=True)
    if (HOME/'freeze.json').exists():raise FileExistsError('Do not overwrite a frozen experiment')
    atomic(HOME/'freeze.json',dict(hashes=own_hashes(),mode='first_retrieval_boundary',answer_generation_evaluated=False,reserve_evaluated=False,repetitions=2,packages={p:importlib.metadata.version(p) for p in ['openai','pymilvus','FlagEmbedding']}))
    print('Frozen field_access_v1; current_v1 unchanged')

def route():
    check();_,cases=frozen_inputs()
    if (HOME/'routes.json').exists():raise FileExistsError('Keep first-run route responses')
    base=JSONModelClient();records=[]
    try:
        for c in cases:
            model=RoutingModel(base);engine=DialogueEngine(model,CaptureRetriever(LiveRetriever()),True)
            row=dict(case_id=c['case_id']);start=time.perf_counter()
            try:
                result=engine.respond(Conversation(),c['question'])
                row.update(status=result['status'],clarification_field=result.get('clarification_field'),confirmed_conditions=result.get('confirmed_conditions'),requested_response=result.get('answer'))
            except RetrievalBoundary as exc:row.update(status='retrieval_boundary',request=exc.request)
            except OtherBoundary as exc:row.update(status='other_boundary',boundary=str(exc))
            except Exception as exc:row.update(status='error',error_type=type(exc).__name__)
            row.update(model_calls=model.calls,seconds=time.perf_counter()-start);records.append(row)
            atomic(HOME/'routes.json',dict(records=records,complete=len(records)==len(cases),hashes=own_hashes(),model_name=base.model,answer_generated=False,reserve_evaluated=False))
            print(c['case_id'],row['status'],flush=True)
    finally:base.client.close()
    check()

def coverage(case,sources):
    ids={s['section_id'] for s in sources};groups=case['required_evidence_groups']
    n=sum(bool(set(g)&ids) for g in groups)
    return dict(recall=n/len(groups),complete=n==len(groups))

def signature(sources):return sorted((s['section_id'],s['version_id'],digest(s['text'].encode('utf-8'))) for s in sources)

def compare():
    f=check();_,cases=frozen_inputs();r=json.loads((HOME/'routes.json').read_text(encoding='utf-8'))
    if not r['complete'] or r['hashes']!=own_hashes():raise ValueError('Routing capture incomplete or stale')
    routed={row['case_id']:row for row in r['records']};ret=LiveRetriever();records=[]
    try:
        ret.check_ready();t=time.perf_counter();ret._load_model();load_seconds=time.perf_counter()-t
        # Warm both methods with a development request; do not score this call.
        warm=dict(query=cases[0]['question'],doc_id=cases[0]['oracle_doc_id'],kinds=[g[0].split(':',1)[1] for g in cases[0]['required_evidence_groups']],include_drafts=True)
        direct_sources(ret,warm);ret.retrieve(**warm)
        for mode in ['oracle_doc_and_fields','observed_first_request']:
            for c in cases:
                if mode=='oracle_doc_and_fields':
                    request=dict(query=c['question'],doc_id=c['oracle_doc_id'],kinds=[g[0].split(':',1)[1] for g in c['required_evidence_groups']],include_drafts=True)
                else:
                    row=routed[c['case_id']]
                    if row['status']!='retrieval_boundary' or not row['request']['kinds']:continue
                    request=row['request']
                timings={'direct':[],'hybrid_backfill':[]};outputs={}
                for repeat in range(f['repetitions']):
                    order=['direct','hybrid_backfill'] if repeat%2==0 else ['hybrid_backfill','direct']
                    for method in order:
                        t=time.perf_counter();sources=direct_sources(ret,request) if method=='direct' else ret.retrieve(**request)
                        timings[method].append(time.perf_counter()-t);outputs[method]=sources
                records.append(dict(case_id=c['case_id'],mode=mode,request=request,seconds=timings,source_sets_equal=signature(outputs['direct'])==signature(outputs['hybrid_backfill']),coverage={k:coverage(c,v) for k,v in outputs.items()},sections={k:[s['section_id'] for s in v] for k,v in outputs.items()}))
                print(mode,c['case_id'],records[-1]['source_sets_equal'],flush=True)
    finally:
        if ret.client:ret.client.close()
    check();summary={}
    for mode in ['oracle_doc_and_fields','observed_first_request']:
        subset=[row for row in records if row['mode']==mode];summary[mode]=dict(cases=len(subset),equal_source_sets=sum(row['source_sets_equal'] for row in subset),methods={})
        for method in ['direct','hybrid_backfill']:
            times=sorted(t for row in subset for t in row['seconds'][method]);n=len(times)
            summary[mode]['methods'][method]=dict(samples=n,p50_seconds=statistics.median(times) if n else None,p95_seconds=times[max(0,__import__('math').ceil(.95*n)-1)] if n else None,complete_cases=sum(row['coverage'][method]['complete'] for row in subset),macro_evidence_recall=sum(row['coverage'][method]['recall'] for row in subset)/len(subset) if subset else None)
    output=dict(summary=summary,routing_status_counts=dict(Counter(row['status'] for row in r['records'])),records=records,model_load_seconds=load_seconds,routes_sha256=digest((HOME/'routes.json').read_bytes()),hashes=own_hashes(),index_mutated=False,reserve_evaluated=False,online_strategy_changed=False,limits='Component-only retrieval comparison; no answer generation, supplemental evidence preparation, clarification correctness or overall accuracy scoring. Observed subset is first-request boundary only. Oracle coverage is an upper bound. Warm timings exclude routing, model load and answer generation.')
    atomic(HOME/'comparison.json',output);print(json.dumps(dict(summary=summary,routing_status_counts=output['routing_status_counts']),ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['freeze','route','compare']);a=p.parse_args()
    {'freeze':freeze,'route':route,'compare':compare}[a.stage]()
