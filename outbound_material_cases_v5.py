"""Require every minor-material statement to be a complete bound source passage."""
from outbound_material_cases_v4 import CASES as BASE_CASES
CASES=[dict(case,materials_original_only=True) if case.get('complete_source')=='NHMINOR2023' else dict(case) for case in BASE_CASES]
