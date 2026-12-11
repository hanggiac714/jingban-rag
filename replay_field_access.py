"""Full dialogue engine replay, isolating retrieval from model nondeterminism."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,copy,json,time,zipfile
from types import SimpleNamespace
from dataclasses import asdict
from collections import Counter
from catalog import atomic,digest
from evaluate_field_access import check as parent_check,direct_sources
from live_retriever import LiveRetriever
from dialogue import DialogueEngine,Conversation
from llm_client import JSONModelClient,ModelResponseError
from e2e_field_cases import CASES

HOME=ROOT/'evaluation/field_dialogue_v1'

def key(system,payload,max_tokens):
    return dict(system=system,payload=copy.deepcopy(payload),max_tokens=max_tokens)

class RecordingModel:
    def __init__(self,base):self.base=base;self.tape=[]
    def complete_json(self,system,payload,max_tokens):
        entry=dict(request=key(system,payload,max_tokens));self.tape.append(entry)
        try:
            result=self.base.complete_json(system,payload,max_tokens);entry['result']=copy.deepcopy(result);return result
        except ModelResponseError as exc:
            entry['model_response_error']=str(exc);raise

class ReplayMismatch(RuntimeError):pass

class ReplayModel:
    def __init__(self,tape):self.tape=tape;self.position=0
    def complete_json(self,system,payload,max_tokens):
        if self.position>=len(self.tape):raise ReplayMismatch('Extra model call')
        entry=self.tape[self.position]
        if entry['request']!=key(system,payload,max_tokens):raise ReplayMismatch('Model input changed; do not substitute a different response')
        self.position+=1
        if 'model_response_error' in entry:raise ModelResponseError(entry['model_response_error'])
        return copy.deepcopy(entry['result'])

class DirectPilot(LiveRetriever):
    """Experiment-only adapter; no product configuration or online switch."""
    def __init__(self):super().__init__();self.requests=[]
    def retrieve(self,query,doc_id,kinds,include_drafts=False):
        self.requests.append(dict(doc_id=doc_id,kinds=kinds,fallback=not bool(kinds)))
        if not kinds:return super().retrieve(query,doc_id,kinds,include_drafts)
        with self.lock:return direct_sources(self,dict(query=query,doc_id=doc_id,kinds=kinds,include_drafts=include_drafts))

def hashes():
    return {p:digest((ROOT/p).read_bytes()) for p in ['replay_field_access.py','e2e_field_cases.py','evaluation/field_access_v1/freeze.json']}

def check():
    parent_check();f=json.loads((HOME/'freeze.json').read_text(encoding='utf-8'))
    if f['hashes']!=hashes():raise ValueError('Replay experiment changed')

def freeze():
    parent_check();HOME.mkdir(parents=True,exist_ok=True)
    if (HOME/'freeze.json').exists():raise FileExistsError('Preserve frozen version')
    atomic(HOME/'freeze.json',dict(hashes=hashes(),cases=len(CASES),turns=sum(len(c['messages']) for c in CASES),policy='Live baseline model responses replayed only for exactly equal prompts and payloads',online_strategy_changed=False,reserve_evaluated=False))
    print('Frozen field_dialogue_v1')

def canonical(response):return {k:v for k,v in response.items() if k!='timings'}

def validate(case,responses):
    last=responses[-1];sections={s['section_id'] for s in last['sources']};ids={s['source_id'] for s in last['sources']}
    checks=dict(statuses=[r['status'] for r in responses]==case['statuses'],required_sections=set(case['sections'])<=sections,forbidden_sections=not set(case.get('forbidden_sections',[]))&sections,forbidden_sources=not set(case.get('forbidden_sources',[]))&ids,terms=all(t in last['answer'] for t in case.get('terms',[])))
    if 'clarifications' in case:checks['clarifications']=[r.get('clarification_field') for r in responses]==case['clarifications']
    if 'unresolved' in case:checks['unresolved']=set(last.get('unresolved_topics',[]))==set(case['unresolved'])
    checks['citation_binding']=all(ref['source_id'] in {s['source_id'] for s in r['sources']} and any(ref['source_id']==s['source_id'] and ref['quote'] in s['text'] for s in r['sources']) for r in responses for item in r.get('evidence_items',[]) for ref in item.get('evidence',[]))
    if not case.get('drafts',True):checks['no_draft_leak']=all(not r['sources'] for r in responses)
    return checks

def run():
    check()
    if (HOME/'report.json').exists():raise FileExistsError('Do not overwrite first-run results')
    base=JSONModelClient();sdk=base.client;usage=[]
    def measured_create(*args,**kwargs):
        start=time.perf_counter();row=dict(kind='extraction' if 'message' in json.loads(kwargs['messages'][1]['content']) else 'generation');usage.append(row)
        try:
            response=sdk.chat.completions.create(*args,**kwargs)
            row['usage']=response.usage.model_dump() if response.usage is not None else None
            return response
        except Exception as exc:row['error_type']=type(exc).__name__;raise
        finally:row['seconds']=time.perf_counter()-start
    base.client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=measured_create)))
    original=LiveRetriever();pilot=DirectPilot();rows=[]
    try:
        original.check_ready();pilot.check_ready()
        for case in CASES:
            start=time.perf_counter();usage_start=len(usage);model=RecordingModel(base);row=dict(id=case['id'])
            try:
                state=Conversation();engine=DialogueEngine(model,original,case.get('drafts',True));baseline=[engine.respond(state,msg) for msg in case['messages']]
                replay=ReplayModel(model.tape);other=Conversation();engine=DialogueEngine(replay,pilot,case.get('drafts',True));before=len(pilot.requests);candidate=[engine.respond(other,msg) for msg in case['messages']]
                checks=validate(case,baseline)
                checks.update(replay_checks_passed=all(validate(case,candidate).values()),responses_equal=[canonical(r) for r in baseline]==[canonical(r) for r in candidate],state_equal=asdict(state)==asdict(other),all_model_calls_consumed=replay.position==len(model.tape))
                row.update(passed=all(checks.values()),checks=checks,baseline=baseline,candidate=candidate,model_tape=model.tape,candidate_requests=pilot.requests[before:],logical_model_calls=len(model.tape),real_baseline_calls=len(usage)-usage_start,real_replay_calls=0)
            except Exception as exc:row.update(passed=False,error_type=type(exc).__name__,model_tape=model.tape)
            row.update(usage=usage[usage_start:],experiment_wall_seconds=time.perf_counter()-start);rows.append(row)
            atomic(HOME/'report.json',dict(records=rows,complete=len(rows)==len(CASES),all_passed=len(rows)==len(CASES) and all(r['passed'] for r in rows),online_strategy_changed=False,reserve_evaluated=False,model_name=base.model,limits='DialogueEngine-only controlled replay, not HTTP/MySQL/UI acceptance or independent semantic grading. Replay has zero real model latency and must not be used for end-to-end speed/cost comparison.'))
            print(case['id'],row['passed'],row.get('checks',row.get('error_type')),flush=True)
        check()
        atomic(HOME/'usage.json',dict(actual_calls=len(usage),by_kind=dict(Counter(r['kind'] for r in usage)),calls=usage,missing_usage=sum(r.get('usage') is None for r in usage),currency_cost_measured=False))
        print(dict(all_passed=all(r['passed'] for r in rows),cases=len(rows),actual_calls=len(usage)))
    finally:
        sdk.close()
        for ret in [original,pilot]:
            if ret.client:ret.client.close()
    return 0 if all(r['passed'] for r in rows) else 1

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['freeze','run']);a=p.parse_args()
    if a.stage=='freeze':freeze()
    else:raise SystemExit(run())
