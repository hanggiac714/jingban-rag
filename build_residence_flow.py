"""Register partial residence-process references; never mark complete or published."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import re,hashlib
from catalog import atomic

def build():
    folder=ROOT/'review/residence_flow'
    specs=[('RCFLOW2016','RULE2016','2016-09-27','北京市公安局等部门','https://www.beijing.gov.cn/zhengce/gfxwj/201905/t20190522_59507.html',[87,115,119,121,123],'offline','2016实施细则中的首次申领受理、补正、审核和制发环节参考；当前电子证领取与计时口径待核对。'),('RCONLINE2026','JINGTONG2026','2026-08-20','北京市政务服务和数据管理局','https://www.beijing.gov.cn/fuwu/bmfw/sy/jrts/202608/t20260820_4829882.html',[20,22,24,26,28,30,32,33,35,37,39,41,43],'online','京通APP居住证（卡）申领操作参考；标题为居住证，结果段为电子居住登记卡，适用范围待核对。')]
    sources=[]
    for sid,name,date,publisher,url,numbers,channel,scope in specs:
        path=folder/'evidence'/f'{name}.txt'
        rows={int(m[1]):m[2].strip() for line in path.read_text(encoding='utf-8').splitlines() if (m:=re.fullmatch(r'L(\d+): ?(.*)',line))}
        if sorted(rows)!=list(range(len(rows))):raise ValueError('Incomplete page line snapshot')
        text='\n'.join(rows[n] for n in numbers)
        if name=='RULE2016' and not all(x in text for x in ['受理回执单','补正','制发']):raise ValueError('Missing process clauses')
        if name=='JINGTONG2026' and not all(x in text for x in ['个人中心','电子居住登记卡','居住证（卡）申领']):raise ValueError('Missing online scope')
        sources.append(dict(source_id=sid,title=scope,url=url,publisher=publisher,page_date=date,checked_on='2026-10-28',role='procedure_reference',section_kind='procedure',supports_docs=['BJ001'],channel=channel,scope=scope,snapshot_path=path.relative_to(ROOT).as_posix(),snapshot_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),evidence_lines=numbers,text=text,acquisition_method='web_tool_page_lines',complete_page_snapshot=True,raw_html_available=False,production_ready=False,effective_status='unverified',archive_status='unverified',full_procedure_available=False,blockers=['current_applicability_unverified','raw_html_unavailable','process_scope_requires_review']))
    path=folder/'evidence/ELECTRONIC2020.txt'
    rows={int(m[1]):m[2].strip() for line in path.read_text(encoding='utf-8').splitlines() if (m:=re.fullmatch(r'L(\d+): ?(.*)',line))}
    if sorted(rows)!=list(range(22)):raise ValueError('Incomplete electronic notice snapshot')
    if not all(x in rows[8] for x in ['北京市居住证','北京市居住登记卡']) or not all(x in rows[10] for x in ['变更','签注']):raise ValueError('Notice does not explicitly cover both operations and certificates')
    if not all(x in rows[13] for x in ['登记注册','业务类型','上传相关材料','线下核实']):raise ValueError('Missing electronic process scope')
    sources.append(dict(source_id='RCGENERAL2020',title='北京市公安局电子居住证（卡）签注、变更基本办理方法参考',url='https://gaj.beijing.gov.cn/xxfb/jwbd/202012/t20201231_2194617.html',publisher='北京市公安局',page_date='2020-12-31',page_date_basis='URL date; body states effective 2021-01-01',checked_on='2026-10-28',role='procedure_reference',section_kind='procedure',supports_docs=['BJ002','BJ003'],channel='online',scope='2020年电子居住证（卡）公告中明确涵盖签注、变更的基本填报与核实环节；不是现行界面逐步操作，不确认个人资格、材料清单、总时限或当前展示平台。',snapshot_path=path.relative_to(ROOT).as_posix(),snapshot_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),evidence_lines=[10,12,13],text='\n'.join(rows[n] for n in [10,12,13]),acquisition_method='web_tool_page_lines',complete_page_snapshot=True,raw_html_available=False,production_ready=False,effective_status='unverified',archive_status='unverified',full_procedure_available=False,blockers=['historical_platform_names','current_applicability_unverified','not_step_by_step_interface_guide']))
    sources[-1]['blockers'].append('raw_html_unavailable')
    sources[-1]['raw_html_capture_attempt']='review/residence_flow/evidence/ELECTRONIC2020_capture_failure.json'
    path=folder/'evidence/POLICE2026.txt'
    rows={int(m[1]):m[2].strip() for line in path.read_text(encoding='utf-8').splitlines() if (m:=re.fullmatch(r'L(\d+): ?(.*)',line))}
    if sorted(rows)!=list(range(279)):raise ValueError('Incomplete 2026 police page snapshot')
    if not all(term in rows[106] for term in ['非本市户籍居民','电子居住证申领、签注、地址变更','符合条件']):raise ValueError('Missing residence operation scope')
    if '2026-04-15' not in rows[84] or '首都精神文明建设委员会办公室' not in rows[259]:raise ValueError('Missing publisher/date provenance')
    numbers=[106,112,114,115,117,119]
    text='\n'.join(rows[n] for n in numbers)
    if '户籍类证明' not in rows[121] or '下载打印' in text:raise ValueError('Proof result must not become residence result')
    sources.append(dict(source_id='RCENTRY2026',title='北京警务居住证签注、地址变更共同入口与提交参考',
        url='https://www.bjwmb.gov.cn/wmdt/sjsq/10124339.html',publisher='首都文明网（转载平安北京、首都社区警务等）',
        page_date='2026-04-15',checked_on='2026-10-30',role='procedure_reference',section_kind='procedure',
        supports_docs=['BJ002','BJ003'],channel='online',
        scope='仅居住证签注、地址变更的北京警务共同入口、填报上传及提交审核参考；不是完整现行逐屏流程，不确认个人资格、材料清单或领取时限。原文下载打印结果仅指户籍类证明，不适用于居住证。',
        snapshot_path=path.relative_to(ROOT).as_posix(),snapshot_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        evidence_lines=numbers,text=text,acquisition_method='web_tool_page_lines',complete_page_snapshot=True,
        raw_html_available=False,production_ready=False,effective_status='unverified',archive_status='unverified',
        full_procedure_available=False,excluded_result_lines=[121,219],
        blockers=['raw_html_unavailable','current_applicability_unverified','shared_entry_not_complete_procedure','household_proof_result_not_residence_result']))
    atomic(folder/'sources.json',dict(production_ready=False,sources=sources))
    return sources

if __name__=='__main__':print({'partial_process_records':len(build()),'production_ready':False})
