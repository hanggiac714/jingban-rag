"""Development acceptance for conditionally loaded minor-material evidence."""
CASES=[
 dict(id='minor_initial',messages=['北京，14岁普通内地居民首次申请港澳通行证，需要什么材料？'],status='answer',sections=['HM001:materials','NHMINOR2023:materials'],terms=[['复印件'],['监护证明'],['委托书'],['不可以代办'],['2019']],complete_source='NHMINOR2023'),
 dict(id='minor_renewal',messages=['北京，15岁普通内地居民换发港澳通行证，需要什么材料？'],status='answer',sections=['HM002:materials','NHMINOR2023:materials'],terms=[['原往来港澳通行证'],['复印件'],['监护证明'],['不可以代办']],complete_source='NHMINOR2023'),
 dict(id='minor_replacement',messages=['北京，14岁普通内地居民港澳通行证丢了，补发需要什么材料？'],status='answer',sections=['HM003:materials','NHMINOR2023:materials'],terms=[['监护证明'],['复印件'],['不可以代办']],complete_source='NHMINOR2023'),
 dict(id='delegated_accompaniment',messages=['在北京，14岁普通内地居民首次办港澳通行证，父母不能陪同，委托亲戚陪孩子去需要什么材料？'],status='answer',sections=['HM001:materials','NHMINOR2023:materials'],terms=[['委托书'],['陪同人'],['复印件'],['不可以代办']],complete_source='NHMINOR2023'),
 dict(id='child_absent',messages=['北京，14岁普通内地居民首次办港澳通行证，孩子本人不去，只让家长代办，材料怎么准备？'],status='answer',sections=['HM001:materials','NHMINOR2023:materials'],terms=[['不可以代办'],['陪同申请']],complete_source='NHMINOR2023'),
 dict(id='minor_materials_fee_office',messages=['北京通州，14岁普通内地居民首次办港澳通行证，材料、费用和办公地址是什么？'],status='needs_review',sections=['HM001:materials','HM001:fees','NHMINOR2023:materials','BJHMTZ_OFFICE:office_reference'],terms=[['60'],['通州卫路2号院'],['复印件'],['委托书']],complete_source='NHMINOR2023',unresolved=[]),
 dict(id='age_then_group',messages=['北京首次办港澳通行证需要什么材料？','14岁','普通内地居民'],first_slot='age_under16',status='answer',sections=['HM001:materials','NHMINOR2023:materials'],terms=[['监护证明'],['复印件']],complete_source='NHMINOR2023'),
 dict(id='sixteen_not_minor',messages=['北京，16岁普通内地居民首次申请港澳通行证需要什么材料？'],status='answer',sections=['HM001:materials'],terms=[['身份证']],forbidden_sections=['NHMINOR2023:materials']),
 dict(id='adult_not_minor',messages=['北京，30岁普通内地居民换发港澳通行证需要什么材料？'],status='answer',sections=['HM002:materials'],terms=[['原往来港澳通行证']],forbidden_sections=['NHMINOR2023:materials']),
 dict(id='fee_without_age',messages=['北京首次办港澳通行证工本费多少？'],status='answer',sections=['HM001:fees'],terms=[['60']],forbidden_sections=['NHMINOR2023:materials']),
 dict(id='passport_minor_isolated',messages=['北京，14岁普通内地居民首次申请护照需要什么材料？'],status='answer',sections=['PP001:materials'],terms=[['监护'],['陪同']],forbidden_sections=['NHMINOR2023:materials']),
 dict(id='endorsement_unsupported',messages=['北京14岁孩子港澳旅游签注材料是什么？'],status='out_of_scope',sections=[],terms=[['尚未接入']],forbidden_sections=['NHMINOR2023:materials']),
]
