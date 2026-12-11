"""Public metadata of the documents loaded by this process, without networking."""
import json
from urllib.parse import urlparse
from runtime_paths import ROOT

TOPIC_LABELS={'eligibility':'条件','materials':'材料','offline_materials':'线下材料',
    'fees':'费用','processing_time':'时限','procedure':'流程','locations':'地点',
    'channels':'渠道','office_hours':'办公时间','validity':'有效期','delivery':'领取方式',
    'handling_method':'办理方式','endorsement_channels':'签注渠道','online_conditions':'网办条件'}

SUPPLEMENTAL_REGISTRIES=('identity','outbound','outbound_materials','outbound_online_v2',
    'overseas','residence_flow','beijing_locations','hk_locations')
ROLE_LABELS={'office_reference':'办公参考，待核验','field_support':'字段依据，待核验',
    'supplementary_reference':'补充参考，待核验','procedure_reference':'流程参考，待核验',
    'scoped_reference':'限定范围参考，待核验','review_only':'审核对照，不直接用于答复',
    'conflict_reference':'存在冲突，需核验','excluded_history':'历史排除项，不作为现行依据'}

def official_url(url):
    parsed=urlparse(url or '')
    return url if parsed.scheme=='https' and (parsed.hostname or '').endswith('.gov.cn') and not parsed.username and not parsed.password else None

def supplemental_status(include_drafts,root,loaded_ids):
    from supplemental_evidence import load_sources
    rows=[]
    if include_drafts:
        for name in SUPPLEMENTAL_REGISTRIES:
            folder=root/'review'/name
            if not (folder/'sources.json').exists():continue
            for source in load_sources(folder,root=root):
                supported=[d for d in source['supports_docs'] if d in loaded_ids]
                role=source['role']
                rows.append(dict(source_id=source['source_id'],title=source['title'],
                    source_url=official_url(source['url']),district=source.get('district'),
                    scope=source['scope'],status=ROLE_LABELS.get(role,'其他参考，需核验'),
                    role=role,checked_on=source.get('checked_on'),
                    source_display_date=source.get('page_date'),supports_docs=source['supports_docs'],
                    linked_loaded_documents=supported))
    rows.sort(key=lambda s:s['source_id'])
    return dict(records=len(rows),office_records=sum(s['role']=='office_reference' for s in rows),
        mode='development_registry' if include_drafts else 'not_exposed_in_published_mode',
        description='记录数包含限定参考、审核对照及历史排除项，不等于独立来源页或已发布指南数；是否适用于当前问题，以每轮引用和适用范围为准。',
        sources=rows)


def document_status(retriever,include_drafts,root=ROOT):
    from dialogue import MATTERS,NONLOCAL_ID_DOCS
    allowed=set(MATTERS.values())|set(NONLOCAL_ID_DOCS.values())|{'OUTBOUND'}
    documents=retriever.documents
    if isinstance(documents,dict):documents=list(documents.values())
    if not isinstance(documents,list):raise ValueError('Invalid loaded document metadata')
    pointer=json.loads((root/'run/active_index.json').read_text(encoding='utf-8'))
    loaded=getattr(retriever,'collection',None)
    rows=[]
    for d in documents:
        published=(d.get('production_ready') is True and d.get('review_state')=='published'
            and d.get('effective_status')=='verified_current' and d.get('archive_status')=='not_archived')
        enabled=d['doc_id'] in allowed and (include_drafts or published)
        url=official_url(d.get('source_url',''))
        rows.append(dict(doc_id=d['doc_id'],title=d['title'],source_url=url,
            source_display_date=d.get('page_display_date'),collected_on=d.get('collected_on'),
            published_and_verified=published,consultation_enabled=enabled,
            status='已发布资料' if published and enabled else '开发参考，待核验' if enabled else '已加载，当前未开放',
            sections=list(dict.fromkeys(TOPIC_LABELS[s['kind']] for s in d['sections'] if s['kind'] in TOPIC_LABELS))))
    rows.sort(key=lambda r:r['doc_id'])
    return dict(scope='loaded_document_metadata_not_dependency_health',
        data_mode='draft' if include_drafts else 'published',
        loaded_documents=len(rows),consultable_documents=sum(r['consultation_enabled'] for r in rows),
        published_documents=sum(r['published_and_verified'] for r in rows),
        restart_required=loaded!=pointer['collection'],documents=rows,
        supplemental=supplemental_status(include_drafts,root,{d['doc_id'] for d in documents}),
        limitations=['仅展示当前服务已加载资料，待审候选不计入；已加载的新增事项也仍需问答路由支持。',
            '字段名称只表示有对应章节，不保证完整、现行或适用于个人；来源页日期不是政策生效日期。',
            '港澳签注、签证、台湾通行证及北京以外的具体政策尚未接入。',
            '身份证网办完整材料、总拿证时限，以及部分地区的港澳办公依据仍有缺口。'])
