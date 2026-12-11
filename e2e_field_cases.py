"""Existing-style regression scenarios for a controlled dialogue-engine replay."""
CASES=[
 dict(id='identity_fee',messages=['北京户口在北京，身份证到期换领，工本费多少？'],statuses=['answer'],sections=['ID003:fees'],terms=['20']),
 dict(id='passport_material_clarification',messages=['我在北京首次办理普通护照，需要哪些材料？','成年人','普通内地居民'],statuses=['clarify','clarify','answer'],clarifications=['age_under16','applicant_group',None],sections=['PP001:materials'],terms=['身份证']),
 dict(id='minor_hk_materials',messages=['我在北京给14岁孩子首次办港澳通行证，孩子是普通内地居民，需要哪些材料？'],statuses=['answer'],sections=['HM001:materials','NHMINOR2023:materials'],terms=['监护','复印件'],forbidden_sources=['NHMIL2023','NHSTAFF2023']),
 dict(id='online_materials_flow_fee',messages=['北京居住证线上签注，需要提交哪些材料？办理流程是什么？收费吗？'],statuses=['needs_review'],sections=['BJ002:endorsement_channels','BJ002:fees','RCGENERAL2020:procedure'],unresolved=['materials','procedure'],terms=['线上提交清单','登记注册'],forbidden_sections=['BJ002:offline_materials']),
 dict(id='borrowed_material_fee',messages=['我在北京，居住证还在有效期内，新地址是借住的，地址变更需要哪些材料？工本费多少？'],statuses=['needs_review'],sections=['BJ003:eligibility','BJ003:fees'],unresolved=['materials'],terms=['寄住或借住'],forbidden_sections=['BJ003:materials']),
 dict(id='district_switch_fee',messages=['北京海淀港澳通行证丢失补发，办公地点和工本费多少？','那丰台呢'],statuses=['needs_review','needs_review'],sections=['BJHMFT_OFFICE:office_reference','HM003:fees'],terms=['南苑路7号','60'],forbidden_sources=['BJHMHD_OFFICE']),
 dict(id='missing_office_keeps_fee',messages=['北京门头沟首次办港澳通行证，办公地址和本证工本费多少？'],statuses=['needs_review'],sections=['OUTBOUND:channels','HM001:fees'],unresolved=['channels'],terms=['缺少','60']),
 dict(id='published_mode_blocks_drafts',messages=['北京户口在北京，身份证到期换领，工本费多少？'],statuses=['no_published_data'],sections=[],drafts=False)
]
