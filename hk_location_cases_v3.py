"""Independent HK/Macao office provenance and cross-district gap acceptance."""
CASES=[
 dict(id='haidian_hk_initial',messages=['北京海淀首次办理港澳通行证，办公地点和时间是什么？'],status='needs_review',sections=['BJHMHD_OFFICE:office_reference'],terms=[['阜成路67号'],['08:30'],['12367']],forbidden_sections=['BJPPHD_OFFICE:office_reference'],unresolved=[]),
 dict(id='haidian_hk_renewal',messages=['北京海淀港澳通行证换发去哪办？'],status='needs_review',sections=['BJHMHD_OFFICE:office_reference'],terms=[['阜成路67号']],forbidden_sections=['BJPPHD_OFFICE:office_reference']),
 dict(id='haidian_hk_replacement_fee',messages=['北京海淀港澳通行证丢失补发，办公地点在哪、工本费多少？'],status='needs_review',sections=['BJHMHD_OFFICE:office_reference','HM003:fees'],terms=[['阜成路67号'],['60']],topic_statuses={'channels':'reference','fees':'answer'},unresolved=[]),
 dict(id='hk_district_clarification',messages=['北京港澳通行证去哪里办？','海淀'],first_slot='district',status='needs_review',sections=['BJHMHD_OFFICE:office_reference'],terms=[['阜成路67号']]),
 dict(id='hk_uncollected_district_gap',messages=['北京海淀港澳通行证去哪里办？','那门头沟呢'],status='needs_review',sections=['OUTBOUND:channels'],terms=[['缺少']],forbidden_sections=['BJHMHD_OFFICE:office_reference','BJPPMTG_OFFICE:office_reference'],unresolved=['channels']),
 dict(id='passport_stays_independent',messages=['北京海淀护照去哪里办？'],status='needs_review',sections=['BJPPHD_OFFICE:office_reference'],terms=[['阜成路67号']],forbidden_sections=['BJHMHD_OFFICE:office_reference']),
 dict(id='haidian_endorsement_unsupported',messages=['北京海淀港澳通行证旅游签注怎么办？'],status='out_of_scope',sections=[],terms=[['尚未接入']],forbidden_sections=['BJHMHD_OFFICE:office_reference']),
 dict(id='chaoyang_hk_night_manual_limit',messages=['北京朝阳首次办港澳通行证，晚上十点可以去人工窗口吗？'],status='needs_review',sections=['BJHMCY_OFFICE:office_reference'],terms=[['酒仙桥北路甲10号院'],['智能自助'],['不代表人工窗口']],forbidden_sections=['BJPPCY_OFFICE:office_reference'],unresolved=[]),
 dict(id='tongzhou_hk_initial',messages=['北京通州首次办港澳通行证的办公地址和时间？'],status='needs_review',sections=['BJHMTZ_OFFICE:office_reference'],terms=[['通州卫路2号院'],['09:00'],['12367']],forbidden_sections=['BJPPTZ_OFFICE:office_reference'],unresolved=[]),
 dict(id='tongzhou_hk_replacement_fee',messages=['北京通州港澳通行证丢失补发，办公地点和本证工本费多少？'],status='needs_review',sections=['BJHMTZ_OFFICE:office_reference','HM003:fees'],terms=[['通州卫路2号院'],['60']],forbidden_sections=['BJPPTZ_OFFICE:office_reference'],unresolved=[],topic_statuses={'channels':'reference','fees':'answer'}),
 dict(id='hk_three_district_followups',messages=['北京海淀港澳通行证去哪里办？','那通州呢','那朝阳呢'],status='needs_review',sections=['BJHMCY_OFFICE:office_reference'],terms=[['酒仙桥北路甲10号院']],forbidden_sections=['BJHMHD_OFFICE:office_reference','BJHMTZ_OFFICE:office_reference','BJPPCY_OFFICE:office_reference'],turn_sections=[['BJHMHD_OFFICE:office_reference'],['BJHMTZ_OFFICE:office_reference'],['BJHMCY_OFFICE:office_reference']],unresolved=[]),
 dict(id='hk_from_gap_back_to_collected',messages=['北京门头沟港澳通行证去哪办？','那通州呢'],status='needs_review',sections=['BJHMTZ_OFFICE:office_reference'],terms=[['通州卫路2号院']],forbidden_sections=['BJPPMTG_OFFICE:office_reference','BJPPTZ_OFFICE:office_reference'],turn_sections=[['OUTBOUND:channels'],['BJHMTZ_OFFICE:office_reference']],unresolved=[]),
]

CASES += [
 dict(id='xicheng_hk_initial',messages=['北京西城首次办理港澳通行证，办公地点和办公时间是什么？'],status='needs_review',sections=['BJHMXC_OFFICE:office_reference'],terms=[['新壁街3号'],['9：00-16:30']],forbidden_sections=['BJPPXC_OFFICE:office_reference'],unresolved=[]),
 dict(id='fengtai_hk_saturday',messages=['北京丰台首次办理港澳通行证，周六办公地点和时间是什么？'],status='needs_review',sections=['BJHMFT_OFFICE:office_reference'],terms=[['南苑路7号'],['08:30'],['延时服务时间']],forbidden_sections=['BJPPFT_OFFICE:office_reference'],unresolved=[]),
 dict(id='fengtai_hk_replacement_fee',messages=['北京丰台港澳通行证丢失补发，办公地址在哪里？本证工本费多少？'],status='needs_review',sections=['BJHMFT_OFFICE:office_reference','HM003:fees'],terms=[['南苑路7号'],['60']],forbidden_sections=['BJPPFT_OFFICE:office_reference'],unresolved=[],topic_statuses={'channels':'reference','fees':'answer'}),
 dict(id='hk_new_district_followups',messages=['北京海淀港澳通行证去哪里办？','那西城呢','那丰台呢'],status='needs_review',sections=['BJHMFT_OFFICE:office_reference'],terms=[['南苑路7号']],turn_sections=[['BJHMHD_OFFICE:office_reference'],['BJHMXC_OFFICE:office_reference'],['BJHMFT_OFFICE:office_reference']],unresolved=[]),
]
