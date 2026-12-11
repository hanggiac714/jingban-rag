"""Offline source integrity and semantic-change audit; never grant approval."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,json
from pathlib import Path
from datetime import datetime,timezone
from catalog import digest,atomic
from supplemental_evidence import load_sources
from verification_evidence import load_verification,text_identity

REGISTRIES=('identity','outbound','beijing_locations','hk_locations','outbound_materials','residence_flow','overseas','outbound_online_v2')
PROVENANCE={'snapshot_path','snapshot_sha256','evidence_lines','checked_on','collected_on','collection_timezone','version_id','version_id_meaning','parser_version'}
SCOPE={'region','hukou','operation','document_type','supports_docs','requires_facts','district','scope','section_kind','role'}
REVIEW={'production_ready','effective_status','archive_status','review_state','blockers'}

def fingerprint(value):
    return digest(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8'))

def local(root,relative):
    path=(root/relative).resolve()
    if not path.is_relative_to(root.resolve()):raise ValueError('Evidence path outside project')
    return path

def entry(value,content):
    meta={k:v for k,v in value.items() if k not in {'sections','material_rules','text'}|PROVENANCE}
    if 'material_rules' in value:meta['material_rules_sha256']=fingerprint(value['material_rules'])
    return dict(content_sha256=content,metadata=meta,provenance={k:value[k] for k in sorted(PROVENANCE) if k in value})

def collect(root=ROOT,registries=REGISTRIES):
    root=Path(root).resolve();records={};errors=[];notes={};index={};counts={}
    def error(area,exc):errors.append(dict(area=area,error_type=type(exc).__name__))
    try:
        raw=(root/'run/active_index.json').read_bytes();m=json.loads(raw)
        for p,h in m['input_hashes'].items():
            if digest(local(root,p).read_bytes())!=h:raise ValueError('Index input integrity mismatch')
        doc_bytes=local(root,m['documents_path']).read_bytes();section_bytes=local(root,m['sections_path']).read_bytes()
        if digest(section_bytes)!=m['corpus_sha256']:raise ValueError('Corpus mismatch')
        docs=json.loads(doc_bytes);chunks=[json.loads(l) for l in section_bytes.decode('utf-8').splitlines()]
        if len({d['doc_id'] for d in docs})!=len(docs):raise ValueError('Duplicate document')
        expected={d['doc_id']+':'+s['kind']:s['text'] for d in docs for s in d['sections']}
        actual={s['doc_id']+':'+s['section_kind']:s['text'] for s in chunks}
        if len(actual)!=len(chunks) or actual!=expected:raise ValueError('Document and section mismatch')
        index=dict(pointer_sha256=digest(raw),collection=m['collection'],corpus_sha256=m['corpus_sha256'],documents_sha256=digest(doc_bytes),sections_sha256=digest(section_bytes))
        counts=dict(documents=len(docs),sections=len(chunks),unverified_documents=sum(d.get('effective_status')!='verified_current' for d in docs))
        for d in docs:
            try:
                if digest(local(root,d['snapshot_path']).read_bytes())!=d['snapshot_sha256']:raise ValueError('Document snapshot mismatch')
                records['document/'+d['doc_id']]=entry(d,text_identity(d))
                audit=load_verification(d,root)
                if audit:notes[d['doc_id']]=dict(applies_to_current_text=audit['applies_to_current_text'],scope_matches=audit['scope_matches'],applies_to_current_version=audit['applies_to_current_version'],audit_sha256=digest((root/'review/verification'/d['doc_id']/'audit.json').read_bytes()),grants_approval=False)
            except (ValueError,KeyError,OSError,TypeError) as exc:error('document/'+d.get('doc_id','unknown'),exc)
    except (ValueError,KeyError,OSError,TypeError) as exc:error('active_index',exc)
    registry_meta={}
    for name in registries:
        try:
            folder=root/'review'/name
            # Reuse the same exact-line/hash validation as the online reader.
            sources=load_sources(folder,root=root)
            if len({s['source_id'] for s in sources})!=len(sources):raise ValueError('Duplicate registry source')
            raw=json.loads((folder/'sources.json').read_text(encoding='utf-8'))
            registry_meta[name]={k:v for k,v in raw.items() if k not in {'sources','checked_on'}}
            for s in sources:records['reference/'+name+'/'+s['source_id']]=entry(s,fingerprint(dict(text=s['text'],url=s['url'])))
        except (ValueError,KeyError,OSError,TypeError) as exc:error('registry/'+name,exc)
    counts['references']=sum(k.startswith('reference/') for k in records)
    counts['unverified_references']=sum(k.startswith('reference/') and v['metadata'].get('effective_status')!='verified_current' for k,v in records.items())
    return dict(schema_version=1,index=index,records=records,registry_metadata=registry_meta,verification_notes=notes,counts=counts,integrity_errors=errors,grants_approval=False,official_sites_fetched=False)

def compare(before,after):
    if before.get('integrity_errors') or after.get('integrity_errors'):
        return dict(status='integrity_error',review_required=True,changes=None,exit_code=3)
    changes=[];review=False
    for key in sorted(set(before['records'])|set(after['records'])):
        old=before['records'].get(key);new=after['records'].get(key)
        if old is None or new is None:
            changes.append(dict(record=key,type='added' if old is None else 'removed'));review=True;continue
        if old['content_sha256']!=new['content_sha256']:
            changes.append(dict(record=key,type='content_changed'));review=True
        fields=[k for k in sorted(set(old['metadata'])|set(new['metadata'])) if k not in old['metadata'] or k not in new['metadata'] or fingerprint(old['metadata'][k])!=fingerprint(new['metadata'][k])]
        if fields:
            kind='scope_changed' if set(fields)&SCOPE else 'review_status_changed' if set(fields)&REVIEW else 'metadata_changed'
            changes.append(dict(record=key,type=kind,fields=fields));review=True
        if old['provenance']!=new['provenance']:
            changes.append(dict(record=key,type='provenance_changed',fields=[k for k in sorted(set(old['provenance'])|set(new['provenance'])) if old['provenance'].get(k)!=new['provenance'].get(k)]))
    if before['index']!=after['index']:
        changes.append(dict(record='active_index',type='index_changed'));review=True
    if before['registry_metadata']!=after['registry_metadata']:
        changes.append(dict(record='registries',type='registry_metadata_changed'));review=True
    if before['verification_notes']!=after['verification_notes']:
        changes.append(dict(record='verification_notes',type='verification_notes_changed'));review=True
    stale=[key for key,value in after['verification_notes'].items() if not value['applies_to_current_version']]
    review=review or bool(stale)
    return dict(status='review_required' if review else 'trace_updates_only' if changes else 'unchanged',review_required=review,changes=changes,stale_verification_notes=stale,exit_code=2 if review else 0)

def save_baseline(path,data):
    if data['integrity_errors']:raise ValueError('Cannot baseline invalid evidence')
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    wrapper=dict(created_at=datetime.now(timezone.utc).isoformat(),data=data,data_sha256=fingerprint(data))
    with path.open('x',encoding='utf-8') as handle:json.dump(wrapper,handle,ensure_ascii=False,indent=2)

def read_baseline(path):
    wrapper=json.loads(Path(path).read_text(encoding='utf-8'))
    if wrapper.get('data_sha256')!=fingerprint(wrapper['data']) or wrapper['data'].get('schema_version')!=1:raise ValueError('Baseline integrity/schema mismatch')
    return wrapper['data']

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['snapshot','check']);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--output',type=Path)
    a=p.parse_args(argv)
    if a.output and a.output.resolve()==a.baseline.resolve():p.error('Report cannot overwrite baseline')
    current=collect()
    if a.action=='snapshot':
        if current['integrity_errors']:
            result=dict(status='integrity_error',current=current,grants_approval=False)
            if a.output:atomic(a.output,result)
            print(json.dumps(result,ensure_ascii=False));return 3
        save_baseline(a.baseline,current);print(json.dumps(dict(status='snapshot_created',counts=current['counts'],grants_approval=False),ensure_ascii=False));return 0
    baseline=read_baseline(a.baseline);result=dict(compare(baseline,current),current=current,baseline_sha256=digest(a.baseline.read_bytes()),checked_at=datetime.now(timezone.utc).isoformat(),grants_approval=False,official_sites_fetched=False)
    if a.output:atomic(a.output,result)
    print(json.dumps({k:v for k,v in result.items() if k!='current'},ensure_ascii=False));return result['exit_code']

if __name__=='__main__':raise SystemExit(main())
