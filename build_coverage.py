"""Describe evidence coverage and unresolved gaps without granting approval."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from catalog import atomic,digest
from dialogue import ENUMS
from supplemental_evidence import load_sources

def build(root=ROOT):
    root=Path(root).resolve()
    manifest=json.loads((root/'run/active_index.json').read_text(encoding='utf-8'))
    docs=json.loads((root/manifest['documents_path']).read_text(encoding='utf-8'))
    offices=load_sources(root/'review/beijing_locations')
    hk_offices=load_sources(root/'review/hk_locations')
    districts=sorted(ENUMS['district']-{'其他'})
    rows=[]
    for district in districts:
        refs=[s for s in offices if s['district']==district]
        hk_refs=[s for s in hk_offices if s['district']==district]
        rows.append(dict(district=district,passport_office_reference=bool(refs),sources=[dict(source_id=s['source_id'],url=s['url'],evidence_lines=s['evidence_lines'],snapshot_sha256=s['snapshot_sha256']) for s in refs],confirmed_personal_acceptance=False,hk_office_reference=bool(hk_refs),hk_sources=[dict(source_id=s['source_id'],url=s['url'],evidence_lines=s['evidence_lines'],snapshot_sha256=s['snapshot_sha256']) for s in hk_refs]))
    report=dict(generated_at=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),manifest_sha256=digest((root/'run/active_index.json').read_bytes()),vector_documents=len(docs),vector_sections=manifest['rows'],supplemental_records=len(load_sources())+len(load_sources(root/'review/outbound'))+len(offices),districts=rows,passport_office_districts=sum(r['passport_office_reference'] for r in rows),missing_passport_office_districts=[r['district'] for r in rows if not r['passport_office_reference']],production_ready=False,unverified_documents=[d['doc_id'] for d in docs if d.get('effective_status')!='verified_current' or not d.get('production_ready')],outbound_full_online_procedure_available=False,notes='Office references are not complete business coverage or eligibility validation; no source was approved by generating this inventory.')
    report['supplemental_records']+=len(hk_offices)
    report['hk_office_districts']=sum(r['hk_office_reference'] for r in rows)
    report['missing_hk_office_districts']=[r['district'] for r in rows if not r['hk_office_reference']]
    conditional_materials=load_sources(root/'review/outbound_materials')
    report['supplemental_records']+=len(conditional_materials)
    residence_flow=load_sources(root/'review/residence_flow')
    report['supplemental_records']+=len(residence_flow)
    overseas=load_sources(root/'review/overseas')
    report['supplemental_records']+=len(overseas)
    online=load_sources(root/'review/outbound_online_v2')
    report['supplemental_records']+=len(online)
    report['outbound_partial_online_references']=[dict(source_id=s['source_id'],scope=s['scope'],supports_docs=s['supports_docs'],full_procedure_available=False) for s in online]
    report['overseas_scoped_references']=[dict(source_id=s['source_id'],scope=s['scope'],supports_docs=s['supports_docs'],full_material_list_available=False) for s in overseas]
    report['partial_residence_process_references']=[dict(source_id=s['source_id'],supports_docs=s['supports_docs'],channel=s['channel'],scope=s['scope'],full_procedure_available=False) for s in residence_flow]
    report['conditional_material_sources']=[dict(source_id=s['source_id'],supports_docs=s['supports_docs'],requires_facts=s['requires_facts'],scope=s['scope']) for s in conditional_materials]
    review=load_sources()+load_sources(root/'review/outbound')+offices+hk_offices+conditional_materials+online
    fields={'materials':{'materials','offline_materials'},'procedure':{'procedure'},'fees':{'fees'},'processing_time':{'processing_time'},'channels':{'channels','locations','endorsement_channels'}}
    report['documents']=[dict(doc_id=d['doc_id'],title=d['title'],original_fields={kind:bool(aliases.intersection({s['kind'] for s in d['sections']})) for kind,aliases in fields.items()},declared_missing_sections=d.get('missing_sections',[]),scoped_supplemental_fields=sorted({s['section_kind'] for s in review if d['doc_id'] in s.get('supports_docs',[]) and s['role'] in {'field_support','supplementary_reference','conflict_reference'}}),verified_current=d.get('effective_status')=='verified_current' and bool(d.get('production_ready'))) for d in docs if d['doc_id']!='OUTBOUND']
    atomic(root/'evaluation/knowledge_coverage.json',report)
    lines=['# 资料覆盖与缺口清单','','自动生成：'+report['generated_at'],'','向量语料 '+str(len(docs))+' 份 / '+str(manifest['rows'])+' 章节；限定补充、对照与办公记录 '+str(report['supplemental_records'])+' 条。统计不合并为“全部已验证页面数”。','','## 区级办公参考','','这是独立事项来源的办公字段覆盖，不代表个人可在所列窗口受理，也不表示该区其他事项已收录。港澳证不能借用护照地址。','','| 地区 | 护照办公参考 | 港澳证办公参考 | 个人受理资格确认 |','|---|---|---|---|']
    for row in rows:lines.append('| '+row['district']+' | '+('已收录，待核验' if row['passport_office_reference'] else '缺少')+' | '+('已收录，待核验' if row['hk_office_reference'] else '缺少')+' | 未确认 |')
    lines+=['','## 原文与补充字段矩阵','','“有”只表示原文有对应章节，不表示材料完整、当前有效或能正确回答所有情形；“未单列”不是断言官方没有相关规定。办理方式不直接算完整流程。OUTBOUND为共同渠道页，不列为独立办理事项。','','| 文档 | 材料 | 流程 | 费用 | 时限 | 渠道/地点 | 限定补充字段 | 现行性 |','|---|---|---|---|---|---|---|---|']
    labels={'procedure':'流程','fees':'费用','processing_time':'时限','materials':'材料','channels':'渠道'}
    for d in report['documents']:
        available=['有' if d['original_fields'][key] else '未单列' for key in fields]
        supplements='、'.join(labels.get(k,k) for k in d['scoped_supplemental_fields']) or '无'
        lines.append('| '+d['doc_id']+' '+d['title']+' | '+' | '.join(available)+' | '+supplements+' | '+('已核实' if d['verified_current'] else '未核实')+' |')
    lines+=['','ID002原文没有费用章节，已有独立收费依据作限定补充；出入境6事项的基本现场流程来自国家指南，共同渠道来自OUTBOUND，不能据此视为完整线上流程或已确认北京窗口细则。']
    lines+=['','## 条件性材料补充','','港澳本证HM001/HM002/HM003的NHMINOR2023仅在已确认未满16周岁时加载；NHMIL2023、NHSTAFF2023分别仅用于现役军人、登记备案人员的单位函材料条款。三条记录为限定字段补充，不是三份完整指南。普通居民不加载单位函补充，成年人不加载未成年人补充。保留北京原文的条件性免交说明，不自动确认个人满足免交条件。']
    lines+=['','护照办公参考覆盖 '+str(report['passport_office_districts'])+'/16 区，仍缺 '+str(len(report['missing_passport_office_districts']))+' 区。','','## 后续采集优先级','','1. 核对现有页面事项范围、动态材料与原始HTML；当前未确认现行有效的文档：'+', '.join(report['unverified_documents'])+'。','2. 继续补区级办公与受理范围，优先核对当前地址、办公时间、预约方式；保留人工窗口与智能自助、咨询与正式受理的区别。','3. 获取完整线上换补发流程，不能套用全国现场四步；首次申请与线上预约也不能混同。','4. 核对具体材料情形、环节时限和端到端签发时限；不得把动态“无需材料”占位或审查环节天数当成完整承诺。','5. 对变更、跨区和混合主题持续补题；题集通过率与资料现行有效性分别记录。','','## 使用范围','','本清单不批准资料、不切换索引、不更新窗口政策。来源、逐条原文行号与hash保存在 evaluation/knowledge_coverage.json 及 review/beijing_locations/sources.json。新增资料后运行 build_coverage.py 重新生成，避免手工维护的覆盖数字过期。']
    lines+=['','港澳证独立办公参考覆盖 '+str(report['hk_office_districts'])+'/16 区，仍缺 '+str(len(report['missing_hk_office_districts']))+' 区。原文与限定引用保存在 review/hk_locations/sources.json；同址不代表可以跨证件复用来源。']
    (root/'docs/资料缺口清单.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    with (root/'docs/资料缺口清单.md').open('a',encoding='utf-8') as f:
        f.write('\n## 定居国外人员专项参考\n\n新增1条2026年北京官方通知，限定提供在京居住华侨的分局办理范围及有效普通护照、定居国外凭证等部分材料参考。不是完整材料清单，不确认短期回国申请人的个人资格；普通居民、军人、登记备案人员不加载。\n')
        f.write('\n## 居住证流程参考\n\n现有4条部分流程参考：2016实施细则首次申领环节、2026京通APP申领操作说明、2020公安局公告的线上基本方法，以及2026北京警务共同入口、填报上传和提交审核参考。签注/地址变更线上流程优先选择2026共同入口参考，2020记录保留溯源。京通说明的证/卡名称不同；北京警务文末下载打印仅指户籍类证明，不套用于居住证。四条均不计为完整现行流程，BJ001/BJ002/BJ003的完整流程缺口继续保留。\n')
    print(dict(vector_documents=len(docs),office_districts=report['passport_office_districts'],missing_districts=len(report['missing_passport_office_districts']),supplemental_records=report['supplemental_records']))
    return report

if __name__=='__main__':build()
