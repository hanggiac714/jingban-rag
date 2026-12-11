"""Source-bound ID002 fields; preserve gaps instead of generating extra rules."""
import re
from supplemental_evidence import field_sources


def proof_acceptance_question(message):
    return bool(re.search(r'租房合同|居住证明|就业证明|就学证明|劳动合同|学生证|社保|水电费|居住证|宿舍证明|房产证|电子证明',message)
        and re.search(r'能不能|可不可以|可以|是否|行不行|算不算|认可|能否|只用|只带|够不够',message))


def repair_initial_topics(result,message,matter):
    if matter!='id_initial':return
    explicit=[]
    for topic,pattern in [
        ('materials',r'需要什么材料|带什么材料|哪些材料|准备什么材料'),
        ('procedure',r'流程|步骤'),
        ('fees',r'工本费|收费|多少钱|费用'),
        ('processing_time',r'什么时候.{0,5}(?:领取|拿到|领证)|多久.{0,6}(?:领取|拿到|领证)|(?:领取|拿到).{0,6}(?:多久|多长时间)|办理时限'),
        ('delivery',r'(?:领取|领证|拿证).{0,12}(?:需要什么|要带|带什么|凭什么|方式|怎么|如何|谁|代领)|(?:监护人|家长).{0,8}(?:代领|领取)|(?:怎么|如何).{0,5}(?:领取|领证|拿证)'),
    ]:
        if re.search(pattern,message):explicit.append(topic)
    if proof_acceptance_question(message):explicit.append('materials')
    if explicit:
        topics=list(result.get('requested_topics',[]))
        if not re.search(r'全部|全面|整体|概况|所有|从头到尾',message):topics=[t for t in topics if t!='overview']
        result['requested_topics']=list(dict.fromkeys(topics+explicit))


def prepare_nonlocal_initial_parts(state,include_drafts,doc_id,retriever,message):
    if doc_id!='ID002':return None
    requested=set(state.topics)
    if 'overview' in requested:requested.update({'eligibility','materials','channels'})
    mapping={'eligibility':'eligibility','materials':'materials','procedure':'procedure',
             'processing_time':'processing_time','channels':'locations','delivery':'delivery'}
    online=state.facts.get('channel')=='online'
    unavailable=requested&{'materials','procedure','processing_time','channels','delivery'} if online else set()
    kinds=list(dict.fromkeys(mapping[t] for t in mapping if t in requested and t not in unavailable))
    refs=retriever.retrieve('非京籍首次申领身份证已收录字段原文',doc_id,kinds,include_drafts=include_drafts) if kinds else []
    if 'fees' in requested:refs+=field_sources(doc_id,'fees',include_drafts,facts=state.facts)
    # Hold both external topic names and actual section kinds (channels→locations).
    result=dict(sources=refs,items=[],held_topics=requested|set(kinds)|{'locations'} if 'channels' in requested else requested|set(kinds),unresolved_topics=[],topic_results={},review_required=False)
    for topic in ['eligibility','materials','procedure','fees','processing_time','channels','delivery','validity']:
        if topic not in requested:continue
        if topic in unavailable:
            result['review_required']=True;result['unresolved_topics'].append(topic)
            result['topic_results'][topic]=dict(status='needs_review',source_ids=[])
            result['items'].append(dict(text='这份非京籍首次申领指南描述现场办理，当前未收录你所问线上环节的对应依据，不能用现场材料、流程或领取时限替代，也不能因此断言现实中一定不能网办。',evidence=[]))
            continue
        kind=mapping.get(topic,topic)
        selected=[s for s in refs if s['section_kind']==kind]
        result['topic_results'][topic]=dict(status='answer' if selected else 'needs_review',source_ids=[s['source_id'] for s in selected])
        if not selected:
            result['review_required']=True;result['unresolved_topics'].append(topic)
            result['items'].append(dict(text='当前非京籍首次申领资料未提供该字段，暂不能补出确定要求。',evidence=[]))
            continue
        for source in selected:
            quote=source['text']
            if topic=='materials':
                lines=quote.splitlines()
                prefix='未满16周岁' if state.facts.get('age_under16') is True else '年满16周岁' if state.facts.get('age_under16') is False else None
                if prefix:
                    matched=[line for line in lines if line.startswith(prefix)]
                    if len(matched)!=1:raise ValueError('ID002 age-specific material structure changed; review source')
                    quote=matched[0]
            text={'materials':'办理材料原文：','procedure':'现场流程原文：','delivery':'领取要求原文：',
                  'channels':'办理地点原文：','eligibility':'适用范围原文：','fees':'工本费依据原文：',
                  'processing_time':'领取时限原文：'}.get(topic,'原文：')+quote
            if topic=='processing_time':text+='\n这里从常住户口所在地公安机关审核签发通过后起算，不能改成提交申请当天起算或承诺具体到手日期。'
            if topic=='fees':text+='\n仅指首次申领工本费，不据此确认寄递等服务费也免费。'
            result['items'].append(dict(text=text,evidence=[dict(source_id=source['source_id'],quote=quote)]))
        if topic=='materials' and proof_acceptance_question(message):
            result['review_required']=True;result['unresolved_topics'].append(topic)
            result['topic_results'][topic]['status']='needs_review'
            result['items'].append(dict(text='本指南只列出合法稳定就业、就学、居住证明类别，没有列明你所问具体文件的认可条件。现有资料不足以确认单独提交该文件是否被接受，请向居住地派出所核对；不套用居住证或其他城市的材料要求。',evidence=[]))
    return result
