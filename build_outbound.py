"""Normalize six official guides plus a separately sourced channel guide."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import hashlib,json,re
from build_dataset import read_lines,clean
from catalog import Catalog,atomic

FOLDER=ROOT/'candidates/outbound'
HEADINGS={'申请条件':'eligibility','办理材料':'materials','快递服务':'delivery','有效期':'validity','办结时限':'processing_time','收费标准':'fees'}

def build():
    sources=json.loads((FOLDER/'manifest.json').read_text(encoding='utf-8'));docs=[];chunks=[]
    for source in sources:
        sid=source['source_id'];path=FOLDER/source['snapshot_path'];rows=read_lines(path)
        if len(rows)!=source['expected_lines']:raise ValueError('Incomplete snapshot '+sid)
        sections=[]
        if sid=='OUTBOUND':
            for kind,heading,numbers in [('channels','官方预约与办理地点',[57,58,64,68,70]),('online_conditions','网上换补发适用条件与城市范围',[11,12]),('notes','户籍地特殊要求与本人办理提示',[19,21,104]),('delivery','领取与寄递渠道',[78,80,84,85])]:
                sections.append(dict(kind=kind,heading=heading,evidence_lines=numbers))
        else:
            current=None
            for n,value in rows.items():
                text=clean(value)
                if text.startswith('您访问的链接'):break
                key=text.rstrip('：:')
                if key in HEADINGS:
                    current=dict(kind=HEADINGS[key],heading=text,evidence_lines=[]);sections.append(current);continue
                if sid=='HM001' and n==61:
                    current=dict(kind='historical_note',heading='原页面历史说明，待核对',evidence_lines=[]);sections.append(current)
                if current is not None and text:current['evidence_lines'].append(n)
        for s in sections:
            s['section_id']=sid+':'+s['kind'];s['text']='\n'.join(clean(rows[n]) for n in s['evidence_lines'])
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        page_date=None if sid=='OUTBOUND' else re.search(r'\d{4}-\d{2}-\d{2}',rows[7])[0]
        blockers=['raw_html_unavailable','archive_visibility_unverified','current_applicability_unverified','materials_completeness_unverified']
        if sid.startswith('HM'):blockers+=['fee_text_typo_requires_review']
        if sid=='HM001':blockers+=['historical_note_requires_review']
        doc=dict(doc_id=sid,matter_id='pilot:'+sid,official_matter_code=None,title=source['title'],
            document_type='passport' if sid.startswith('PP') else 'hk_macao_permit' if sid.startswith('HM') else 'outbound_common',
            operation={'001':'initial','002':'renewal','003':'replacement'}.get(sid[-3:],'common'),
            region=dict(city='北京市',district=None),source_url=source['url'],page_display_date=page_date,
            collected_on='2026-10-27',collection_timezone='Asia/Shanghai',acquisition_method='web_tool_extracted_text',
            raw_html_available=False,snapshot_path=path.relative_to(ROOT).as_posix(),snapshot_sha256=sha,
            version_id='extracted-'+sha[:24],parser_version='outbound-headings-v1',effective_status='unverified',
            archive_status='unverified',review_state='draft',production_ready=False,blockers=blockers,
            sections=sections,material_rules=[])
        docs.append(doc)
        for s in sections:
            chunks.append(dict(chunk_id=s['section_id']+':'+sha[:12],doc_id=sid,matter_id=doc['matter_id'],
                version_id=doc['version_id'],source_url=doc['source_url'],title=doc['title'],city='北京市',
                section_kind=s['kind'],heading=s['heading'],text=s['text'],evidence_lines=s['evidence_lines'],review_state='draft',production_ready=False))
    Catalog().validate(docs,chunks)
    atomic(FOLDER/'documents.json',docs)
    (FOLDER/'sections.jsonl').write_text(''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in chunks),encoding='utf-8')
    print(dict(official_pages=len(sources),business_matters=6,documents=len(docs),sections=len(chunks)))
    return docs,chunks

if __name__=='__main__':build()
