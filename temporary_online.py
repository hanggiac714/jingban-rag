"""Limited nonlocal temporary-ID online reference, kept apart from window guidance."""
from supplemental_evidence import field_sources
from types import SimpleNamespace

def temporary_channel_choices(state,include_drafts):
    """Describe alternative reference paths without selecting one for the user."""
    if (not include_drafts or state.facts.get('matter')!='id_temporary'
            or state.facts.get('hukou')!='non_beijing' or state.facts.get('channel')
            or 'channels' not in state.topics):return None
    # This is a lookup for an explicitly labelled alternative, not an update
    # to confirmed user facts. Materials/total time cannot cross channels.
    alternative=SimpleNamespace(facts=dict(state.facts,channel='online'),
        topics=['channels']+(['fees'] if 'fees' in state.topics else []))
    result=online_temporary_guidance(alternative,include_drafts)
    window=next((s for s in field_sources('nonlocal_id_temporary','procedure',True)
        if s['source_id']=='IXTEMP2023'),None)
    if window is None:raise ValueError('Missing temporary-ID window comparison reference')
    result['sources'].append(dict(window,citation_number=len(result['sources'])+1))
    result['evidence_items'].append(dict(text='另一条是已收录的窗口办理参考（2023年开通信息，当前窗口安排仍需核对）：\n'+window['text']+
        '\n窗口参考和上面的电脑端网办参考各有条件，不代表已替你选择渠道或确认个人可受理。',
        evidence=[dict(source_id=window['source_id'],quote=window['text'])]))
    result['field_coverage']['channels']='channel_comparison_reference'
    additional=set(state.topics)-{'channels','fees'}
    if additional:
        result['unresolved_topics']=list(dict.fromkeys(result['unresolved_topics']+sorted(additional)))
        result['field_coverage'].update({topic:'needs_channel_specific_evidence' for topic in additional})
        result['evidence_items'].append(dict(text='你还询问了渠道以外的内容。请先明确想继续看网上还是窗口办理；材料、流程和总时限不能在两条路径之间直接拼接。',evidence=[]))
    by_id={s['source_id']:s['citation_number'] for s in result['sources']}
    result['answer']='根据目前收录的待核验资料，以下分别为渠道参考，尚未替你选择：\n'+'\n'.join(
        '- '+item['text']+''.join(f' [{by_id[ref["source_id"]]}]' for ref in item['evidence']) for item in result['evidence_items'])
    return result

def online_temporary_guidance(state,include_drafts):
    facts=state.facts;topics=set(state.topics)
    if (not include_drafts or facts.get('matter')!='id_temporary'
            or facts.get('hukou')!='non_beijing' or facts.get('channel')!='online'):
        return None
    if not topics.intersection({'procedure','channels','eligibility','materials','processing_time','overview'}):return None
    if 'overview' in topics:topics=(topics-{'overview'})|{'procedure','materials','fees','processing_time'}
    refs=[s for s in field_sources('nonlocal_id_temporary','procedure',True,facts=facts) if s['source_id']=='IDNETTEMP']
    if len(refs)!=1:raise ValueError('Missing scoped online temporary-ID reference')
    reference=refs[0];text=reference['text']
    condition_line=next((l for l in text.splitlines() if l.startswith('申请领取临时居民身份证：')),None)
    if not condition_line or '；非本市户籍居民，' not in condition_line:raise ValueError('Temporary-ID condition scope changed')
    conditions='非本市户籍居民，'+condition_line.split('；非本市户籍居民，',1)[1]
    steps='\n'.join(l for l in text.splitlines() if l.startswith(('第一步：','第二步：','第三步：')))
    if len(steps.splitlines())!=3 or steps not in text or conditions not in text:raise ValueError('Temporary-ID procedure evidence changed')
    sources=[];items=[];unresolved=[];coverage={}
    def add(topic,message,source,quote,missing=False):
        existing=next((s for s in sources if s['source_id']==source['source_id']),None)
        if existing is None:
            existing=dict(source,citation_number=len(sources)+1);sources.append(existing)
        items.append(dict(text=message,evidence=[dict(source_id=existing['source_id'],quote=quote)]))
        coverage[topic]='needs_review' if missing else 'scoped_reference'
        if missing:unresolved.append(topic)
    mismatched=facts.get('age_under16') is True or facts.get('formal_id_pending') is False
    if topics.intersection({'procedure','channels','eligibility'}):
        add('eligibility','网办条件仅供对照：'+conditions+' 这些条件尚未逐项核实，不代表已确认个人可受理。',reference,conditions)
    if 'procedure' in topics:
        if mismatched:
            add('procedure','你已说明的年龄或正式证办理状态与这份网办说明的前置条件不符；暂不提供可照办的步骤，请先核对正式证受理与签发状态。',reference,conditions,True)
        else:
            add('procedure','仅在上述来源条件成立时的电脑端网办步骤参考；完整材料和当前界面仍待核验：\n'+steps,reference,steps)
    if 'channels' in topics:
        add('channels','来源说明的入口是电脑终端北京市政务服务网，搜索身份证并选择对应临时居民身份证事项；不把缴费扫码理解为手机全程办理或所有人均可网办。',reference,steps.splitlines()[0],mismatched)
    if 'materials' in topics:
        add('materials','尚未收录这条临时居民身份证网办业务的完整上传材料，不能用窗口领取凭证或正式证补领材料冒充线上清单。',reference,conditions,True)
    if 'processing_time' in topics:
        add('processing_time','尚未核实这条网办业务从提交到制证寄递的总时限。来源的1个工作日仅指审核结果短信提示，不是收到临时证的期限；不套用其他窗口计时。',reference,steps.splitlines()[0],True)
    if 'fees' in topics:
        fee=next(iter(field_sources('nonlocal_id_temporary','fees',True)),None)
        if not fee or '10元' not in fee['text']:raise ValueError('Temporary-ID fee reference changed')
        add('fees','收录价格依据中的临时居民身份证工本费为每证10元；不涵盖邮费等其他服务费用，邮费到付不等于工本费。',fee,fee['text'])
    for topic in topics-{'procedure','channels','eligibility','materials','processing_time','fees'}:
        unresolved.append(topic);coverage[topic]='missing'
    if any(v=='missing' for v in coverage.values()):
        items.append(dict(text='本次另问的字段尚缺对应依据。',evidence=[]))
    by_id={s['source_id']:s['citation_number'] for s in sources}
    answer='根据目前收录的待核验资料：\n'+'\n'.join('- '+i['text']+''.join(f' [{by_id[r["source_id"]]}]' for r in i['evidence']) for i in items)
    return dict(status='needs_review',answer=answer,sources=sources,evidence_items=items,
        unresolved_topics=list(dict.fromkeys(unresolved)),field_coverage=coverage)
