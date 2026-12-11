"""Authored office-reference cases, distinct from the frozen flow suite."""
CASES=[
 dict(id='district_clarification_xicheng',messages=['我在北京办护照，去哪里办理？','西城'],first_slot='district',status='needs_review',sections=['BJPPXC_OFFICE:office_reference'],terms=[['新壁街3号'],['法定节假日']],forbidden_sections=['BJPPTZ_OFFICE:office_reference']),
 dict(id='tongzhou_office_hours',messages=['我想在北京通州区首次办护照，具体办理地点和办公时间是什么？'],status='needs_review',sections=['BJPPTZ_OFFICE:office_reference'],terms=[['通州卫路2号院'],['周六']],forbidden_sections=['BJPPXC_OFFICE:office_reference']),
 dict(id='office_and_fee_partial_explicit',messages=['我在北京西城区首次办护照，办公地址和费用呢？'],status='needs_review',sections=['BJPPXC_OFFICE:office_reference'],terms=[['新壁街3号'],['尚未作答']],forbidden_sections=['BJPPTZ_OFFICE:office_reference']),
 dict(id='haidian_not_covered',messages=['我在北京海淀区首次办护照，办公地点在哪里？'],status='needs_review',sections=['OUTBOUND:channels'],terms=[['缺少']],forbidden_sections=['BJPPXC_OFFICE:office_reference','BJPPTZ_OFFICE:office_reference']),
 dict(id='hk_cannot_borrow_passport_office',messages=['北京西城区首次申请港澳通行证，具体办公地址在哪？'],status='needs_review',sections=['OUTBOUND:channels'],terms=[['缺少']],forbidden_sections=['BJPPXC_OFFICE:office_reference','BJPPTZ_OFFICE:office_reference']),
 dict(id='appointment_is_not_office',messages=['北京首次申请护照在哪里预约？'],status='needs_review',sections=['OUTBOUND:channels'],terms=[['预约']],forbidden_sections=['BJPPXC_OFFICE:office_reference','BJPPTZ_OFFICE:office_reference']),
 dict(id='other_city_office_refusal',messages=['在上海首次申请护照，办公地址在哪里？'],status='out_of_scope',sections=[],terms=[['北京']],forbidden_sections=['BJPPXC_OFFICE:office_reference','BJPPTZ_OFFICE:office_reference']),
]
