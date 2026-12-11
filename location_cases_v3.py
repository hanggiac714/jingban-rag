"""Citywide authored queries; expected addresses fixed separately from registry."""
OFFICES=[
 ('东城区','BJPPDC_OFFICE','珠市口东大街16-5号'),('西城区','BJPPXC_OFFICE','新壁街3号'),
 ('朝阳区','BJPPCY_OFFICE','酒仙桥北路甲10号院'),('丰台区','BJPPFT_OFFICE','南苑路7号'),
 ('石景山区','BJPPSJS_OFFICE','京原西街6号院'),('海淀区','BJPPHD_OFFICE','阜成路67号'),
 ('门头沟区','BJPPMTG_OFFICE','新桥大街45号'),('房山区','BJPPFS_OFFICE','良乡政通路16号'),
 ('通州区','BJPPTZ_OFFICE','通州卫路2号院'),('顺义区','BJPPSY_OFFICE','复兴东街3号'),
 ('昌平区','BJPPCP_OFFICE','昌崔路161号院'),('大兴区','BJPPDX_OFFICE','金星路18号院'),
 ('怀柔区','BJPPHR_OFFICE','雁栖大街53号'),('平谷区','BJPPPG_OFFICE','林荫北街13号'),
 ('密云区','BJPPMY_OFFICE','西大桥路12号'),('延庆区','BJPPYQ_OFFICE','庆园街60号')]
CASES=[dict(id='office_'+sid,messages=['我在北京'+district+'首次申请护照，办公地点和办公时间是什么？'],status='needs_review',sections=[sid+':office_reference'],terms=[[address]],forbidden_sections=[other+':office_reference' for _,other,_ in OFFICES if other!=sid]) for district,sid,address in OFFICES]
CASES.extend([
 dict(id='district_clarification',messages=['我在北京办护照，去哪里办理？','东城'],first_slot='district',status='needs_review',sections=['BJPPDC_OFFICE:office_reference'],terms=[['珠市口东大街16-5号']]),
 dict(id='dongcheng_late_service_limit',messages=['我在北京东城区首次办护照，下午16点45分延时办公时能受理申请吗？'],status='needs_review',sections=['BJPPDC_OFFICE:office_reference'],terms=[['仅提供咨询及自助取证'],['不能据此认为可受理新的护照申请']]),
 dict(id='pinggu_appointment_limit',messages=['我在北京平谷区首次办护照，周六办公时间是什么？'],status='needs_review',sections=['BJPPPG_OFFICE:office_reference'],terms=[['提前预约']]),
 dict(id='chaoyang_self_service_limit',messages=['我在北京朝阳区首次办护照，晚上10点人工窗口可以办理吗？'],status='needs_review',sections=['BJPPCY_OFFICE:office_reference'],terms=[['智能自助'],['不代表人工窗口']]),
 dict(id='website_not_office',messages=['北京首次申请护照在哪里预约？'],status='needs_review',sections=['OUTBOUND:channels'],terms=[['预约']]),
 dict(id='hk_cannot_borrow_passport',messages=['北京怀柔区首次申请港澳通行证，办公地点在哪里？'],status='needs_review',sections=['OUTBOUND:channels'],terms=[['缺少']],forbidden_sections=['BJPPHR_OFFICE:office_reference']),
 dict(id='other_city',messages=['在上海首次申请护照，办公地址在哪里？'],status='out_of_scope',sections=[],terms=[['北京']]),
])
