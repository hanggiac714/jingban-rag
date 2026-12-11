"""Read-only source hints; URL equality is never a content or validity verdict."""
from urllib.parse import urlsplit,urlunsplit
from evidence_audit import collect
from document_import import official_url

def url_key(value):
    p=urlsplit(value)
    return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path or '/',p.query,''))

def check_source(root,source_sha256,source_url=None):
    if source_url:official_url(source_url)
    audit=collect(root)
    if audit['integrity_errors']:
        raise ValueError('当前资料完整性检查未通过，暂不能确认来源是否已收录')
    matches=[]
    for key,record in sorted(audit['records'].items()):
        meta=record['metadata'];provenance=record['provenance']
        url=meta.get('source_url') or meta.get('url');signals=[]
        if source_url and url and url_key(source_url)==url_key(url):signals.append('same_url')
        if source_sha256 and source_sha256==meta.get('raw_source_sha256'):signals.append('same_raw_file')
        if source_sha256 and source_sha256==provenance.get('snapshot_sha256'):signals.append('same_saved_snapshot')
        if signals:
            matches.append(dict(record=key,source_id=meta.get('doc_id') or meta.get('source_id'),
                title=meta.get('title',''),signals=signals,scope=meta.get('scope'),
                existing_document_id=meta.get('doc_id') if key.startswith('document/') else None))
    return dict(matches=matches,matched_records=len(matches),
        checked_documents=audit['counts']['documents'],checked_references=audit['counts']['references'],
        source_url_checked=bool(source_url),official_sites_fetched=False,
        active_pointer_sha256=audit['index']['pointer_sha256'],
        limitations='仅核查当前活动指南与限定注册表，不扫描历史候选。相同URL不表示正文相同；相同留存文本不等于原始HTML。核查不确认政策现行性，也不自动复用或发布候选。')
