"""Read-only inventory of evidence and evaluation scope; no model or DB calls."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,hashlib
from datetime import datetime
from zoneinfo import ZoneInfo
from collections import Counter
from supplemental_evidence import load_sources
from catalog import atomic

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def build():
    pointer=ROOT/'run/active_index.json';before=pointer.read_bytes()
    manifest=json.loads(before)
    docs=json.loads((ROOT/manifest['documents_path']).read_text(encoding='utf-8'))
    sections=[json.loads(line) for line in (ROOT/manifest['sections_path']).read_text(encoding='utf-8').splitlines()]
    folders=['identity','outbound','beijing_locations','hk_locations','outbound_materials','residence_flow','overseas','outbound_online_v2']
    registries={name:load_sources(ROOT/'review'/name) for name in folders}
    refs=[s for sources in registries.values() for s in sources]
    baseline=json.loads((ROOT/'evaluation/expanded_retrieval_report.json').read_text(encoding='utf-8'))
    evidence_paths=['README.md','docs/独立评估协议.md','live_retriever.py','evaluate_expanded.py','vector_experiment.py','llm_client.py','dialogue.py','document_import.py','catalog.py','review_management.py','server.py','manage.py','evaluation/expanded_retrieval_report.json','evaluation/hk_five_rollout.json','run/hk_five_tests_final.log']
    evidence_paths+=['audit_project.py','docs/项目整体盘点与路线图.md']
    for name in folders:evidence_paths.append(f'review/{name}/sources.json')
    report=dict(generated_at=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),method='Local source and saved-report inspection; no new semantic evaluation or model calls',
        production_ready=False,active=dict(collection=manifest['collection'],corpus_sha256=manifest['corpus_sha256'],pointer_sha256=digest(pointer),documents=len(docs),sections=len(sections),published_documents=sum(bool(d.get('production_ready')) and d.get('review_state')=='published' for d in docs),unverified_documents=[d['doc_id'] for d in docs if d.get('effective_status')!='verified_current']),
        supplemental=dict(records=len(refs),by_registry={k:len(v) for k,v in registries.items()},unique_source_urls=len({s['url'] for s in refs}),hk_office_districts=sorted(s['district'] for s in registries['hk_locations']),published_records=sum(bool(s.get('production_ready')) for s in refs)),
        historical_retrieval=dict(documents=baseline['documents'],sections=baseline['sections'],evidence_cases=baseline['evidence_cases'],corpus_sha256=baseline['corpus_sha256'],matches_current_corpus=baseline['corpus_sha256']==manifest['corpus_sha256'],answer_accuracy_evaluated=baseline['answer_accuracy_evaluated'],methods={scope:{method:{k:v for k,v in metrics.items() if k!='details'} for method,metrics in methods.items()} for scope,methods in baseline['methods'].items()}),
        section_design=dict(identity='doc_id:section_kind',multiple_chunks_per_kind_supported=False,largest_sections=[dict(section_id=s['doc_id']+':'+s['section_kind'],characters=len(s['text']),utf8_bytes=len(s['text'].encode('utf-8'))) for s in sorted(sections,key=lambda s:len(s['text']),reverse=True)[:5]],kind_counts=dict(Counter(s['section_kind'] for s in sections))),
        checks=dict(registry_integrity=True,input_hashes_match=all(digest(ROOT/p)==value for p,value in manifest['input_hashes'].items()),active_pointer_unchanged=pointer.read_bytes()==before),
        evidence_hashes={p:digest(ROOT/p) for p in evidence_paths})
    for name,file in [('doctor','run/project_audit_doctor.json'),('health','run/project_audit_health.json')]:
        path=ROOT/file
        if path.exists():
            d=json.loads(path.read_text(encoding='utf-8'))
            report[name]=dict(file=file,sha256=digest(path),status=d.get('status'),all_passed=d.get('all_passed'),generation_model_called=d.get('generation_model_called'))
    atomic(ROOT/'evaluation/project_audit_snapshot.json',report)
    print(json.dumps(dict(documents=len(docs),sections=len(sections),supplemental_records=len(refs),published_documents=report['active']['published_documents'],historical_baseline_matches=report['historical_retrieval']['matches_current_corpus'],checks=report['checks']),ensure_ascii=False))
    return report

if __name__=='__main__':build()
