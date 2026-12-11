"""Real generation checks using saved draft evidence, independent of Milvus.

This checks the generation component only. It does not count as an end-to-end
live retrieval acceptance run or as policy correctness evaluation.
"""
import json
import re
from pathlib import Path
from dialogue import GENERATION_PROMPT,validate_items,evidence_passages
from llm_client import JSONModelClient

ROOT = Path(__file__).resolve().parent

def main():
    documents = {d['doc_id']:d for d in json.loads((ROOT/'draft/documents.json').read_text(encoding='utf-8'))}
    cases = [
        {'name':'签注地址未变化，只列适用分支','doc_id':'BJ002','kinds':['offline_materials'],
         'question':'我在北京要线下签注居住证，地址没变，本人办，需要什么材料？',
         'state':{'city':'北京市','matter':'endorsement','channel':'offline','address_changed':False,'proxy':False},
         'topics':['materials'],'forbidden':['租赁合同','房屋所有权','寄住','单位内部','代办人的'],
         'required_patterns':[r'(?:无需|不需|不需要).{0,6}住所证明']},
        {'name':'单位住房，不混入租房与代办材料','doc_id':'BJ003','kinds':['materials'],
         'question':'我在北京，居住证还有效，搬进单位宿舍，自己办理地址变更，需要哪些材料？',
         'state':{'city':'北京市','matter':'address_change','permit_valid':True,'housing_type':'unit','proxy':False},
         'topics':['materials'],'forbidden':['租赁合同','房屋所有权','代办人的'],
         'required_patterns':[r'单位.{0,12}公章',r'居住证明']},
        {'name':'费用与时限分开取证','doc_id':'BJ003','kinds':['fees','processing_time'],
         'question':'北京居住证地址变更收费多少、多久能办好？',
         'state':{'city':'北京市','matter':'address_change'},'topics':['fees','processing_time'],
         'forbidden':[],'required_patterns':[r'(?:不收|免费)',r'8个工作日']},
    ]
    model = JSONModelClient()
    records = []
    for case in cases:
        doc = documents[case['doc_id']]
        selected = [s for s in doc['sections'] if s['kind'] in case['kinds']]
        sources = [dict(source_id='S'+str(i+1),text=s['text'],title=doc['title'],heading=s['heading'],
                        passages=evidence_passages(s['text']),page_date=doc['page_display_date'],section_id=s['section_id']) for i,s in enumerate(selected)]
        output = model.complete_json(GENERATION_PROMPT,{'question':case['question'],'latest_message':case['question'],
                    'state':case['state'],'requested_topics':case['topics'],'material_focus':'all','sources':sources},max_tokens=2400)
        items = validate_items(output,sources)
        answer = '\n'.join(item['text'] for item in items)
        used = {ref['source_id'] for item in items for ref in item['evidence']}
        passed = all(re.search(pattern,answer) for pattern in case['required_patterns'])
        passed = bool(passed and not any(word in answer for word in case['forbidden']))
        if len(sources)>1:
            passed = passed and used=={s['source_id'] for s in sources}
        record = {'name':case['name'],'question':case['question'],'passed':passed,
                  'answer':answer,'items':items,'source_sections':[s['section_id'] for s in sources]}
        records.append(record)
        print(json.dumps(record,ensure_ascii=False),flush=True)
    report = {'component':'generation_with_saved_draft_evidence','real_model':model.model,
              'milvus_used':False,'all_passed':all(r['passed'] for r in records),'records':records,
              'limitations':'Three synthetic component checks; not live retrieval, policy validity or independent answer-accuracy testing.'}
    (ROOT/'evaluation/generation_component_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    raise SystemExit(0 if report['all_passed'] else 1)

if __name__=='__main__':
    main()
