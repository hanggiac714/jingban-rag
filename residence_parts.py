"""Keep partial residence procedures separate from materials and channels."""
import re
from runtime_paths import ROOT
from supplemental_evidence import load_sources

def address_gap_reason(state):
    if state.facts.get('matter')!='address_change':return None
    topics=set(state.topics)
    if state.facts.get('permit_valid') is False and topics.intersection({'materials','overview','procedure','processing_time','eligibility','validity'}):return 'expired'
    if topics.intersection({'materials','overview'}) and state.facts.get('housing_type')=='borrowed':return 'borrowed'
    return None

def add_address_material_gap(prepared,state,refs):
    reason=address_gap_reason(state)
    if reason is None:return prepared
    # An expired permit has no established continuation path. Do not present
    # the ordinary change procedure or its time limit as that person's path.
    result=prepared if prepared is not None and reason!='expired' else dict(sources=[],items=[],held_topics=set(),unresolved_topics=[],topic_results={},review_required=True)
    blocked={'materials'} if set(state.topics).intersection({'materials','overview'}) else set()
    if reason=='expired':
        blocked.update(set(state.topics)&{'procedure','processing_time','eligibility','validity'})
        if 'overview' in state.topics:blocked.add('eligibility')
    result['held_topics'].update(blocked|{'handling_method'})
    result['unresolved_topics']=list(dict.fromkeys(result['unresolved_topics']+sorted(blocked)))
    bound=[dict(s,source_id='SCOPE_'+s['section_id']) for s in refs]
    result['sources'].extend(bound)
    for topic in blocked:result['topic_results'][topic]=dict(status='needs_review',source_ids=[s['source_id'] for s in bound])
    if 'overview' in state.topics:result['topic_results']['overview']=dict(status='needs_review',source_ids=[s['source_id'] for s in bound])
    result['review_required']=True
    if reason=='expired':
        text='收录的地址变更指南适用于居住证在有效期内的情形。你已说明居住证过期，需先核对到期后的办理路径，不能直接套用这份材料清单、流程或办理时限。下文若有费用或渠道，仅是有效证地址变更指南的一般参考，不能据此确定你过期后的实际办理事项、费用或受理资格。'
    else:
        text='现有地址变更指南没有明确列出寄住或借住情形的材料要求，暂不能提供这类住房的完整材料清单，也不能套用租房、自有住房或居住证签注的材料。其他字段仅按各自收录依据分别提供，不代表材料缺口已补齐或个人可受理。'
    result['items'].insert(0,dict(text=text,evidence=[dict(source_id=s['source_id'],quote=s['text']) for s in bound]))
    return result

def add_online_material_gap(prepared,refs,channels_requested=False,overview=False,eligibility_refs=None):
    """Hold unsupported online materials while keeping other requested fields."""
    result=prepared if prepared is not None else dict(sources=[],items=[],held_topics=set(),unresolved_topics=[],topic_results={},review_required=True)
    result['held_topics'].update({'materials','offline_materials','handling_method'})
    result['unresolved_topics']=list(dict.fromkeys(result['unresolved_topics']+['materials']))
    bound=[]
    for ref in refs:
        source=dict(ref,source_id='GAP_'+ref['section_id'])
        if not any(s['source_id']==source['source_id'] for s in result['sources']):result['sources'].append(source)
        bound.append(source)
    result['topic_results']['materials']=dict(status='needs_review',source_ids=[])
    if overview:result['topic_results']['overview']=dict(status='needs_review',source_ids=[s['source_id'] for s in bound])
    result['review_required']=True
    # A channel paragraph is not evidence of an offline material list or of
    # this application's knowledge coverage. State the coverage gap as a
    # system limitation, then cite only what the returned paragraph supports.
    result['items'].append(dict(text='线上签注材料：本系统暂不能提供完整上传材料清单，需另行核实。',evidence=[]))
    if bound:
        result['items'].append(dict(text='已收录的签注渠道参考：\n'+'\n'.join(s['text'] for s in bound),evidence=[dict(source_id=s['source_id'],quote=s['text']) for s in bound]))
    if overview:
        result['held_topics'].add('eligibility')
        scope=[dict(s,source_id='SCOPE_'+s['section_id']) for s in (eligibility_refs or [])]
        result['sources'].extend(scope)
        result['topic_results']['eligibility']=dict(status='reference' if scope else 'needs_review',source_ids=[s['source_id'] for s in scope])
        result['topic_results']['overview']['source_ids'].extend(s['source_id'] for s in scope)
        if scope:
            text='签注条件仅供对照：\n'+'\n'.join(s['text'] for s in scope)+'\n仅知道证件未过期，不能确认已达到签注时间范围或个人可受理；请按原文条件和当前官方页面核对。'
        else:
            result['unresolved_topics'].append('eligibility')
            text='当前没有取到签注条件依据，不能确认个人可受理。'
        result['items'].append(dict(text=text,evidence=[dict(source_id=s['source_id'],quote=s['text']) for s in scope]))
    if channels_requested:
        result['held_topics'].update({'channels','endorsement_channels'})
        result['topic_results']['channels']=dict(status='reference' if bound else 'needs_review',source_ids=[s['source_id'] for s in bound])
        if not bound:result['unresolved_topics'].append('channels')
        if not bound:
            result['items'].append(dict(text='当前索引未找到官方签注渠道参考。',evidence=[]))
    return result

def repair_residence_procedure_topics(result,message,matter):
    if matter not in {'initial','endorsement','address_change'}:
        return
    topics=result.get('requested_topics')
    # A full replacement question is not a closed answer to a pending slot.
    replacement=re.search(r'(?:只问|只了解|只想了解|仅问|仅了解)([^。；;!?？]*)',message)
    if isinstance(topics,list) and replacement and re.search(r'材料|清单',replacement[1]) and re.search(r'流程|步骤',replacement[1]):
        if not re.search(r'资格|条件|能否|能不能|可不可以|是否可以',replacement[1]):
            selected=['materials','procedure']
            if re.search(r'费用|收费|工本费|多少钱',replacement[1]):selected.append('fees')
            if re.search(r'时限|多少天|多久',replacement[1]):selected.append('processing_time')
            result['requested_topics']=topics=selected
            result['material_focus']='all'
    if not isinstance(topics,list) or not {'procedure','overview'}<=set(topics):
        return
    if not re.search(r'流程|步骤',message):
        return
    # A result-type question does not request personal eligibility or a full overview.
    if re.search(r'概况|概览|整体|总体|全面|全部|材料|清单|资格|条件|适用|受理|能否|能不能|可不可以|是否可以|可以.{0,6}(?:办理|签注)|(?:我|本人).{0,8}能(?:办|签注)',message):
        return
    result['requested_topics']=[topic for topic in topics if topic!='overview']


def prepare_residence_parts(state,include_drafts,doc_id):
    if 'procedure' not in state.topics:return None
    result=dict(sources=[],items=[],held_topics={'procedure'},unresolved_topics=['procedure'],topic_results={'procedure':dict(status='needs_review',source_ids=[])},review_required=True)
    if not include_drafts:return result
    refs=[s for s in load_sources(ROOT/'review/residence_flow') if doc_id in s['supports_docs'] and s['channel']==state.facts.get('channel')]
    if any(s['source_id']=='RCENTRY2026' for s in refs):
        refs=[s for s in refs if s['source_id']!='RCGENERAL2020']
    if not refs:
        result['items'].append(dict(text='目前尚未收录这项业务的完整办理流程。首次申领的步骤不能套用于签注或地址变更；办理渠道也不等于完整流程。',evidence=[]))
        return result
    for s in refs:
        source=dict(source_id=s['source_id'],doc_id=s['source_id'],section_id=s['source_id']+':procedure',section_kind='procedure',heading=s['scope'],title=s['title'],text=s['text'],url=s['url'],page_date=s['page_date'],review_state=s['role'],snapshot_path=s['snapshot_path'],evidence_lines=s['evidence_lines'],version_id=s['snapshot_sha256'],scope=s['scope'],checked_on=s['checked_on'],production_ready=False)
        result['sources'].append(source)
        result['topic_results']['procedure']['source_ids'].append(s['source_id'])
        if s['source_id']=='RCENTRY2026':
            matter='签注' if doc_id=='BJ002' else '地址变更'
            text=f'2026年官方转载的北京警方信息明确将电子居住证{matter}列入符合条件时可网办的业务。共同入口与提交步骤参考：微信搜索“北京警务”小程序并登录；依次选择“办事”“户政”；在业务列表选择拟办理的业务类型；录入个人资料并上传资料照片；提交后等待系统审核。这仅是共同入口和提交环节，尚未收录该事项完整现行逐屏流程、分情形材料、补正和领取安排，不据此判断个人资格或承诺办理日期。原文后续“下载打印”针对户籍类证明，不能套用为居住证的领取方法。'
        elif s['source_id']=='RCGENERAL2020':
            matter='签注' if doc_id=='BJ002' else '地址变更'
            text=f'以下仅为北京市公安局2020年公告中涵盖居住证{matter}业务的线上基本办理环节参考：登记注册并填报个人信息；根据实际情况选择拟办理的业务类型；上传相关材料并确认提交；由居住地公安机关线下核实，确认情况属实后在线核发电子居住证（卡）。公告中的“线下核实”是公安机关核实环节，不等于要求申请人先去窗口。公告较早，平台名称和当前页面路径仍需核对，尚未收录这项业务的完整现行手机操作步骤。不据此确定个人办理资格、线上材料清单、免材料条件或领取日期；不能套用首次申领步骤。'
        elif s['channel']=='offline':
            text='以下是2016年实施细则中的首次申领环节参考，尚未核实为当前完整流程：填写申领表并提交证件证明；材料齐全且符合要求时受理并出具回执；材料不齐或不符合要求时一次性告知补正，审核未通过时书面告知理由；审核符合条件后制发；原细则另列持回执及身份证明领取的要求。当前电子证领取方式仍需核对。受理、审核和制发的计时起点不同，不能直接合并为个人总办理时限。'
        else:
            text='京通APP申领操作参考（适用范围待核对）：搜索“居住证”，选择“居住证（卡）申领”；确认个人承诺；拍摄身份证并确认身份信息；选择居住时间证明类型；拍摄凭证并填写《暂住人口登记表》；提交后在服务内“个人中心”查看审核状态，未通过可重新提交。注意：官方页面标题写居住证，结果段却写“电子居住登记卡”，目前不能把它认定为已核实的居住证完整申领流程，也不据此承诺个人领取日期或判断网办资格。'
        result['items'].append(dict(text=text,evidence=[dict(source_id=s['source_id'],quote=s['text'])]))
    return result


def initial_online_proxy_conflict(state):
    return (state.facts.get('matter')=='initial' and state.facts.get('channel')=='online'
            and state.facts.get('proxy') is True
            and bool(set(state.topics)&{'materials','overview','procedure','channels','eligibility'}))


def prepare_initial_proxy_parts(state,include_drafts,retriever):
    """Explain a known channel conflict before collecting unrelated materials."""
    if not initial_online_proxy_conflict(state):return None
    refs=retriever.retrieve('居住证首次申领网上申请代办限制','BJ001',['handling_method'],include_drafts=include_drafts)
    clause='网上申请只接受本人持二代身份证办理，不能代办。'
    bound=[dict(s,source_id='PROXY_'+s['source_id']) for s in refs if clause in s['text']]
    blocked=set(state.topics)-{'fees'}
    if bound:
        text='你已说明希望线上代办。收录的首次申领居住证指南明确：'+clause+'这与当前选择的办理方式冲突，先核对是否改为本人线上办理，或向居住地窗口咨询线下代办要求；不能据此确认你符合线下代办条件。当前不继续套用线上材料清单或流程。'
        evidence=[dict(source_id=s['source_id'],quote=clause) for s in bound]
    else:
        text='你已说明希望线上代办，但当前没有取到能够核对这一办理方式的依据，暂不能提供对应材料清单或流程，请先通过官方渠道核对。'
        evidence=[]
    return dict(sources=bound,items=[dict(text=text,evidence=evidence)],
        held_topics=blocked|{'materials','eligibility','channels','handling_method'},
        unresolved_topics=sorted(blocked),
        topic_results={topic:dict(status='needs_review',source_ids=[s['source_id'] for s in bound]) for topic in blocked},
        review_required=True)
