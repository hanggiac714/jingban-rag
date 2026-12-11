"""Inventory scoped business scenarios without equating chapters with eligibility."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from catalog import atomic,digest
from supplemental_evidence import field_sources,load_sources

FIELDS={'materials':{'materials','offline_materials'},'procedure':{'procedure'},'fees':{'fees'},'processing_time':{'processing_time'},'channels':{'channels','locations','endorsement_channels'}}

def profiles(doc_id):
    if doc_id.startswith(('PP','HM')):
        return [('普通居民·成年',dict(age_under16=False,applicant_group='ordinary')),('普通居民·未满16周岁',dict(age_under16=True,applicant_group='ordinary')),('现役军人',dict(age_under16=False,applicant_group='military')),('登记备案人员',dict(age_under16=False,applicant_group='registered_staff')),('定居国外短期回国',dict(age_under16=False,applicant_group='overseas_settled'))]
    if doc_id.startswith('ID'):return [('本人·成年',dict(age_under16=False,proxy=False)),('未满16周岁',dict(age_under16=True))]
    result=[('本人办理',dict(proxy=False)),('代办情形',dict(proxy=True))]
    if doc_id=='BJ003':result.append(('新址寄住或借住',dict(housing_type='borrowed')))
    return result

def build(root=ROOT):
    root=Path(root).resolve()
    pointer=(root/'run/active_index.json').read_bytes();manifest=json.loads(pointer)
    docs=json.loads((root/manifest['documents_path']).read_text(encoding='utf-8'))
    common=next(d for d in docs if d['doc_id']=='OUTBOUND');rows=[]
    for doc in docs:
        if doc['doc_id']=='OUTBOUND':continue
        for label,facts in profiles(doc['doc_id']):
            fields={}
            for kind,aliases in FIELDS.items():
                ids=[s['section_id'] for s in doc['sections'] if s['kind'] in aliases]
                refs=field_sources(doc['doc_id'],kind,True,facts)
                ids += [s['section_id'] for s in refs]
                if kind=='channels' and doc['doc_id'].startswith(('PP','HM')):ids += [s['section_id'] for s in common['sections'] if s['kind']=='channels']
                fields[kind]=dict(evidence_ids=list(dict.fromkeys(ids)),chapter_or_scoped_excerpt_present=bool(ids),conditional_scopes=[s['scope'] for s in refs])
            outbound=doc['doc_id'].startswith(('PP','HM'))
            exact=doc['doc_id'].startswith('HM') and facts.get('applicant_group') in {'ordinary','military','registered_staff'}
            note='章节或限定摘录存在，不代表已覆盖该情形的全部条件、现行性或个人受理资格。'
            scope='已有条件路由，待情形核对'
            if exact:scope='材料按条件筛选原文；其他字段分别处理'
            elif outbound:scope='既有路由与生成；本轮未做此人群专项评测'
            if doc['doc_id'].startswith('HM') and facts.get('applicant_group')=='overseas_settled':scope='已加限定专项参考；完整材料与个人适用性待核对'
            if doc['doc_id']=='BJ003' and facts.get('housing_type')=='borrowed':scope='当前明确保留材料缺口'
            rows.append(dict(doc_id=doc['doc_id'],title=doc['title'],profile=label,facts=facts,fields=fields,code_scope=scope,verified_current=doc.get('effective_status')=='verified_current' and bool(doc.get('production_ready')),note=note,full_online_procedure_available=False if outbound else None))
    residence_gap=sorted({r['doc_id'] for r in rows if r['doc_id'].startswith('BJ') and not r['fields']['procedure']['chapter_or_scoped_excerpt_present']})
    coverage=json.loads((root/'evaluation/knowledge_coverage.json').read_text(encoding='utf-8'))
    priorities=[
        dict(priority='P0',gap='现行性与归档标识核验',documents=sorted({r['doc_id'] for r in rows if not r['verified_current']}),next_action='核对原始页面、动态材料、归档显示及实际适用范围，不能因页面可读直接批准。'),
        dict(priority='P1',gap='居住证完整办理流程未单列',documents=residence_gap,next_action='先找官方完整步骤，办理方式和办理渠道不能替代完整流程。'),
        dict(priority='P1',gap='港澳本证定居国外短期回国人员适用性',documents=['HM001','HM002','HM003'],next_action='单独核对身份和材料依据；通用内地居民材料不能自动算已覆盖该人群。'),
        dict(priority='P1',gap='身份证代理情形专项不足',documents=[d['doc_id'] for d in docs if d['doc_id'].startswith('ID')],next_action='未列入本轮人群矩阵，不计为已覆盖；先核对可代办情形和证据，再建专项题。'),
        dict(priority='P2',gap='出入境完整线上流程',documents=[d['doc_id'] for d in docs if d['doc_id'].startswith(('PP','HM'))],next_action='已有现场流程和预约/网办条件，仍需完整线上操作步骤。'),
        dict(priority='P2',gap='港澳本证区级办公缺口',districts=coverage['missing_hk_office_districts'],next_action='补独立本证事项来源，不能借用护照地址；优先与材料适用范围一起核对。'),
    ]
    report=dict(generated_at=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),active_pointer_sha256=digest(pointer),business_documents=len(docs)-1,scenario_rows=len(rows),rows=rows,priorities=priorities,production_ready=False,limits='Authored scenario inventory, not an exhaustive Cartesian product or a success-rate benchmark. Evidence presence and verified applicability are separate.')
    report['partial_residence_process_references']=[dict(source_id=s['source_id'],channel=s['channel'],supports_docs=s['supports_docs'],full_procedure_available=False) for s in load_sources(root/'review/residence_flow')]
    report['overseas_scoped_references']=[dict(source_id=s['source_id'],scope=s['scope'],supports_docs=s['supports_docs'],full_material_list_available=False) for s in load_sources(root/'review/overseas')]
    atomic(root/'evaluation/business_coverage.json',report)
    lines=['# 业务情形覆盖盘点','','自动生成：'+report['generated_at'],'','覆盖 '+str(len(docs)-1)+' 个办理文档、'+str(len(rows))+' 个选定情形。“有依据”只指存在章节或按条件加载的摘录，不表示该情形已完整实现、当前有效或个人可受理。未列出的情形不计为已覆盖。','','| 文档 | 选定人群/情形 | 材料 | 流程 | 费用 | 时限 | 渠道 | 程序处理范围 |','|---|---|---|---|---|---|---|---|']
    for row in rows:lines.append('| '+row['doc_id']+' '+row['title']+' | '+row['profile']+' | '+' | '.join('有依据，待核对' if row['fields'][kind]['chapter_or_scoped_excerpt_present'] else '未单列/未补齐' for kind in FIELDS)+' | '+row['code_scope']+' |')
    lines+=['','## 采集与核验优先级','']
    for p in priorities:lines.append('- '+p['priority']+' '+p['gap']+'：'+p['next_action'])
    lines+=['','## 阅读限制','','出入境流程依据只覆盖国家指南现场基本流程，不能当作完整网办。办公参考不等于个人窗口受理资格。人群与材料来源条件保存在 evaluation/business_coverage.json，逐字段列出章节ID和限定范围。','','本表不是评估结果，不根据关键词自动宣称材料完整，也不产生“准确率”。当前资料均未据本盘点获准正式发布。']
    (root/'docs/业务覆盖盘点.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    with (root/'docs/业务覆盖盘点.md').open('a',encoding='utf-8') as f:
        f.write('\n另有3条部分流程参考（2016首次申领细则、2026京通APP说明、2020公告中的签注与变更线上基本方法），由独立分支按事项和渠道提供。现行平台路径、当前适用范围与证/卡名称仍需核对，不计入完整流程字段，也不关闭BJ001/BJ002/BJ003的完整流程缺口。\n')
    print(dict(documents=len(docs)-1,scenario_rows=len(rows),residence_procedure_gaps=residence_gap))
    return report

if __name__=='__main__':build()
