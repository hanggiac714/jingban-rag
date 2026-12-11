"""Add contextual applicant-age cases after the initial 12-case development run."""
from outbound_material_cases import CASES as BASE_CASES
CASES=[*BASE_CASES,
 dict(id='parent_and_child_ages',messages=['我30岁，在北京给14岁普通内地居民孩子首次办港澳通行证，材料有哪些？'],status='answer',sections=['HM001:materials','NHMINOR2023:materials'],terms=[['监护证明'],['复印件'],['不可以代办']],complete_source='NHMINOR2023'),
 dict(id='correct_minor_to_sixteen',messages=['北京，14岁普通内地居民首次办港澳通行证材料是什么？','刚才年龄说错了，北京港澳通行证申请人不是14岁，是16岁，普通内地居民首次申请，材料是什么？'],status='answer',sections=['HM001:materials'],terms=[['身份证']],forbidden_sections=['NHMINOR2023:materials'],turn_sections=[['HM001:materials','NHMINOR2023:materials'],['HM001:materials']]),
]
