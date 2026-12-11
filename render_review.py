"""Generate a human-readable review copy of the draft dataset."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
docs = json.loads((root / 'draft/documents.json').read_text(encoding='utf-8'))
out = ['# 北京居住证：三个事项的数据整理稿', '',
       '用途：核对资料、开发解析与检索。当前有效性、归档标识可见性尚未核实，不作为现行办事结论。', '',
       '本稿的内容来自联网阅读工具保存的文本快照，原始 HTML 尚未下载成功。', '',
       '## 跨来源问题', '',
       '专题指南与朝阳区正式事项页对登记卡时间条件有不同表述，见 review_issues.json 的 ISSUE-002。现阶段保留两份证据，不自动判定谁优先。', '']
for d in docs:
    out += [f'## {d["doc_id"]} {d["title"]}', '',
            f'官方页面：[{d["title"]}]({d["source_url"]})', '',
            f'页面显示日期：{d["page_display_date"]}；状态：待核验；资料范围：北京市主题指南，尚未绑定官方事项编码。', '',
            f'保存的证据：../{d["snapshot_path"]}。下列行号仅指该提取文本快照。', '']
    for s in d['sections']:
        numbers = [s['heading_line']] + s['evidence_lines']
        out += [f'### {s["heading"]}', '', f'证据位置：L{min(numbers)}—L{max(numbers)}', '', s['text'], '']
    out += ['### 材料条件标注', '', '| 标注 | 关系 | 适用条件 | 证据 |', '|---|---|---|---|']
    for r in d['material_rules']:
        ev = r['evidence']
        out.append(f'| {r["rule_id"]} | {r["logic"]} | {json.dumps(r["when"], ensure_ascii=False)} | L{ev["line_start"]}—L{ev["line_end"]} |')
    out += ['', '标注用于保留条件关系。source_text_only 表示复杂规则仍保留原文，尚未转换成可执行判定规则。', '']
(root / 'draft/review.md').write_text('\n'.join(out), encoding='utf-8')
print('Rendered draft/review.md')
