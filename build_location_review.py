"""Preserve office-only extracts; mixed matter scope does not grant eligibility."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,hashlib
from build_dataset import read_lines
from catalog import atomic

def validate_office_rows(spec,rows):
    numbers=spec.get('evidence_lines',[100,101]);layout=spec.get('layout','table')
    if len(rows)!=spec.get('expected_lines',157):raise ValueError('Incomplete office snapshot')
    if numbers!=sorted(set(numbers)) or any(n not in rows for n in numbers):raise ValueError('Invalid office evidence lines')
    if layout=='table':
        valid=len(numbers)==2 and rows[numbers[0]].startswith('办理时间和地点') and rows[numbers[1]].startswith('咨询方式') and spec['district'] in rows[numbers[0]]
    elif layout=='mobile':
        valid=len(numbers)==2 and spec['district'] in rows[numbers[0]] and '咨询电话' in rows[numbers[1]]
    elif layout=='government_directory':
        valid=(len(numbers)==4 and rows[numbers[0]].lstrip('# ').strip()==spec['district']+'政务服务中心' and rows[numbers[1]].startswith('工作时间：') and rows[numbers[2]].startswith('地址：') and spec['district'] in rows[numbers[2]] and rows[numbers[3]].lstrip('· ').strip()=='申办普通护照' and not any(rows[n].startswith('### ') and rows[n].strip()!='### 可办理业务' for n in range(numbers[0]+1,numbers[-1]+1)))
    else:valid=False
    if not valid:raise ValueError('Office fields, layout or district mismatch')
    return numbers

def build():
    folder=ROOT/'review/beijing_locations';sources=[]
    specs=[s for name in ['manifest.json','expansion_manifest.json','batch_manifest.json'] for s in json.loads((folder/name).read_text(encoding='utf-8'))]
    if len({s['district'] for s in specs})!=len(specs):raise ValueError('Duplicate office district')
    for spec in specs:
        path=ROOT/spec['snapshot_path'];rows=read_lines(path)
        numbers=validate_office_rows(spec,rows)
        full='\n'.join(rows.values())
        blockers=['raw_html_unavailable','current_hours_unverified','current_acceptance_unverified']
        if '第十一条' in full and '首次申请' in full:blockers.append('matter_scope_inconsistent')
        if '该事项无需提交申请材料' in full:blockers.append('dynamic_materials_placeholder')
        if '审查与决定' in full:blockers.append('stage_limited_timing')
        if spec.get('layout')=='government_directory':blockers.append('multi_center_scope_limited')
        source=dict(spec)
        source.update(title=spec.get('title',spec['district']+'申办普通护照指南：办公信息参考'),publisher=spec.get('publisher','北京市政务服务网'),page_date=None,checked_on='2026-10-27',role='office_reference',section_kind='office_reference',supports_docs=['PP001','PP002','PP003'],scope='仅展示该官方页面所列办公信息；不确认个人或具体办理类型可在该窗口受理，出发前须核对官方预约与当前办公安排。',snapshot_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),evidence_lines=numbers,text='\n'.join(rows[n].strip() for n in numbers),complete_page_snapshot=True,acquisition_method='web_tool_extracted_text',raw_html_available=False,production_ready=False,effective_status='unverified',archive_status='unverified',blockers=blockers)
        sources.append(source)
    atomic(folder/'sources.json',dict(checked_on='2026-10-27',production_ready=False,sources=sources))
    print(dict(office_pages=len(sources),production_ready=False))

if __name__=='__main__':build()
