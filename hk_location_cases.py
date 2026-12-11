"""Independent HK/Macao office provenance and cross-district gap acceptance."""
CASES=[
 dict(id='haidian_hk_initial',messages=['北京海淀首次办理港澳通行证，办公地点和时间是什么？'],status='needs_review',sections=['BJHMHD_OFFICE:office_reference'],terms=[['阜成路67号'],['08:30'],['12367']],forbidden_sections=['BJPPHD_OFFICE:office_reference'],unresolved=[]),
 dict(id='haidian_hk_renewal',messages=['北京海淀港澳通行证换发去哪办？'],status='needs_review',sections=['BJHMHD_OFFICE:office_reference'],terms=[['阜成路67号']],forbidden_sections=['BJPPHD_OFFICE:office_reference']),
 dict(id='haidian_hk_replacement_fee',messages=['北京海淀港澳通行证丢失补发，办公地点在哪、工本费多少？'],status='needs_review',sections=['BJHMHD_OFFICE:office_reference','HM003:fees'],terms=[['阜成路67号'],['60']],topic_statuses={'channels':'reference','fees':'answer'},unresolved=[]),
 dict(id='hk_district_clarification',messages=['北京港澳通行证去哪里办？','海淀'],first_slot='district',status='needs_review',sections=['BJHMHD_OFFICE:office_reference'],terms=[['阜成路67号']]),
 dict(id='hk_cross_district_gap',messages=['北京海淀港澳通行证去哪里办？','那通州呢'],status='needs_review',sections=['OUTBOUND:channels'],terms=[['缺少']],forbidden_sections=['BJHMHD_OFFICE:office_reference','BJPPTZ_OFFICE:office_reference'],unresolved=['channels']),
 dict(id='passport_stays_independent',messages=['北京海淀护照去哪里办？'],status='needs_review',sections=['BJPPHD_OFFICE:office_reference'],terms=[['阜成路67号']],forbidden_sections=['BJHMHD_OFFICE:office_reference']),
 dict(id='haidian_endorsement_unsupported',messages=['北京海淀港澳通行证旅游签注怎么办？'],status='out_of_scope',sections=[],terms=[['尚未接入']],forbidden_sections=['BJHMHD_OFFICE:office_reference']),
]
