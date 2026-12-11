"""Explain saved expanded retrieval results; never alter cases or model settings."""
from runtime_paths import ROOT
import hashlib
import json

def main():
    folder=ROOT/'evaluation'
    report=json.loads((folder/'expanded_retrieval_report.json').read_text(encoding='utf-8'))
    raw=(folder/'expanded_retrieval_cases.jsonl').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=report['cases_sha256']:
        raise ValueError('Case file changed; do not interpret a stale report')
    active=json.loads((ROOT/'run/active_index.json').read_text(encoding='utf-8'))
    if active['corpus_sha256']!=report['corpus_sha256']:
        raise ValueError('Active corpus changed; report is historical')
    cases=[json.loads(line) for line in raw.decode('utf-8').splitlines()]
    count=report['evidence_cases']
    lines=['# 当前十份指南：检索结果解读','',
           f'固定{count}个直接证据开发问题，{len(report["excluded_cases"])}个非纯检索问题单独排除。以下均未调用生成模型，也没有使用线上字段补取。', '',
           '## 对照结果','',
           '| 范围 | 方法 | 至少一条证据@3 | 全部所需证据@3 | MRR@3 |','|---|---|---:|---:|---:|']
    for scope,methods in report['methods'].items():
        for name,m in methods.items():
            lines.append(f'| {scope} | {name} | {round(m["section_hit_at_3"]*count)}/{count} | {round(m["all_sections_at_3"]*count)}/{count} | {m["mean_reciprocal_rank_at_3"]:.3f} |')
    global_methods=report['methods']['global']
    routed=report['methods']['known_matter']
    hybrid=global_methods['hybrid']; rerank=global_methods['hybrid_rerank']
    delta=rerank['all_sections_at_3']-hybrid['all_sections_at_3']
    lines+=['','## 如何解释','',
            f'- 全库混合检索完整证据召回为{hybrid["all_sections_at_3"]:.1%}；预先给定正确事项后的混合检索为{routed["hybrid"]["all_sections_at_3"]:.1%}。这说明事项范围对章节检索的影响；正确事项组使用题集提供的理想过滤，不能算成线上路由准确率。',
            f'- 全库混合检索加重排后，完整证据召回变化{delta*100:+.1f}个百分点。这个差异只对应本题集、现有候选与默认权重，不是所有业务的普遍结论。',
            '- 默认混合检索的完整证据召回低于稠密检索。保留这个负面结果，不因为混合方案组件更多就宣称效果更好；也不根据本轮开发题直接调整线上权重。',
            '- 一个问题只命中费用而漏掉时限，Hit@3仍可能成功；因此同时查看全部证据@3与逐题结果。',
            '- 否定、年龄和住所条件经常位于同一材料章节。章节命中不能证明条件解释正确，仍需独立问答验收。',
            '- 在线路径还会按用户主题补取章节，网页表现可能优于纯检索；不能把这些规则收益全部归给BGE。',
            '- 本轮不根据结果修改权重、题集或答案标签；后续优化需要另存实验版本并保留本基线。', '',
            '## 预先给定正确事项后，是否需要上线重排','']
    before=routed['hybrid']; after=routed['hybrid_rerank']
    if after['all_sections_at_3']>before['all_sections_at_3']:
        lines.append('本题集在理想事项过滤后，重排提高了完整证据召回。可作为后续受控试验候选，但应先测真实路由、端到端答案与延迟，再决定是否上线。')
    else:
        lines.append('本题集在理想事项过滤后，重排没有提高完整证据召回。当前保持线上混合检索与字段补取，暂不只因模型可用就加到所有请求中。')
    lines+=['','## 口语、否定与其他类别（全库组）','',
            '这是小样本分组观察，标签仅用于统计，不参与检索。','',
            '| 标签 | 题数 | BM25 Hit@3 | 稠密 Hit@3 | 混合 Hit@3 | 重排 Hit@3 |','|---|---:|---:|---:|---:|---:|']
    for tag in sorted({tag for c in cases for tag in c.get('tags',[])}):
        ids={c['case_id'] for c in cases if tag in c.get('tags',[])}
        values=[]
        for name in ['bm25','dense','hybrid','hybrid_rerank']:
            details=[d for d in global_methods[name]['details'] if d['case_id'] in ids]
            values.append(f'{sum(d["section_hit_at_3"] for d in details)}/{len(details)}')
        lines.append('| '+tag+' | '+str(len(ids))+' | '+' | '.join(values)+' |')
    lines+=['','## 全库混合检索：按题号列前五个未完整召回案例','']
    failures=[d for d in hybrid['details'] if not set(d['target_section_ids']).issubset(d['retrieved_section_ids'])]
    for d in failures[:5]:
        lines += [f'### {d["case_id"]}：{d["question"]}', '',
                  '所需章节：'+', '.join(d['target_section_ids']), '',
                  '实际Top3：'+', '.join(d['retrieved_section_ids']), '']
    if not failures:
        lines.append('本轮未出现该类失败。仍需查看重排变化与其他方法，不能据此推断独立准确率。')
    lines+=['','## 开销与复现','',
            f'重排去重候选对数量：{report["model_metadata"]["unique_reranked_pairs"]}；本次重排墙钟耗时：{report["timings"]["rerank_wall_seconds"]:.1f}秒；是否命中重排缓存：{report["model_metadata"]["rerank_cache_used"]}。这包含加载/批处理开销，不是单条线上请求延迟。',
            '', '题集、语料hash、模型指纹及全部逐题结果见expanded_retrieval_report.json；复现命令：manage.py evaluate。原3份指南报告仍是另一批历史实验。']
    (folder/'expanded_retrieval_analysis.md').write_text('\n'.join(lines),encoding='utf-8')
    print('Rendered expanded_retrieval_analysis.md')

if __name__=='__main__':
    main()
