"""Conservative review cues from extracted text, not policy judgments."""
import re

RISK_LABELS={
    'dynamic_materials_unresolved':'检测到情形选择或无材料提示，请核对动态材料；不能据此认定无需材料',
    'processing_time_scope_requires_review':'检测到办理环节限定，请区分环节时限与完整领取周期',
    'archive_marker_requires_visual_check':'检测到归档标识文字或图像属性，实际可见性与政策状态仍需核验',
    'jurisdiction_scope_requires_review':'检测到外地平台或居住证名称，请核对办理城市，不能直接套用为北京办事指南',
    'work_permit_scope_requires_review':'检测到工作居住证办理指南线索，请核对证件种类，不能直接套用为普通居住证指南',
}

# Match named services, not arbitrary city mentions or material names alone.
OTHER_LOCAL_SERVICES=('粤居码','随申办','浙里办','新服办','广东省居住证','上海市居住证','深圳经济特区居住证')
WORK_GUIDE=re.compile(r'工作居住证[^。；\n]{0,35}(?:操作手册|操作指南|办理须知|办理指南|服务指南|业务办理|业务申请|办理操作)|办理[《“]?北京市工作居住证')

def detect_risks(blocks,markup_archive=False,title=''):
    found={}
    def add(key,block=None):
        row=found.setdefault(key,dict(code=key,message=RISK_LABELS[key],evidence=[]))
        if block is not None and len(row['evidence'])<5:
            row['evidence'].append(dict(block_id=block['block_id'],location=block['location'],quote=block['text'][:180]))
    def check_scope(block):
        text=block['text']
        if any(term in text for term in OTHER_LOCAL_SERVICES):
            add('jurisdiction_scope_requires_review',block)
        if WORK_GUIDE.search(text):
            add('work_permit_scope_requires_review',block)
    if title:
        check_scope(dict(block_id=None,location=dict(metadata='title'),text=title))
    for i,block in enumerate(blocks):
        text=block['text']
        check_scope(block)
        if any(s in text for s in ('请选择情形','查看全部材料','该事项无需提交申请材料')):
            add('dynamic_materials_unresolved',block)
        nearby=' '.join(b['text'] for b in blocks[max(0,i-1):i+2])
        if any(s in text for s in ('承诺时限','承诺办结时限')) and ('环节' in nearby or '审查与决定' in nearby):
            add('processing_time_scope_requires_review',block)
        if '已归档' in text: add('archive_marker_requires_visual_check',block)
    if markup_archive:
        add('archive_marker_requires_visual_check')
        found['archive_marker_requires_visual_check']['markup_marker_detected']=True
    return list(found.values())
