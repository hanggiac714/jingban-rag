"""Prepare scoped reference fields without dropping other requested topics."""
import re
from regional_evidence import location_lookup,office_sources
from supplemental_evidence import outbound_time_review_sources
from overseas_evidence import scoped_overseas,overseas_sources
from outbound_online_parts import online_parts

def prepare_parts(state,retriever,include_drafts,doc_id,message):
    result=dict(sources=[],items=[],held_topics=set(),unresolved_topics=[],topic_results={},review_required=False)
    def add(topic,text,refs,unresolved=False):
        bound=[]
        for source in refs:
            source=dict(source)
            if re.fullmatch(r'S\d+',source['source_id']):source['source_id']='REF_'+source['section_id']
            existing=next((s for s in result['sources'] if s['source_id']==source['source_id']),None)
            if existing and (existing['section_id'],existing['text'],existing.get('version_id'))!=(source['section_id'],source['text'],source.get('version_id')):raise ValueError('Reference source ID collision')
            if not existing:result['sources'].append(source)
            bound.append(source)
        result['held_topics'].add(topic);result['review_required']=True
        if unresolved:result['unresolved_topics'].append(topic)
        previous=result['topic_results'].get(topic,{})
        ids=list(dict.fromkeys(previous.get('source_ids',[])+[s['source_id'] for s in bound]))
        result['topic_results'][topic]=dict(status='needs_review' if unresolved or previous.get('status')=='needs_review' else 'reference',source_ids=ids)
        evidence=[dict(source_id=s['source_id'],quote=s['text']) for s in bound]
        item=next((item for item in result['items'] if item['text']==text),None)
        if item is None:
            result['items'].append(dict(text=text,evidence=evidence))
        else:
            for ref in evidence:
                if ref not in item['evidence']:item['evidence'].append(ref)

    f=state.facts;topics=set(state.topics)
    online_handled=online_parts(state,include_drafts,add,message)
    overseas=scoped_overseas(state)
    if overseas:
        refs=overseas_sources(state,include_drafts)
        if topics.intersection({'materials','overview'}):
            add('materials','已收录北京2026年5月通知：在京居住的华侨办理相关出入境业务，可就近选择分局出入境接待大厅，通知提到本人有效普通护照、定居国外凭证等相关材料。但“等相关材料”不是完整清单，尚未补齐本次港澳本证申请的全部材料、年龄专项和首次/换补发要求；不能直接套用普通内地居民身份证材料清单，也不能据此确认个人受理资格。短期回国不自动等于满足通知的在京居住范围。' if refs else '当前缺少这类申请人的专项材料依据，不能直接套用普通内地居民清单。',refs,True)
            if 'overview' in topics:
                result['held_topics'].update({'overview','eligibility'})
                result['unresolved_topics'].append('overview')
                result['topic_results']['overview']=dict(status='needs_review',source_ids=[s['source_id'] for s in refs])
        if 'channels' in topics:
            add('channels','北京2026年通知提供在京居住华侨就近到分局出入境接待大厅办理的参考。具体接待大厅基本信息可在“北京公安出入境”微信服务号的“预约查询”—“就近办理地点查询”核对；目前不据此确认你的具体窗口、当前营业时间或个人受理资格。' if refs else '尚缺此类申请人对应的办理渠道依据。',refs,True)
        if 'procedure' in topics:
            add('procedure','目前尚未补齐这类申请人的完整办理流程，不能直接用普通内地居民的现场步骤或网办条件代替。',refs,True)
        for topic,label in [('eligibility','个人申请资格'),('processing_time','个人办理时限'),('validity','证件有效期适用说明'),('delivery','领取方式')]:
            if topic in topics:add(topic,'当前专项通知尚未给出完整的'+label+'依据，不能仅凭普通内地居民指南推定本次情况。',refs,True)
    if not online_handled and f['matter'].startswith('passport_') and 'processing_time' in topics and re.search(r'加急|延长|最长|最晚|保证|(?:30|三十)\s*(?:天|日|个工作日)',state.last_question+' '+message):
        refs=outbound_time_review_sources(doc_id,include_drafts)
        add('processing_time','收录的两处国家护照指南对特殊情况下延长时限的表述不同，不能合并成确定的最长领取日期。加急也需要事由、材料和审批核对，不能保证个人领取时间。',refs,True)
    if 'channels' in topics and not overseas and not online_handled:
        if location_lookup(state):
            refs=office_sources(f.get('district'),f['matter'],include_drafts)
            if refs:
                permit_name='护照' if f['matter'].startswith('passport_') else '港澳通行证'
                text='以下仅是收录页面的办公信息参考，不代表已确认本次业务可在该窗口受理；请先核对官方预约与当前办公安排。\n'+'\n'.join(s['text'] for s in refs)
                if any('智能自助' in s['text'] for s in refs):text+=f'\n页面中的延时及节假日时段标注为智能自助服务，不代表人工窗口在这些时段可办理本次{permit_name}业务。'
                if any('仅提供咨询及自助取证' in s['text'] for s in refs):text+=f'\n页面明确该延时段仅提供咨询及自助取证，不能据此认为可受理新的{permit_name}申请。'
                if any('延时服务需提前预约' in s['text'] for s in refs):text+='\n页面注明延时服务需提前预约，不应按无需预约直接到场理解。'
                add('channels',text,refs)
            else:
                refs=retriever.retrieve('北京出入境官方办理地点查询','OUTBOUND',['channels'],include_drafts=include_drafts)
                add('channels','目前缺少该地区或该证件的具体窗口依据，不能提供确定的地址和营业时间。可先通过收录的官方地点查询入口核对。',refs,True)
            if re.search(r'预约|平台|网址|小程序|APP',state.last_question,re.I):
                refs=retriever.retrieve('出入境证件官方预约入口','OUTBOUND',['channels'],include_drafts=include_drafts)
                add('channels','官方预约入口供核对：\n'+'\n'.join(s['text'] for s in refs) if refs else '当前缺少对应官方预约入口资料。',refs,not bool(refs))
        else:
            refs=retriever.retrieve('出入境证件官方预约办理渠道','OUTBOUND',['channels','online_conditions'],include_drafts=include_drafts)
            add('channels','官方预约渠道与网上换补发不是同一件事。已收录官方预约平台和网办条件，请按证件类型、年龄、户籍、证件有效期及既往指纹记录逐项核对；目前不直接判断个人网办资格。' if refs else '当前索引尚未载入对应官方预约和网办资料。',refs,not bool(refs))
    if 'procedure' in topics and f.get('channel')=='online' and not overseas and not online_handled:
        refs=retriever.retrieve('出入境证件网上换补发条件','OUTBOUND',['channels','online_conditions'],include_drafts=include_drafts)
        add('procedure','已收录全国现场办理基本流程，但不能用它回答全程网办的操作步骤。当前只提供官方预约与网办条件供核对，尚未收录该情形完整线上流程。',refs,True)
    return result
