"""Request-local, bounded metadata only. Never record prompts, queries or secrets."""
import time,copy,json,logging,threading
from logging.handlers import RotatingFileHandler
from contextvars import ContextVar
from contextlib import contextmanager
from collections import Counter
from datetime import datetime,timezone

CURRENT=ContextVar('beijing_request_trace',default=None)
ALLOWED={'task','repair','model','usage_available','prompt_tokens','completion_tokens','total_tokens','policy','doc_id','kinds','count','requested_count','cached','registry','status','clarification_field','reason'}

class Trace:
    def __init__(self,request_id):
        self.request_id=request_id;self.started=time.perf_counter();self.finished=None;self.events=[];self.dropped=0
        self.started_at=datetime.now(timezone.utc).isoformat()
        self.stages=Counter();self.paths=set();self.model_count=0;self.tasks=Counter();self.repairs=0;self.missing_usage=0;self.incomplete_usage=0
        self.tokens={k:0 for k in ['prompt_tokens','completion_tokens','total_tokens']}
    def add(self,stage,seconds=0.,outcome='ok',error_type=None,**metadata):
        data={k:v for k,v in metadata.items() if k in ALLOWED}
        self.stages[stage]+=max(0.,seconds)
        path={'direct_fetch':'direct_fields','hybrid_search':'hybrid','embedding_model_load':'hybrid','reference_evidence':'scoped_reference'}.get(stage)
        if path:self.paths.add(path)
        if stage=='model':
            self.model_count+=1;self.tasks[data.get('task','other')]+=1;self.repairs+=bool(data.get('repair'))
            self.missing_usage+=not data.get('usage_available',False)
            self.incomplete_usage+=not all(type(data.get(k)) is int for k in self.tokens)
            for k in self.tokens:
                if type(data.get(k)) is int:self.tokens[k]+=data[k]
        if len(self.events)>=128:self.dropped+=1;return
        self.events.append(dict(stage=stage,seconds=max(0.,seconds),outcome=outcome,**({'error_type':error_type} if error_type else {}),**copy.deepcopy(data)))
    def snapshot(self):
        return dict(schema_version=1,request_id=self.request_id,started_at_utc=self.started_at,scope='dialogue_before_commit',observed_seconds=(self.finished or time.perf_counter())-self.started,paths_attempted=sorted(self.paths),stage_seconds=dict(self.stages),model_calls=self.model_count,model_calls_by_task=dict(self.tasks),repair_calls=self.repairs,usage_missing_calls=self.missing_usage,usage_incomplete_calls=self.incomplete_usage,known_token_totals=dict(self.tokens),token_totals_complete=self.incomplete_usage==0,events=copy.deepcopy(self.events),dropped_events=self.dropped,counts_complete=True,stage_seconds_are_additive=False)

@contextmanager
def capture(request_id):
    trace=Trace(request_id);token=CURRENT.set(trace)
    try:yield trace
    finally:trace.finished=time.perf_counter();CURRENT.reset(token)

def mark(stage,**metadata):
    trace=CURRENT.get()
    if trace:trace.add(stage,**metadata)

@contextmanager
def span(stage,**metadata):
    trace=CURRENT.get();values=dict(metadata)
    if trace is None:
        yield values;return
    start=time.perf_counter()
    try:yield values
    except Exception as exc:
        trace.add(stage,time.perf_counter()-start,'error',type(exc).__name__,**values);raise
    else:trace.add(stage,time.perf_counter()-start,**values)

_LOG_LOCK=threading.Lock()

def failure_snapshot(trace,error):
    if trace is None:return None
    trace.add('response_error',outcome='error',error_type=type(error).__name__)
    result=trace.snapshot()
    try:
        from runtime_paths import ROOT
        logger=logging.getLogger('beijing-telemetry-failures')
        with _LOG_LOCK:
            if not logger.handlers:
                path=ROOT/'run/telemetry_failures.jsonl';path.parent.mkdir(parents=True,exist_ok=True)
                handler=RotatingFileHandler(path,maxBytes=2*1024*1024,backupCount=2,encoding='utf-8')
                handler.setFormatter(logging.Formatter('%(message)s'));logger.addHandler(handler);logger.setLevel(logging.INFO);logger.propagate=False
        logger.info(json.dumps(result,ensure_ascii=False))
    except Exception:
        # Diagnostics must never replace the original failure.
        pass
    return result
