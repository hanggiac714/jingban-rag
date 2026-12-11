"""Bind age- and group-scoped material excerpts without changing vector documents."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import re,hashlib
from catalog import atomic

def build():
    folder=ROOT/'review/outbound_materials';path=folder/'evidence/NIA_HK_MINOR.txt'
    rows={int(m[1]):m[2].strip() for line in path.read_text(encoding='utf-8').splitlines() if (m:=re.fullmatch(r'L(\d+): ?(.*)',line))}
    if not all(term in rows[156] for term in ['未满16周岁','监护证明','复印件','委托书','陪同人']):raise ValueError('Incomplete minor material clause')
    if not all(term in rows[355] for term in ['不可以代办','陪同申请','指纹']):raise ValueError('Missing minor personal-appearance scope')
    numbers=[156,355]
    source=dict(source_id='NHMINOR2023',title='往来港澳通行证：未满16周岁陪同和监护材料补充',url='https://www.nia.gov.cn/n741445/n741604/n1787214/c1817874/content.html',publisher='国家移民管理局',page_date='2023-02-09',checked_on='2026-10-27',role='field_support',section_kind='materials',supports_docs=['HM001','HM002','HM003'],requires_facts={'age_under16':True},scope='仅在确认申请人未满16周岁时补充全国本证陪同、监护材料及复印件要求；陪同不等于代办。保留北京指南2019年后在京提交过监护凭证的条件性免交说明，不推定个人满足免交条件，不扩展签注、窗口资格或所有材料的免交。',snapshot_path=path.relative_to(ROOT).as_posix(),snapshot_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),evidence_lines=numbers,text='\n'.join(rows[n] for n in numbers),acquisition_method='web_tool_line_excerpt',complete_page_snapshot=False,raw_html_available=False,production_ready=False,effective_status='unverified',archive_status='unverified',blockers=['raw_html_unavailable','current_applicability_unverified','beijing_conditional_exemption_requires_case_review'])
    sources=[source]
    staff_path=folder/'evidence/NIA_HK_STAFF.txt'
    staff_rows={int(m[1]):m[2].strip() for line in staff_path.read_text(encoding='utf-8').splitlines() if (m:=re.fullmatch(r'L(\d+): ?(.*)',line))}
    if staff_rows[72]!='（一）内地居民单独申请往来港澳通行证。' or staff_rows[84]!='（二）内地居民申请往来港澳签注。':raise ValueError('Staff clause is not in permit-only material section')
    if not all(term in staff_rows[82] for term in ['军人','登记备案','人事管理权限','同意办理出入境证件的函']):raise ValueError('Incomplete staff material scope')
    for sid,group,label in [('NHMIL2023','military','现役军人'),('NHSTAFF2023','registered_staff','登记备案的国家工作人员')]:
        s=dict(source)
        s.update(source_id=sid,title='往来港澳通行证：'+label+'单位函材料补充',checked_on='2026-10-28',requires_facts={'applicant_group':group},scope='仅在已确认申请人为'+label+'时补充单位按人事管理权限审批出具同意办理出入境证件函的条款；原文另有未实行按需申领地区的条件，不推定个人符合该条件。不扩展签注、网办资格、派出所受理权限或境外回国手续。',snapshot_path=staff_path.relative_to(ROOT).as_posix(),snapshot_sha256=hashlib.sha256(staff_path.read_bytes()).hexdigest(),evidence_lines=[82],text=staff_rows[82],blockers=['raw_html_unavailable','current_applicability_unverified','personal_group_and_unit_authority_require_review'])
        sources.append(s)
    atomic(folder/'sources.json',dict(production_ready=False,sources=sources))
    print(dict(conditional_material_records=len(sources),production_ready=False))
    return sources

if __name__=='__main__':build()
