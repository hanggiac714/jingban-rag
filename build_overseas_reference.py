"""Register a scoped Beijing notice, without inventing a full material list."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import hashlib,re
from catalog import atomic

def build():
    path=ROOT/'review/overseas/evidence/BJ_OVERSEAS2026.txt'
    rows={int(m[1]):m[2].strip() for line in path.read_text(encoding='utf-8').splitlines() if (m:=re.fullmatch(r'L(\d+): ?(.*)',line))}
    if sorted(rows)!=list(range(41)):raise ValueError('Incomplete notice snapshot')
    if not all(x in rows[19] for x in ['在京居住','华侨','往来港澳台通行证','有效普通护照','定居国外凭证']):raise ValueError('Missing applicant scope')
    if '2026-05-22' not in rows[5] or '预约查询' not in rows[30]:raise ValueError('Missing date or official lookup')
    numbers=[5,17,19,26,30]
    source=dict(source_id='BJOVERSEAS2026',title='在京居住华侨：分局出入境业务与部分材料参考',publisher='北京市公安局出入境管理局',url='https://www.beijing.gov.cn/fuwu/bmfw/sy/jrts/tzxx/202605/t20260522_4662725.html',page_date='2026-05-22',checked_on='2026-10-28',role='scoped_reference',section_kind='materials',supports_docs=['HM001','HM002','HM003'],requires_facts={'applicant_group':'overseas_settled'},scope='仅供已确认定居国外短期回国的中国公民查询港澳本证时参考；原通知针对在京居住华侨，未确认每位短期回国申请人满足该条件。不构成完整材料清单、年龄专项规则、个人受理资格或签注接入。',snapshot_path=path.relative_to(ROOT).as_posix(),snapshot_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),evidence_lines=numbers,text='\n'.join(rows[n] for n in numbers),acquisition_method='web_tool_page_lines',complete_page_snapshot=True,raw_html_available=False,production_ready=False,effective_status='unverified',archive_status='unverified',full_material_list_available=False,blockers=['complete_material_list_missing','personal_residence_scope_unverified','current_applicability_unverified','raw_html_unavailable'])
    atomic(ROOT/'review/overseas/sources.json',dict(production_ready=False,sources=[source]))
    return [source]

if __name__=='__main__':print(dict(scoped_records=len(build()),production_ready=False))
