"""Render the expanded authored acceptance set and its actual responses."""
from pathlib import Path
import json
import argparse

root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('--suite',choices=['expanded','identity','temporary'],default='expanded')
args=parser.parse_args()
report=json.loads((root/f'evaluation/{args.suite}_chat_report.json').read_text(encoding='utf-8'))
lines=['# '+{'identity':'身份证','temporary':'非京籍临时身份证','expanded':'扩展'}[args.suite]+'问答场景验收','',
       f'{report["scenario_count"]}组人工构造场景，{report["turn_count"]}轮对话，自动检查通过{report["passed_turns"]}轮。', '',
       '这是开发验收，检查状态、出处、部分条件分支与措辞，不是独立真实用户准确率。资料的现行适用性仍在核验。', '',
       '| 场景 | 轮次 | 结果 | 实际状态 |','|---|---:|---|---|']
for row in report['records']:
    response=row['response']
    lines.append(f'| {row["scenario_id"]} {row["name"]} | {row["turn"]} | {"通过" if row["passed"] else "未通过"} | {response.get("status")} |')
lines += ['', '## 实际回答','']
for row in report['records']:
    response=row['response']
    lines += [f'### {row["scenario_id"]} 第{row["turn"]}轮：{row["name"]}', '',
              '用户：'+row['message'], '',response.get('answer',json.dumps(response,ensure_ascii=False)), '']
    for source in response.get('sources',[]):
        lines.append(f'- [{source["title"]}]({source["url"]})')
    lines.append('')
if args.suite=='expanded':
    lines += ['## 此轮修正','',
          '- 模型选择来源段落编号，由程序取出原文，避免模型改写引用。',
          '- 短于8字的来源可引用完整原文，禁止补字或只截取不完整词语。',
          '- 线上签注材料缺少依据时，说明待核对并提供渠道，不套用线下清单。',
          '- 用户更正条件或表达不确定时，更新或撤回旧条件。',
          '- 市内其他派出所签注问题，先确认指南区分的相关条件。',
          '- 约束无依据的材料细节，避免代替正式资格审核的确定措辞。', '',
          '测试临时文件、常见模型缓存和日志均在D盘项目目录；测试结束后自动清理临时样本。']
if args.suite=='identity':
    lines += ['## 验收范围','',
              '- 区分居住地与户籍、初领/换领/补领/临时证、未成年人陪同与正式证前置条件。',
              '- 区分换领原因对应费用；非京籍初领工本费用独立收费政策补足，同页时限冲突仍说明待核对。',
              '- 非京籍临时证解释补充来源的跨省办理路径，仍保留当前完整材料、费用、时限待核对的边界。',
              '- 保留居住证问答及切换事项的回归场景。',
              '- 条件提取失败最多修复一次，仍须通过原话依据校验；失败不写入会话。', '']
    lines += ['人工核读发现模型曾给非京籍初领户口簿添加来源未写的“原件”。现已增加来源限定检查及I02负面检查。该规则只检查引用来源中是否存在原件/复印件要求，不能证明这些要求与每个材料名称的对应关系都正确；答案语义仍需复核。', '']
if args.suite=='temporary':
    lines += ['## 验证范围','',
              '本轮真实调用模型解析用户问题，经本机API返回按字段组织的证据说明。非京籍临时证分支使用人工限定的补充依据，由程序生成解释，本轮这些分支不经过向量召回或模型自由生成答案。此套件只要求API可达，不把它当作Milvus等完整依赖已就绪；不能据此评价向量召回质量。', '',
              '检查费用、规范时限计时起点、多轮追问、混合问题的未解决字段，以及网上办理和材料差异。完整当前材料清单仍未核实。', '']
(root/f'evaluation/{args.suite}_acceptance.md').write_text('\n'.join(lines),encoding='utf-8')
print(f'Rendered evaluation/{args.suite}_acceptance.md')
