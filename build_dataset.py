"""Build traceable DRAFT data from saved web-tool text, without database services.

This does not claim to download HTML or confirm policy validity. Line numbers
refer to the saved extracted-text snapshot, not to the original website DOM.
"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'draft'
HEADINGS = {
    '办理条件：': 'eligibility', '办理方式：': 'handling_method',
    '需要什么材料？': 'materials', '线下办理材料：': 'offline_materials',
    '签注方式：': 'endorsement_channels', '去哪儿办理？': 'channels',
    '多久能办好？': 'processing_time', '怎么查看电子居住证？': 'display',
    '有效期多长？': 'validity', '有效期是多长时间？': 'validity',
    '费用是多少？': 'fees', '哪里可以咨询居住证(卡)业务？': 'consultation',
    '相关提示：': 'notes',
}

def read_lines(path):
    rows = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        match = re.fullmatch(r'L(\d+): ?(.*)', line)
        if not match:
            raise ValueError(f'Invalid source line in {path.name}: {line!r}')
        number = int(match[1])
        if number in rows:
            raise ValueError('Duplicate source line')
        rows[number] = match[2]
    if sorted(rows) != list(range(max(rows) + 1)):
        raise ValueError(f'Incomplete extracted snapshot: {path.name}')
    return rows

def clean(text):
    # The source extractor emits presentation bullets ahead of the first heading.
    return re.sub(r'^(?:\s*\*)+\s*', '', text).strip()

def sections_from(rows, doc_id):
    sections = []
    current = None
    for number, raw in rows.items():
        text = clean(raw)
        if text.startswith('您访问的链接即将离开'):
            break
        if text in HEADINGS:
            current = {'section_id': f'{doc_id}:{HEADINGS[text]}',
                       'kind': HEADINGS[text], 'heading': text,
                       'heading_line': number, 'evidence_lines': []}
            sections.append(current)
        elif current is not None and text:
            current['evidence_lines'].append(number)
    for section in sections:
        section['text'] = '\n'.join(clean(rows[n]) for n in section['evidence_lines'])
    return sections

def make_evidence(doc_id, start, end, rows):
    if start > end or any(n not in rows for n in range(start, end + 1)):
        raise ValueError('Invalid evidence span')
    return {'source_id': doc_id, 'snapshot_path': f'evidence/{doc_id}.txt',
            'line_start': start, 'line_end': end,
            'quote': '\n'.join(rows[n] for n in range(start, end+1))}

# Logic labels describe selected source passages. Complex branches remain source
# text rather than a guessed executable eligibility decision.
RULES = {
    'BJ001': [
        ('identity_offline', 'identity', 'any_of', {'channel': 'offline'}, 32, 36),
        ('identity_online', 'identity', 'channel_specific', {'channel': 'online'}, 34, 36),
        ('residence_duration', 'residence_duration', 'any_of', {}, 38, 42),
        ('basis_branches', 'qualification_basis', 'source_text_only', {}, 44, 68),
        ('photo_offline', 'photo', 'required_if', {'channel': 'offline'}, 70, 72),
        ('proxy_package', 'proxy_documents', 'conditional_package', {'proxy': True}, 74, 80),
    ],
    'BJ002': [
        ('local_base', 'identity_and_permit', 'source_text_only', {'venue': 'local'}, 31, 34),
        ('unchanged_address', 'residence_proof', 'not_required_if', {'venue': 'local', 'address_changed': False}, 34, 34),
        ('changed_address', 'residence_proof', 'required_if', {'venue': 'local', 'address_changed': True}, 34, 34),
        ('proxy_package', 'proxy_documents', 'conditional_package', {'proxy': True}, 36, 42),
        ('nonlocal_case', 'venue_scope', 'source_text_only', {'venue': 'other_beijing_station'}, 44, 46),
    ],
    'BJ003': [
        ('identity', 'identity', 'any_of', {}, 27, 29),
        ('housing_branches', 'residence_proof', 'source_text_only', {}, 31, 36),
        ('proxy_package', 'proxy_documents', 'conditional_package', {'proxy': True}, 38, 44),
    ],
}

def build():
    samples = json.loads((ROOT / 'samples.json').read_text(encoding='utf-8'))
    documents, chunks = [], []
    for sample in samples[:3]:
        doc_id = sample['id']
        path = ROOT / 'evidence' / f'{doc_id}.txt'
        raw = path.read_bytes()
        rows = read_lines(path)
        sections = sections_from(rows, doc_id)
        if not sections or sections[0]['kind'] != 'eligibility':
            raise ValueError(f'Missing eligibility section: {doc_id}')
        sha = hashlib.sha256(raw).hexdigest()
        rules = [dict(rule_id=f'{doc_id}:{rule_id}', subject=subject, logic=logic,
                      when=when, evidence=make_evidence(doc_id, lo, hi, rows))
                 for rule_id, subject, logic, when, lo, hi in RULES[doc_id]]
        doc = {
            'doc_id': doc_id,
            'matter_id': f'pilot:{doc_id}',
            'official_matter_code': None,
            'title': sample['title'],
            'region': {'city': '北京市', 'district': None},
            'source_url': sample['url'],
            'page_display_date': sample['page_display_date'],
            'collected_on': sample['reviewed_on'],
            'collection_timezone': 'Asia/Shanghai',
            'source_kind': 'official_guide',
            'acquisition_method': 'web_tool_extracted_text',
            'raw_html_available': False,
            'snapshot_path': f'evidence/{doc_id}.txt',
            'snapshot_sha256': sha,
            'version_id': f'extracted-{sha[:16]}',
            'version_id_meaning': 'extracted snapshot content hash, not official policy version',
            'parser_version': 'section-parser-v1',
            'effective_status': 'unverified',
            'valid_from': None, 'valid_to': None,
            'archive_status': 'unverified',
            'archive_marker_in_extracted_text': any('已归档' in v for v in rows.values()),
            'review_state': 'draft', 'production_ready': False,
            'blockers': ['raw_html_unavailable', 'archive_visibility_unverified', 'current_applicability_unverified'],
            'sections': sections, 'material_rules': rules,
        }
        documents.append(doc)
        for section in sections:
            chunks.append({
                'chunk_id': f'{section["section_id"]}:{sha[:12]}',
                'doc_id': doc_id, 'matter_id': doc['matter_id'],
                'version_id': doc['version_id'], 'source_url': doc['source_url'],
                'title': doc['title'], 'city': '北京市',
                'section_kind': section['kind'], 'heading': section['heading'],
                # Keep whole material section so conditional context is not cut away.
                'text': section['text'],
                'evidence_lines': section['evidence_lines'],
                'review_state': 'draft', 'production_ready': False,
            })
    OUT.mkdir(exist_ok=True)
    (OUT / 'documents.json').write_text(json.dumps(documents, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'sections.jsonl').write_text(''.join(json.dumps(c, ensure_ascii=False)+'\n' for c in chunks), encoding='utf-8')
    print(f'Built {len(documents)} draft documents, {len(chunks)} sections, {sum(len(d["material_rules"]) for d in documents)} material rule annotations')
    return documents, chunks

if __name__ == '__main__':
    build()
