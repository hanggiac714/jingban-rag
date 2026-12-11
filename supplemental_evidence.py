"""Read explicitly reviewed field evidence, with snapshot and exact-line checks."""
import hashlib
import json
import re
from runtime_paths import ROOT
from telemetry import span

def load_sources(folder=None,*,root=None):
    base=ROOT if root is None else root
    with span('registry_read',registry=(folder or base/'review/identity').name):
        return _read_sources(folder,root=base)

def _read_sources(folder=None,*,root=None):
    base=ROOT if root is None else root
    folder=folder or base/'review/identity'
    registry=json.loads((folder/'sources.json').read_text(encoding='utf-8'))
    for source in registry['sources']:
        path=(base/source['snapshot_path']).resolve()
        if not path.is_relative_to(base.resolve()):
            raise ValueError('Invalid supplemental evidence path')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=source['snapshot_sha256']:
            raise ValueError('Supplemental snapshot hash mismatch')
        lines={int(m[1]):m[2].strip() for line in path.read_text(encoding='utf-8').splitlines()
               if (m:=re.match(r'^L(\d+):\s?(.*)$',line))}
        exact='\n'.join(lines[n] for n in source['evidence_lines'])
        if source['text']!=exact:
            raise ValueError('Supplemental evidence does not match saved lines')
    return registry['sources']

def field_sources(doc_id,kind,include_drafts=False,facts=None):
    # These annotations do not publish the original guides or silently bypass
    # the development-data switch.
    if not include_drafts:
        return []
    allowed={'field_support','supplementary_reference','conflict_reference'}
    result=[]
    registry=load_sources()
    if doc_id in {'PP001','PP002','PP003','HM001','HM002','HM003'}:
        registry+=load_sources(ROOT/'review/outbound')
    if doc_id in {'HM001','HM002','HM003'} and kind=='materials':
        registry+=load_sources(ROOT/'review/outbound_materials')
    for source in registry:
        if source['role'] not in allowed or doc_id not in source['supports_docs'] or kind!=source['section_kind']:
            continue
        if any(type((facts or {}).get(key)) is not type(value) or (facts or {}).get(key)!=value for key,value in source.get('requires_facts',{}).items()):continue
        result.append(dict(source_id=source['source_id'],doc_id=source['source_id'],
            section_id=source['source_id']+':'+kind,section_kind=kind,heading=source['scope'],
            title=source['title'],text=source['text'],url=source['url'],page_date=source['page_date'],
            review_state=source['role'],snapshot_path=source['snapshot_path'],
            evidence_lines=source['evidence_lines'],version_id=source['snapshot_sha256'],
            scope=source['scope'],checked_on=source['checked_on'],production_ready=False))
    return result

def outbound_time_review_sources(doc_id,include_drafts=False):
    """Comparison evidence is available only to the explicit review branch."""
    if not include_drafts:return []
    sources=load_sources(ROOT/'review/outbound')
    return [dict(source_id=s['source_id'],doc_id=s['source_id'],section_id=s['source_id']+':processing_time',section_kind='processing_time',heading=s['scope'],title=s['title'],text=s['text'],url=s['url'],page_date=s['page_date'],review_state=s['role'],snapshot_path=s['snapshot_path'],evidence_lines=s['evidence_lines'],version_id=s['snapshot_sha256'],scope=s['scope'],checked_on=s['checked_on'],production_ready=False) for s in sources if s['role']=='review_only' and doc_id in s['supports_docs']]
