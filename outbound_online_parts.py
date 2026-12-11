"""Draft-only online references; never fill an online gap with offline fields."""
from runtime_paths import ROOT
from supplemental_evidence import load_sources
import re
from fact_context import is_asserted


def explicit_outbound_context(message, matter):
    """Repair omitted literal facts; pickup wording is not an application channel."""
    if not str(matter).startswith(('passport_', 'hk_')):
        return {}
    result={}
    local=[]
    for match in re.finditer(r'北京户籍|京籍',message):
        prefix=message[max(0,match.start()-8):match.start()]
        if is_asserted(message,match) and not re.search(r'(?:非|不是|并非|不属于|没有|没)$',prefix):local.append(match)
    nonlocal_match=re.search(r'非北京户籍|非京籍|外地户籍|不是北京户籍|不属于北京户籍',message)
    if local and not nonlocal_match:
        result['hukou']=dict(value='beijing',evidence=local[0][0])
    # Leave ambiguous/negative intents to contextual extraction. Do not infer
    # an application channel from online booking or offline collection.
    choices=[]
    for value,pattern in [('online',r'全程网上(?:办理|申请|换发|补发)|全程网办|(?:网上|线上)(?:办理|申请|换发|补发)'),
                          ('offline',r'(?:线下|现场)(?:到窗口)?(?:办理|申请|申领|换发|补发)|(?:到窗口|在(?:北京)?窗口)(?:办理|申请|申领|换发|补发|办)|只(?:问|咨询|了解)现场材料')]:
        for match in re.finditer(pattern,message):
            prefix=message[max(0,match.start()-8):match.start()]
            if is_asserted(message,match) and not re.search(r'(?:不|没|未|非|不是|不想|不要|不打算|不考虑|不再)(?:选择|通过|去|在)?$',prefix):
                choices.append((value,match[0]))
    if len({value for value,_ in choices})==1 and not re.search(r'还是|或者|或是',message):
        result['channel']=dict(value=choices[0][0],evidence=choices[0][1])
    return result


def procedure_only(message, matter):
    """Recognize an explicit process-only question, not a condition-only reply."""
    return (str(matter).startswith(('passport_','hk_'))
        and bool(re.search(r'流程是什么|流程怎么走|操作步骤|申请步骤|办理流程|办理步骤|只问流程|只看流程',message))
        and not re.search(r'概况|概览|总览|整体|全部|全面|材料|上传什么|要带|清单|费用|收费|多少钱|多久|多长时间|时限|几天|在哪|哪里|能否|可不可以|能不能|是否|资格|申请条件|办理条件|预约|入口|网址|照片要求|照片标准|有效期多长|领取方式|怎么取|如何领取',message))


def validity_update(message, matter):
    """Literal current-document statements only; never derive from operation/age."""
    if not str(matter).startswith(('passport_','hk_')):
        return None, False
    if re.search(r'身份证|居住证|驾驶证',message) and not re.search(r'护照|港澳通行证',message):
        return None, False
    if re.search(r'(?:不确定|不知道|不清楚).{0,15}(?:有效|过期|失效)',message):
        return None, True
    found=[]
    for value,pattern in [(True,r'(?:还|仍|尚)?(?:没(?:有)?|未)过期|(?:还|仍|尚)?在有效期内|尚未到期'),
                          (False,r'(?:已经|已)过期|过期了|(?:护照|通行证|证件)过期|(?:已经|已)失效|失效了')]:
        for match in re.finditer(pattern,message):
            if not is_asserted(message,match):
                continue
            if re.search(r'不是|并非|没有说|没说',message[max(0,match.start()-5):match.start()]):
                continue
            if re.match(r'[吗么?？]|[，, ]*还是',message[match.end():]):
                continue
            found.append((match.end(),dict(value=value,evidence=match[0])))
    return (max(found,key=lambda item:item[0])[1] if found else None),False


def online_parts(state, include_drafts, add, message=''):
    f = state.facts
    if (not include_drafts or f.get('channel') != 'online'
            or f.get('applicant_group') == 'overseas_settled'):
        return False
    registry = load_sources(ROOT/'review/outbound_online_v2')
    refs = {}
    for source in registry:
        sid = source['source_id']
        refs[sid] = dict(source_id=sid, doc_id=sid,
            section_id=sid+':'+source['section_kind'], section_kind=source['section_kind'],
            heading=source['scope'], title=source['title'], text=source['text'],
            url=source['url'], page_date=source['page_date'], review_state=source['role'],
            snapshot_path=source['snapshot_path'], evidence_lines=source['evidence_lines'],
            version_id=source['snapshot_sha256'], scope=source['scope'],
            checked_on=source['checked_on'], production_ready=False)
    conditions = [refs['BJNETCOND'], refs['NIANET2025']]
    # Passport expiry still routes to renewal. Do not offer upload steps when
    # the question explicitly says the document is already invalid. This is
    # fallback for legacy sessions without the newer, explicit state field.
    text=state.last_question+' '+message
    invalid_mentioned=any(not re.search(r'没|未|不|并非',text[max(0,m.start()-6):m.start()])
                          for m in re.finditer(r'过期|失效',text))
    invalid = f.get('outbound_document_valid') is False if 'outbound_document_valid' in f else invalid_mentioned
    supported = (not invalid
                 and f.get('matter') in {'passport_renewal','passport_replacement','hk_renewal','hk_replacement'}
                 and f.get('hukou') == 'beijing' and f.get('age_under16') is False
                 and f.get('applicant_group') == 'ordinary')
    caveat = ('以下仅是待核验网页的步骤、上传与领取参考，不确认你具备网办资格。还需逐项核对证件仍有效、既往指纹、换补发事由及提交时本人在境内。'
              '国家公告排除登记备案的国家工作人员和现役军人；北京页面对国家工作人员的措辞更宽，个人适用性仍需核实。')
    gap = ('当前收录范围不足以给出你这类申请人的网办材料、步骤或领取安排：参考仅用于京籍、明确年满16周岁的普通居民换补发。'
           '首次、已过期不属于所引页面的网办范围；非京籍或条件不明不能据此判定现实中一定不能网办。不能套用现场材料或现场流程。')
    topics = set(state.topics)
    overview = 'overview' in topics
    scope_shown=overview
    if overview:
        add('overview', caveat if supported else gap, conditions, True)
    for topic in ('eligibility','channels','materials','procedure','processing_time','delivery'):
        if topic not in topics and not overview:
            continue
        if topic in {'eligibility','channels'}:
            add(topic, caveat if supported else gap, conditions, True)
            scope_shown=True
        elif topic == 'materials' and supported:
            text='页面列出的上传内容为本人身份证正反面照片、符合标准的制证照片、手写签名照片；这是上传参考，不是已核实的完整材料清单。'
            add(topic, ('' if scope_shown else caveat+'\n')+text,
                conditions+[refs['BJNETUPLOAD'],refs['BJNETNOTE']], True)
            scope_shown=True
        elif topic == 'procedure' and supported:
            text='登录国家移民管理局政务服务平台，进入“证件换补发网上申请”，填写信息并上传材料；如被要求补正，按系统提示修改；审核后按通知在线缴费。当前只覆盖提交、补正和缴费步骤，不把它称为完整全程流程。港澳本证不包含有效签注，成功提交申请后原相应证件会自动失效。'
            add(topic, ('' if scope_shown else caveat+'\n')+text,
                conditions+[refs['BJNETFLOW'],refs['BJNETNOTE']], True)
            scope_shown=True
        elif topic == 'delivery' and supported:
            text=('所引北京页面说明，可邮寄至申请人指定地点，邮费到付；对申办时选择线下领取的，可以到户籍地所在区公安出入境接待大厅领取证件。'
                  '这不是可到任意区领取的承诺，也未确认提交后还能更改领取方式。缴费后的制证环节天数不等于从提交到领证或快递送达的总时限，不能保证3个工作日送到家。')
            add(topic, ('' if scope_shown else caveat+'\n')+text,
                conditions+[refs['BJNETFLOW']], True)
            scope_shown=True
        elif topic == 'processing_time':
            add(topic, '尚未核实该网办情形从提交到收到证件的总时限，不能用现场办理时限或缴费后的制证环节天数代替，也不能保证快递送达日期。', conditions, True)
        else:
            add(topic, gap, conditions, True)
    return True
