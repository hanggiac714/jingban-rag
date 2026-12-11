"""Four-district revision: keep original questions, update newly covered target."""
import copy
from location_cases import CASES as LEGACY
CASES=copy.deepcopy(LEGACY)
for case in CASES:
    if case['id']=='haidian_not_covered':
        case.update(id='haidian_now_covered',sections=['BJPPHD_OFFICE:office_reference'],terms=[['阜成路67号'],['法定节假日']])
CASES.extend([
 dict(id='chaoyang_office',messages=['在北京朝阳区首次申请护照，办公地点和时间是什么？'],status='needs_review',sections=['BJPPCY_OFFICE:office_reference'],terms=[['酒仙桥北路甲10号院'],['智能自助'],['不代表人工窗口']],forbidden_sections=['BJPPHD_OFFICE:office_reference']),
 dict(id='chaoyang_evening_scope',messages=['在北京朝阳区首次办护照，晚上10点人工窗口可以办理吗？'],status='needs_review',sections=['BJPPCY_OFFICE:office_reference'],terms=[['智能自助'],['不代表人工窗口']],forbidden_sections=['BJPPHD_OFFICE:office_reference']),
 dict(id='fengtai_still_missing',messages=['我在北京丰台区首次办护照，办公地点在哪里？'],status='needs_review',sections=['OUTBOUND:channels'],terms=[['缺少']],forbidden_sections=['BJPPHD_OFFICE:office_reference','BJPPCY_OFFICE:office_reference']),
])
