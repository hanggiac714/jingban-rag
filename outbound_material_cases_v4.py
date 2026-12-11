"""Also reject an unsupported handwritten-form constraint found in review."""
from outbound_material_cases_v3 import CASES as BASE_CASES
CASES=[dict(case,forbidden_answer_terms=[*case['forbidden_answer_terms'],'亲笔']) if 'forbidden_answer_terms' in case else dict(case) for case in BASE_CASES]
