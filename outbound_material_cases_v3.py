"""Retain v2 cases and check concrete semantic failures found in manual review."""
from outbound_material_cases_v2 import CASES as BASE_CASES
CASES=[dict(case,forbidden_answer_terms=['台胞证','台湾居民来往大陆通行证','必须由监护人本人陪同','监护人必须亲自陪同']) if case.get('complete_source')=='NHMINOR2023' else dict(case) for case in BASE_CASES]
