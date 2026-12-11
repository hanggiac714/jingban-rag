"""Single-applicant boundaries, fresh selection and caregiver controls."""
CASES=[
 dict(id='original_two_residence_applicants',messages=['我在北京线下签注居住证，要办两张，一个是我姐的，地址有变化，另一个是我的，地址没变化'],status='clarify',sections=[],terms=[['一位申请人'],['其他人的条件不会沿用']],first_slot='applicant',empty_conditions=True),
 dict(id='two_passport_applicants',messages=['我和我姐姐各办一本护照，需要什么材料？'],status='clarify',sections=[],terms=[['这次查谁']],first_slot='applicant',empty_conditions=True),
 dict(id='ambiguous_both_does_not_select',messages=['两个人分别办理身份证，需要什么材料？','都要'],status='clarify',sections=[],terms=[['这次查谁']],empty_conditions=True),
 dict(id='fresh_selected_person',messages=['我和姐姐各办港澳通行证，一个14岁，一个30岁，需要什么材料？','先查我自己，在北京30岁普通内地居民首次办港澳通行证材料'],status='answer',sections=['HM001:materials'],terms=[['身份证']],first_slot='applicant',forbidden_sections=['NHMINOR2023:materials'],absent_conditions=['district']),
 dict(id='switch_minor_to_sister',messages=['北京通州14岁普通内地居民首次办港澳通行证材料是什么？','那我姐姐呢？','先查姐姐，她在北京30岁普通内地居民换发港澳通行证材料'],status='answer',sections=['HM002:materials'],terms=[['原往来港澳通行证']],forbidden_sections=['NHMINOR2023:materials','HM001:materials'],absent_conditions=['district'],empty_condition_turns=[1]),
 dict(id='existing_staff_then_multiple',messages=['北京通州30岁登记备案人员首次办港澳通行证材料是什么？','我和我姐姐各办一本护照，材料是什么？'],status='clarify',sections=[],terms=[['其他人的条件不会沿用']],empty_conditions=True),
 dict(id='parent_child_is_one_applicant',messages=['我30岁，在北京给14岁普通内地居民孩子首次办港澳通行证材料是什么？'],status='answer',sections=['HM001:materials','NHMINOR2023:materials'],terms=[['监护证明']],complete_source='NHMINOR2023',materials_original_only=True),
 dict(id='accompaniment_is_not_two_applicants',messages=['我和孩子一起去现场，在北京给14岁普通内地居民孩子首次办理港澳通行证材料是什么？'],status='answer',sections=['HM001:materials','NHMINOR2023:materials'],terms=[['陪同申请']],complete_source='NHMINOR2023',materials_original_only=True),
]
