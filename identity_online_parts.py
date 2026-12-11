"""Scoped online identity procedures, separate from offline guide fields."""
from supplemental_evidence import field_sources


def prepare_identity_online_parts(state,include_drafts,doc_id,retriever=None):
    if (retriever is not None and include_drafts and doc_id in {'ID003','ID005'}
            and state.facts.get('channel')=='offline' and 'procedure' in state.topics):
        refs=retriever.retrieve('居民身份证现场办理流程原文',doc_id,['procedure'],include_drafts=include_drafts)
        # This separate retrieval starts numbering at S1, as does the later
        # materials/fees retrieval. Give prepared flow evidence its own identity
        # before binding quotes so merged fields cannot alias another section.
        refs=[dict(source,source_id='IDOFFLINE_'+source['section_id']) for source in refs]
        return dict(sources=refs,items=[dict(text='现场办理流程原文：'+s['text'],
            evidence=[dict(source_id=s['source_id'],quote=s['text'])]) for s in refs],
            held_topics={'procedure'},unresolved_topics=[] if refs else ['procedure'],
            topic_results={'procedure':dict(status='answer' if refs else 'needs_review',source_ids=[s['source_id'] for s in refs])},
            review_required=not bool(refs))
    if state.facts.get('matter') not in {'id_renewal','id_replacement'} or state.facts.get('channel')!='online' or 'procedure' not in state.topics:
        return None
    result=dict(sources=[],items=[],held_topics={'procedure'},unresolved_topics=[],
                topic_results={},review_required=True)
    refs=field_sources(doc_id,'procedure',include_drafts,facts=state.facts)
    refs=[s for s in refs if s['source_id'] in {'IDNETDAM','IDNETLOST'}]
    result['sources']=refs
    ids=[s['source_id'] for s in refs]
    result['topic_results']['procedure']=dict(status='reference' if refs else 'needs_review',source_ids=ids)
    if refs and state.facts.get('age_under16') is True:
        result['unresolved_topics'].append('procedure')
        result['topic_results']['procedure']['status']='needs_review'
        result['items'].append(dict(text='你明确提到未满16周岁，与这份网办说明的年龄条件不符，不能套用其步骤确认可办理；这不等于其他办理渠道或业务都不能办理。',
            evidence=[dict(source_id=s['source_id'],quote=s['text'].splitlines()[0]) for s in refs]))
    elif refs:
        for source in refs:
            lines=source['text'].splitlines()
            if len(lines)!=5 or not lines[1].startswith('网上申请') or not all(lines[i].startswith(prefix) for i,prefix in [(2,'第一步'),(3,'第二步'),(4,'第三步')]):
                raise ValueError('Online identity reference structure changed; review source')
            result['items'].append(dict(text='以下仅是公安局文字说明中的网办条件与流程参考，尚未核实当前逐屏操作，不代表已确认你具备网办资格。\n'+source['text'],
                evidence=[dict(source_id=source['source_id'],quote=source['text'])]))
    else:
        result['unresolved_topics'].append('procedure')
        result['items'].append(dict(text='当前网办流程参考仅覆盖京籍损坏换领和京籍丢失补领。现有资料不足以确认你所问情形的网办步骤，不套用现场流程；这也不代表该情形目前一定不能网办。',evidence=[]))
    for topic in ('materials','processing_time','channels'):
        if topic not in state.topics:continue
        result['held_topics'].add(topic)
        if topic=='channels' and refs:
            result['topic_results'][topic]=dict(status='reference',source_ids=ids)
            continue
        result['unresolved_topics'].append(topic)
        result['topic_results'][topic]=dict(status='needs_review',source_ids=ids)
        text={'materials':'尚未收录这条线上业务的完整提交材料，不能用现场材料清单替代。',
              'processing_time':'目前未确认全程网办从提交到制证寄递的总时限。',
              'channels':'这条网办业务的实际入口仍需按对应事项核对，不能套用其他情形或现场窗口。'}[topic]
        if topic=='processing_time' and refs:text+='来源中的1个工作日仅指审核结果短信提示，不是收到证件的期限。'
        result['items'].append(dict(text=text,evidence=[dict(source_id=s['source_id'],quote=s['text']) for s in refs]))
    return result
