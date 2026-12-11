"""An offline BM25 development baseline, not current official guidance.

Uses rank_bm25/jieba from the existing course project's Python environment.
No database connection, LLM call, generated answer or vector embedding.
"""
import argparse
import hashlib
import json
import logging
import re
from pathlib import Path

from runtime_paths import configure_runtime,CACHE_ROOT
configure_runtime()

import jieba
from rank_bm25 import BM25Okapi

ROOT = Path(__file__).resolve().parent
jieba.setLogLevel(logging.ERROR)
jieba.dt.tmp_dir = str(CACHE_ROOT/'jieba')
(CACHE_ROOT/'jieba').mkdir(exist_ok=True)

def tokenize(text):
    return [t.lower() for t in jieba.lcut(text) if re.search(r'[\w\u4e00-\u9fff]', t)]

class RetrievalBaseline:
    def __init__(self, include_drafts=False, root=ROOT):
        self.root = root
        docs = json.loads((root / 'draft/documents.json').read_text(encoding='utf-8'))
        self.docs = {d['doc_id']: d for d in docs}
        chunks = [json.loads(line) for line in (root / 'draft/sections.jsonl').read_text(encoding='utf-8').splitlines()]
        # Draft access is explicit. Published data is not available yet.
        self.chunks = [c for c in chunks if include_drafts or
                       (c['production_ready'] and self.docs[c['doc_id']]['production_ready']
                        and self.docs[c['doc_id']]['review_state'] == 'published'
                        and self.docs[c['doc_id']]['effective_status'] == 'verified_current'
                        and self.docs[c['doc_id']]['archive_status'] == 'not_archived')]
        self.include_drafts = include_drafts
        self.model = BM25Okapi([tokenize(c['title']+' '+c['heading']+' '+c['text']) for c in self.chunks]) if self.chunks else None

    def search(self, query, k=3, city='北京市', doc_id=None):
        if k <= 0:
            raise ValueError('k must be positive')
        if not query.strip() or not self.model:
            return []
        scores = self.model.get_scores(tokenize(query))
        candidates = [(float(scores[i]), c) for i, c in enumerate(self.chunks)
                      if c['city'] == city and (doc_id is None or c['doc_id'] == doc_id) and scores[i] > 0]
        candidates.sort(key=lambda pair: (-pair[0], pair[1]['chunk_id']))
        return [dict(score=score, doc_id=c['doc_id'], section_id=c['doc_id']+':'+c['section_kind'],
                     heading=c['heading'], title=c['title'], text=c['text'],
                     source_url=c['source_url'], snapshot_path=self.docs[c['doc_id']]['snapshot_path'],
                     evidence_lines=c['evidence_lines'], version_id=c['version_id'],
                     review_state=c['review_state'], production_ready=c['production_ready'])
                for score, c in candidates[:k]]

def evaluate(root=ROOT):
    baseline = RetrievalBaseline(include_drafts=True, root=root)
    cases = [json.loads(line) for line in (root / 'evaluation/cases.jsonl').read_text(encoding='utf-8').splitlines()]
    # Only direct evidence questions: no routing/clarification judgment is simulated.
    eligible = [c for c in cases if c['type'] == 'evidence_lookup']
    details = []
    for c in eligible:
        hits = baseline.search(c['question'], k=3)
        sections = [h['section_id'] for h in hits]
        target_sections = set(c['target_section_ids'])
        matched = len(target_sections.intersection(sections))
        rr = next((1/(i+1) for i, s in enumerate(sections) if s in target_sections), 0.0)
        details.append({'case_id': c['case_id'], 'question': c['question'],
                        'target_section_ids': c['target_section_ids'],
                        'retrieved_section_ids': sections,
                        'doc_hit_at_1': bool(hits and hits[0]['doc_id'] in c['target_doc_ids']),
                        'section_hit_at_3': matched > 0,
                        'section_recall_at_3': matched/len(target_sections),
                        'reciprocal_rank_at_3': rr,
                        'top_scores': [h['score'] for h in hits]})
    count = len(details)
    average = lambda name: sum(d[name] for d in details)/count if count else None
    report = {
        'method': 'BM25Okapi + jieba; title, heading and full section text',
        'corpus_documents': len(baseline.docs), 'corpus_sections': len(baseline.chunks),
        'corpus_sha256': hashlib.sha256((root/'draft/sections.jsonl').read_bytes()).hexdigest(),
        'cases_sha256': hashlib.sha256((root/'evaluation/cases.jsonl').read_bytes()).hexdigest(),
        'evaluated_case_count': count,
        'excluded_cases': [{'case_id': c['case_id'], 'type': c['type']} for c in cases if c not in eligible],
        'doc_hit_at_1': average('doc_hit_at_1'),
        'section_hit_at_3': average('section_hit_at_3'),
        'mean_section_recall_at_3': average('section_recall_at_3'),
        'mean_reciprocal_rank_at_3': average('reciprocal_rank_at_3'),
        'answer_accuracy_evaluated': False,
        'model_generation_run': False, 'vector_search_run': False,
        'limitations': ['Only 3 related documents / 27 sections.',
                       'Assistant-authored synthetic development questions; not an independent user test set.',
                       'No synonym expansion or query rewriting; no tuning using case labels.',
                       'Draft source validity unresolved; metrics measure evidence retrieval, not policy correctness.',
                       'Clarification, multi-turn, out-of-scope and conflicts excluded; no behavior scores claimed.'],
        'details': details,
    }
    target = root/'evaluation/bm25_report.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    md = ['# BM25 检索基线（开发集）', '',
          f'数据：{len(baseline.docs)} 个文档，{len(baseline.chunks)} 个章节；仅评估 {count} 个直接证据问题。', '',
          '这不是问答准确率。资料有效性尚未核实；问题为人工构造的开发题，不是独立测试集。', '',
          '| 指标 | 结果 |', '|---|---|']
    for key in ['doc_hit_at_1','section_hit_at_3','mean_section_recall_at_3','mean_reciprocal_rank_at_3']:
        md.append(f'| {key} | {report[key]:.3f} |')
    md += ['', '## 未命中任一目标章节的案例', '']
    failed = [d for d in details if not d['section_hit_at_3']]
    if not failed:
        md += ['本次没有此类案例；仍须检查目标章节不全、排序和真实用户问题。']
    for d in failed:
        md += [f'- {d["case_id"]}：{d["question"]}',
               f'  目标：{", ".join(d["target_section_ids"])}；实际：{", ".join(d["retrieved_section_ids"])}']
    md += ['', '完整逐题结果见 bm25_report.json。没有使用答案或目标章节过滤召回。', '',
           '下一轮保持题集不变，对比稠密检索、稠密＋稀疏、重排；另建真实问法的独立测试集。']
    (root/'evaluation/bm25_report.md').write_text('\n'.join(md), encoding='utf-8')
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('query', nargs='?')
    parser.add_argument('--include-drafts', action='store_true', help='explicitly inspect unverified development snapshots')
    parser.add_argument('--evaluate', action='store_true', help='run draft-only retrieval development evaluation')
    parser.add_argument('--doc-id', choices=['BJ001','BJ002','BJ003'])
    parser.add_argument('--top-k', type=int, default=3)
    args = parser.parse_args()
    if args.evaluate:
        result = evaluate()
        print(json.dumps({k: v for k,v in result.items() if k not in ('details','excluded_cases')}, ensure_ascii=False, indent=2))
        return
    if not args.query:
        parser.error('provide a query or --evaluate')
    engine = RetrievalBaseline(include_drafts=args.include_drafts)
    result = {'mode': 'draft_evidence_inspection' if args.include_drafts else 'published_only',
              'notice': '仅展示检索证据；没有调用模型生成答案。当前资料待核验。',
              'hits': engine.search(args.query, args.top_k, doc_id=args.doc_id)}
    if not engine.chunks:
        result['notice'] = '尚无已审核发布资料。开发查看请显式使用 --include-drafts。'
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
