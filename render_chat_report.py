"""Render the saved acceptance results for human review."""
import json
from pathlib import Path

root=Path(__file__).resolve().parent
report=json.loads((root/'evaluation/chat_smoke_report.json').read_text(encoding='utf-8'))
records=report['records']
lines=['# 问答流程联合验收记录','',
       f'本轮检查：{report["count"]}个场景，通过{sum(r["passed"] for r in records)}个。', '',
       '运行路径：本机API → qwen-plus对话理解 → 条件追问 → BGE-M3/Milvus检索及字段补取 → qwen-plus回答 → 引用校验。', '',
       '问题为人工构造验收题。检查状态、证据章节、少量材料分支与内部字段泄漏，不作为全面语义正确率。资料仍是待核验开发样本。', '',
       '| 场景 | 期望 | 实际 | 结果 |','|---|---|---|---|']
for record in records:
    response=record['response']
    actual=response.get('status')
    if response.get('clarification_field'):
        actual+=' / '+response['clarification_field']
    lines.append(f'| {record["name"]} | {record["expected_status"]} | {actual} | {"通过" if record["passed"] else "未通过"} |')
lines += ['', '## 实际对话与出处', '']
for record in records:
    response=record['response']
    lines += ['### '+record['name'],'','用户：'+record['message'],'',response.get('answer',json.dumps(response,ensure_ascii=False)),'']
    for source in response.get('sources',[]):
        lines.append(f'- [{source["title"]}]({source["url"]})'+(' / '+source['section_id'] if source.get('section_id') else ''))
    lines.append('')
lines += ['## 本轮验证范围与剩余工作','',
          '- 32项本地回归覆盖数据引用、会话隔离、条件承接、生成修复上限和真实健康探测。',
          '- 完整聊天页面、MySQL/Redis持久化与缓存尚未实现。会话目前保存在内存。',
          '- 官方资料的原始HTML获取、归档标识和部分时间条件差异仍需继续核验。',
          '- 后续需扩大事项范围，采集真实用户问法，建立独立评测集。',
          '- 中断与数据库不可用时的旧验收结果已归档在chat_runs/，首轮模型提取失败保存在chat_smoke_initial_failed.json。']
(root/'evaluation/chat_acceptance.md').write_text('\n'.join(lines),encoding='utf-8')
print('Rendered evaluation/chat_acceptance.md')
