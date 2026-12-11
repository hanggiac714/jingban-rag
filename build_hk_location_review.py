"""Build independent, office-only HK/Macao references from saved official pages."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,hashlib
from build_dataset import read_lines
from build_location_review import validate_office_rows
from catalog import atomic

def build():
    folder=ROOT/'review/hk_locations';sources=[]
    specs=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    if len({s['source_id'] for s in specs})!=len(specs) or len({s['district'] for s in specs})!=len(specs):
        raise ValueError('Duplicate HK office source or district')
    for spec in specs:
        path=ROOT/spec['snapshot_path'];rows=read_lines(path)
        numbers=validate_office_rows(spec,rows)
        name_line=spec.get('matter_name_line',8)
        code_line=spec.get('matter_code_line',102)
        scope_line=spec.get('matter_scope_line',107)
        if any(n not in rows for n in [name_line,code_line,scope_line]):
            raise ValueError('Missing HK/Macao identity or scope line')
        if rows[name_line]!='申办往来港澳通行证' or not rows[code_line].startswith('业务办理项编码') or spec['official_matter_code'] not in rows[code_line]:
            raise ValueError('HK/Macao official matter mismatch')
        if not rows[scope_line].startswith('行使内容') or not all(term in rows[scope_line] for term in ['首次','换发','补发','往来港澳通行证']):
            raise ValueError('HK/Macao operation scope mismatch')
        source=dict(spec)
        source.update(title=spec['district']+'往来港澳通行证：办公信息参考',publisher='北京市政务服务网',page_date=None,checked_on='2026-10-27',role='office_reference',section_kind='office_reference',supports_docs=['HM001','HM002','HM003'],scope='仅展示该港澳通行证官方事项页所列办公信息；不确认个人、签注或具体办理类型可在该窗口受理，出发前须核对官方预约与当前办公安排。',snapshot_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),text='\n'.join(rows[n].strip() for n in numbers),complete_page_snapshot=True,acquisition_method='web_tool_extracted_text',raw_html_available=False,production_ready=False,effective_status='unverified',archive_status='unverified',blockers=['mixed_permit_endorsement_scope','suboffice_scope_requires_review','dynamic_materials_placeholder','stage_limited_timing','raw_html_unavailable','current_hours_unverified','current_acceptance_unverified'])
        source['checked_on']=spec.get('checked_on','2026-10-27')
        sources.append(source)
    atomic(folder/'sources.json',dict(checked_on=max(s['checked_on'] for s in sources),production_ready=False,sources=sources))
    print(dict(hk_office_pages=len(sources),production_ready=False))

if __name__=='__main__':build()
