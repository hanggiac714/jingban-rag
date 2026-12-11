"""Select conservative permit material excerpts; keep original source text intact."""

import hashlib

# Filtering is allowed only for a byte-for-byte known section. A source edit
# keeps the entire new wording visible until its conditions are reviewed.
_PASSPORT_MATERIALS={
    'PP001':'fecf52d8c96456a94e7e6459f7e16897478d52e9794c4821f9597b38732bb72f',
    'PP002':'b111c24f8eb17578ed6ad55ec3441f722712029b6732f1b475034137f7690295',
    'PP003':'6ae4575668e4766eabf66ed4c3ec068e63f126c6731209863b2c75b4d45c1266'}

def passport_material_excerpts(source,facts):
    text=source['text']
    known=hashlib.sha256(text.encode('utf-8')).hexdigest()==_PASSPORT_MATERIALS.get(source.get('doc_id'))
    rows=[]
    for line in text.splitlines():
        if not line.strip():continue
        if known:
            if line.startswith(('（六）','（七）')):continue
            if facts.get('age_under16') is False and line.startswith(('（五）','2.2019')):continue
            if line=='如有疑问，可拨打对外咨询监督电话010-12367。':continue
        rows.append(dict(text='北京护照材料原文：'+line,quote=line))
    return rows

def passport_validity_excerpt(source,facts):
    if source['text']!='16岁以上护照有效期为10年；16岁以下护照有效期为5年。':
        return source['text']
    if facts.get('age_under16') is True:return '16岁以下护照有效期为5年。'
    if facts.get('age_under16') is False:return '16岁以上护照有效期为10年'
    return source['text']

IDENTITY_LINE='3.交验申请人居民身份证原件，申请人未满16周岁也可交验居民户口簿，军人应交验军人身份证明。上述身份证件须留存复印件或者电子扫描图片；'
EXPIRED_REAPPLICATION='5.因证件过期再次申请办理往来港澳通行证的需携带原往来港澳通行证原件。'
MIXED_APPEARANCE='3.因相貌发生较大变化的需已在户政部门更换人口系统照片；因人口信息发生变更申请换发护照的情况，需先行前往户政部门同时变更身份证和户口簿。'

def material_excerpts(source,matter,facts):
    """Return literal substrings, never inferred eligibility or rewritten requirements.

    Only the three known Beijing HK sections get display filtering. Unknown
    wording is retained verbatim; supplementary national clauses stay complete.
    """
    national=source['source_id'] in {'NHMINOR2023','NHMIL2023','NHSTAFF2023'}
    prefix='国家指南未满16周岁条款（原文）：' if source['source_id']=='NHMINOR2023' else '国家指南人员类别条款（原文）：' if national else '北京材料原文：'
    base=source.get('doc_id') in {'HM001','HM002','HM003'}
    result=[]
    def add(quote,label=prefix):
        result.append(dict(text=label+quote,quote=quote))
    for line in source['text'].splitlines():
        if not line.strip() or line=='注：':continue
        if not base:
            add(line);continue
        if line=='内地居民单独申请往来港澳通行证需提供：' or line=='如有疑问，可拨打对外咨询监督电话010-12367。':continue
        # Scoped national sources already provide the current group's unit letter.
        if line.startswith('军人、登记备案'):continue
        if facts.get('age_under16') is False and line.startswith('2.未满16周岁'):continue
        if matter=='hk_initial' and line==EXPIRED_REAPPLICATION:continue
        if line==IDENTITY_LINE and facts.get('applicant_group') in {'ordinary','registered_staff','military'} and type(facts.get('age_under16')) is bool:
            if facts['applicant_group']=='military':
                add('军人应交验军人身份证明。')
            else:
                add('交验申请人居民身份证原件')
                if facts['age_under16']:add('申请人未满16周岁也可交验居民户口簿')
            add('上述身份证件须留存复印件或者电子扫描图片；')
            continue
        if line==MIXED_APPEARANCE:
            add(line.split('；',1)[0], '如相貌发生较大变化，原文说明：')
            continue
        if line=='1.外文资料需翻译成中文。':
            add(line,'如涉及外文资料，原文说明：');continue
        if line.startswith('5.如为境外遗失的情况'):
            add(line,'如属于境外遗失，原文说明：');continue
        add(line)
    return result
