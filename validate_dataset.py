"""Check source integrity, citation fidelity and draft publication state."""
import hashlib
import json
from pathlib import Path
from build_dataset import read_lines, clean

ROOT = Path(__file__).resolve().parent

def validate(root=ROOT):
    documents = json.loads((root / 'draft/documents.json').read_text(encoding='utf-8'))
    chunks = [json.loads(s) for s in (root / 'draft/sections.jsonl').read_text(encoding='utf-8').splitlines()]
    cases = [json.loads(s) for s in (root / 'evaluation/cases.jsonl').read_text(encoding='utf-8').splitlines()]
    errors = []
    by_id = {d['doc_id']: d for d in documents}
    section_ids = {s['section_id'] for d in documents for s in d['sections']}
    if len(by_id) != len(documents):
        errors.append('Duplicate doc IDs')
    if len({c['case_id'] for c in cases}) != len(cases):
        errors.append('Duplicate evaluation case IDs')
    blocked = []
    for d in documents:
        path = root / d['snapshot_path']
        if hashlib.sha256(path.read_bytes()).hexdigest() != d['snapshot_sha256']:
            errors.append(f'Source hash changed: {d["doc_id"]}')
        rows = read_lines(path)
        unresolved = d['effective_status'] != 'verified_current' or d['archive_status'] == 'unverified'
        if unresolved:
            blocked.append(d['doc_id'])
            if d['production_ready'] or d['review_state'] == 'published':
                errors.append(f'Unverified source published: {d["doc_id"]}')
        for s in d['sections']:
            expected = '\n'.join(clean(rows[n]) for n in s['evidence_lines'])
            if expected != s['text']:
                errors.append(f'Section does not match source: {s["section_id"]}')
            if not s['text'] or '您访问的链接即将离开' in s['text'] or '已归档' in s['text']:
                errors.append(f'Empty/chrome-contaminated section: {s["section_id"]}')
        for rule in d['material_rules']:
            ev = rule['evidence']
            expected = '\n'.join(rows[n] for n in range(ev['line_start'], ev['line_end']+1))
            if ev['source_id'] != d['doc_id'] or expected != ev['quote']:
                errors.append(f'Rule citation mismatch: {rule["rule_id"]}')
    if len({c['chunk_id'] for c in chunks}) != len(chunks):
        errors.append('Duplicate chunk IDs')
    for c in chunks:
        parent = by_id.get(c['doc_id'])
        if not parent or c['version_id'] != parent['version_id']:
            errors.append(f'Chunk provenance mismatch: {c["chunk_id"]}')
            continue
        matching = [s for s in parent['sections'] if s['kind'] == c['section_kind']]
        if len(matching) != 1 or matching[0]['text'] != c['text']:
            errors.append(f'Chunk differs from parent section: {c["chunk_id"]}')
        if not parent['production_ready'] and c['production_ready']:
            errors.append(f'Draft child published: {c["chunk_id"]}')
    for c in cases:
        if any(s not in section_ids for s in c['target_section_ids']):
            errors.append(f'Evaluation has missing evidence: {c["case_id"]}')
        if any(d not in by_id for d in c['target_doc_ids']):
            errors.append(f'Evaluation has unknown document: {c["case_id"]}')
    issues = json.loads((root / 'review_issues.json').read_text(encoding='utf-8'))
    for issue in issues:
        for ev in issue.get('evidence', []):
            rows = read_lines(root / ev['snapshot_path'])
            if ev['line_start'] > ev['line_end'] or any(n not in rows for n in range(ev['line_start'], ev['line_end']+1)):
                errors.append(f'Issue has invalid evidence: {issue["id"]}')
    registry_path = root / 'source_registry.json'
    if registry_path.exists():
        registry = json.loads(registry_path.read_text(encoding='utf-8'))
        for source in registry:
            rows = read_lines(root / source['snapshot_path'])
            spans = list(source.get('evidence', []))
            if source.get('validity_label_evidence'):
                spans.append(source['validity_label_evidence'])
            for ev in spans:
                if ev['line_start'] > ev['line_end'] or any(n not in rows for n in range(ev['line_start'], ev['line_end']+1)):
                    errors.append(f'Source registry has invalid evidence: {source["source_id"]}')
            if source.get('validity_label_observed'):
                ev = source.get('validity_label_evidence')
                if ev and source['validity_label_observed'] not in '\n'.join(rows[n] for n in range(ev['line_start'], ev['line_end']+1)):
                    errors.append(f'Validity label does not match source: {source["source_id"]}')
    retrieval_report = root / 'evaluation/bm25_report.json'
    retrieval_current = False
    if retrieval_report.exists():
        report = json.loads(retrieval_report.read_text(encoding='utf-8'))
        retrieval_current = (report.get('corpus_sha256') == hashlib.sha256((root/'draft/sections.jsonl').read_bytes()).hexdigest()
                             and report.get('cases_sha256') == hashlib.sha256((root/'evaluation/cases.jsonl').read_bytes()).hexdigest())
    return {'integrity_checks_passed': not errors, 'errors': errors,
            'document_count': len(documents), 'section_count': len(chunks),
            'material_rule_count': sum(len(d['material_rules']) for d in documents),
            'evaluation_case_count': len(cases),
            'llm_evaluation_run': False, 'retrieval_evaluation_run': retrieval_current,
            'current_guidance_release_allowed': not blocked and not errors,
            'documents_blocked_from_current_guidance': blocked}

if __name__ == '__main__':
    result = validate()
    (ROOT / 'draft/validation_report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['integrity_checks_passed'] else 1)
