"""Normalize the seven saved official identity-card guide snapshots."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()

import hashlib
import json
import re
from build_dataset import read_lines,clean

FOLDER=ROOT/'candidates/identity'
HEADINGS={
    '办理条件':'eligibility','办理材料':'materials','首次申领所需材料':'materials',
    '办理地点':'locations','办理时间':'office_hours','办理流程':'procedure',
    '有效期':'validity','办理时限':'processing_time','领取时限':'processing_time',
    '领取方式':'delivery','办理费用':'fees','收费依据':'fee_basis','办理依据':'legal_basis',
}
OPERATIONS={
    'ID001':('initial','beijing'),'ID002':('initial','non_beijing'),
    'ID003':('renewal','beijing'),'ID004':('renewal','non_beijing'),
    'ID005':('replacement','beijing'),'ID006':('replacement','non_beijing'),
    'ID007':('temporary','beijing'),
}

def normalize(source):
    sid=source['source_id']
    path=FOLDER/source['snapshot_path']
    raw=path.read_bytes()
    rows=read_lines(path)
    sections=[]
    current=None
    active=False
    for number,value in rows.items():
        text=clean(value)
        if text.startswith(('您访问的链接即将离开','【6†评价建议','【7†评价建议')):
            break
        if not text or text.startswith('【'):
            continue
        heading=text.rstrip('：:')
        if heading in HEADINGS:
            current={'kind':HEADINGS[heading],'heading':text,'heading_line':number,'evidence_lines':[]}
            sections.append(current)
            active=True
            continue
        if text.startswith('提示：'):
            current={'kind':'notes','heading':'提示','heading_line':number,
                     'heading_inferred':True,'evidence_lines':[number]}
            sections.append(current)
            active=True
            continue
        # The non-Beijing initial guide starts with an introductory eligibility paragraph.
        if not active and sid=='ID002' and '外省市户籍居民' in text:
            current={'kind':'eligibility','heading':'适用对象（原文导语）','heading_line':number,
                     'heading_inferred':True,'evidence_lines':[number]}
            sections.append(current)
            active=True
            continue
        if current is not None:
            # Ignore navigation links, but preserve literal conditions in ordinary text.
            if text.startswith('点击查看：'):
                continue
            current['evidence_lines'].append(number)
    for section in sections:
        section['section_id']=sid+':'+section['kind']
        section['text']='\n'.join(clean(rows[n]) for n in section['evidence_lines'])
    if sid=='ID002' and not any(s['kind']=='locations' for s in sections):
        line=next(n for n,value in rows.items() if '外省市户籍居民' in value and '居住地户籍派出所' in value)
        sections.append({'kind':'locations','heading':'办理地点（原文导语）','heading_line':line,
                         'heading_inferred':True,'evidence_lines':[line],
                         'section_id':sid+':locations','text':clean(rows[line])})
    if len({s['kind'] for s in sections})!=len(sections):
        raise ValueError('Duplicate section type: '+sid)
    if not sections or sections[0]['kind']!='eligibility':
        raise ValueError('No eligibility context: '+sid)
    date_line=next(v for v in rows.values() if v.startswith('日期：'))
    date=re.search(r'\d{4}-\d{2}-\d{2}',date_line)[0]
    op,hukou=OPERATIONS[sid]
    sha=hashlib.sha256(raw).hexdigest()
    return {
        'doc_id':sid,'matter_id':'pilot:'+sid,'official_matter_code':None,
        'title':source['title'].split('_办理指南')[0],
        'document_type':'identity_card','operation':op,'hukou':hukou,
        'region':{'city':'北京市','district':None},
        'source_url':source['url'],'page_display_date':date,
        'collected_on':source['reviewed_on'],'collection_timezone':'Asia/Shanghai',
        'snapshot_path':'candidates/identity/'+source['snapshot_path'],
        'snapshot_sha256':sha,'version_id':'extracted-'+sha[:16],
        'acquisition_method':'web_tool_extracted_text','raw_html_available':False,
        'archive_status':'unverified','effective_status':'unverified',
        'review_state':'draft','production_ready':False,
        'sections':sections,'material_rules':[],
        'missing_sections':[k for k in ['materials','locations','processing_time','fees'] if k not in {s['kind'] for s in sections}],
    }

def build():
    sources=json.loads((FOLDER/'manifest.json').read_text(encoding='utf-8'))
    documents=[normalize(s) for s in sources]
    chunks=[]
    for doc in documents:
        for section in doc['sections']:
            chunks.append({'chunk_id':section['section_id']+':'+doc['snapshot_sha256'][:12],
                           'doc_id':doc['doc_id'],'matter_id':doc['matter_id'],'version_id':doc['version_id'],
                           'source_url':doc['source_url'],'title':doc['title'],'city':'北京市',
                           'section_kind':section['kind'],'heading':section['heading'],'text':section['text'],
                           'evidence_lines':section['evidence_lines'],'review_state':'draft','production_ready':False})
    (FOLDER/'documents.json').write_text(json.dumps(documents,ensure_ascii=False,indent=2),encoding='utf-8')
    (FOLDER/'sections.jsonl').write_text(''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in chunks),encoding='utf-8')
    print('Built identity candidate documents:',len(documents),'sections:',len(chunks))
    return documents,chunks

if __name__=='__main__':
    build()
