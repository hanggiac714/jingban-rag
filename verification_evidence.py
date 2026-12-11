"""Read bounded, version-bound research notes; never grant publication approval."""
import json
import re
from urllib.parse import urlparse
from catalog import ROOT,read,digest

def text_identity(document):
    content={s['kind']:s['text'] for s in document['sections']}
    return digest(json.dumps(dict(doc_id=document['doc_id'],source_url=document['source_url'],sections=content),ensure_ascii=False,sort_keys=True).encode())

def scope_identity(document):
    return {key:document.get(key) for key in ('region','hukou','operation','document_type')}

def load_verification(document,root=ROOT):
    if not re.fullmatch('[A-Z0-9_]{1,16}',document['doc_id']): raise ValueError('无效文档编号')
    folder=root/'review/verification'/document['doc_id']
    if not (folder/'audit.json').exists(): return None
    audit=read(folder/'audit.json')
    if audit['doc_id']!=document['doc_id']: raise ValueError('核验记录文档编号不一致')
    enriched=[]
    for source in audit['sources']:
        path=(root/source['snapshot_path']).resolve()
        if not path.is_relative_to(folder.resolve()) or digest(path.read_bytes())!=source['snapshot_sha256']:
            raise ValueError('核验依据hash检查失败')
        snapshot=read(path)
        if snapshot['url']!=source['url'] or not (urlparse(source['url']).hostname or '').endswith('.gov.cn'):
            raise ValueError('核验来源地址不一致')
        method=snapshot.get('acquisition_method','unknown')
        label={'web_tool_selected_text_excerpts':'网页文字摘录','web_search_index_excerpt':'搜索索引片段'}.get(method,'未分类摘录')
        enriched.append(dict(source,evidence_type_label=label,complete_page=bool(snapshot.get('complete_page',False)),
                             live_dynamic_verified=bool(snapshot.get('live_dynamic_expansion_verified',False))))
    # A parser can move line numbers without changing evidence wording.
    text_matches=audit['document_text_sha256']==text_identity(document)
    scope_matches=audit.get('applicable_scope')==scope_identity(document)
    return dict(audit,sources=enriched,applies_to_current_text=text_matches,scope_matches=scope_matches,
                applies_to_current_version=text_matches and scope_matches,
                grants_approval=False)
