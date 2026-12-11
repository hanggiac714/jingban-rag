"""Topic-specific explanations of scoped nonlocal temporary-ID evidence."""
from supplemental_evidence import field_sources

def nonlocal_temporary_guidance(topics,include_drafts):
    if not include_drafts:
        return None
    requested=set(topics)
    if 'overview' in requested:
        requested.update({'procedure','materials','fees','processing_time'})
        requested.remove('overview')
    sources=[]
    items=[]
    coverage={}
    unresolved=[]

    def cite(source):
        for existing in sources:
            if existing['source_id']==source['source_id']:
                return existing['citation_number']
        sources.append(dict(source,citation_number=len(sources)+1))
        return len(sources)

    def source(kind):
        found=field_sources('nonlocal_id_temporary',kind,include_drafts)
        return found[0] if found else None

    for topic in sorted(requested):
        if topic=='fees' and (fee:=source('fees')):
            if '10元' not in fee['text']:
                raise ValueError('Temporary-ID fee evidence changed; review the explanation')
            items.append(f'北京市官方价格查询表列出的临时居民身份证工本费为每证10元；该项依据不涵盖寄递等其他服务费用。[{cite(fee)}]')
            coverage[topic]='supported_field'
        elif topic=='processing_time' and (norm:=source('processing_time')):
            if '居民身份证签发后三日内' not in norm['text']:
                raise ValueError('Temporary-ID timing anchor changed; review the explanation')
            items.append(f'公安部规范第八十七条规定，异地临时居民身份证应在居民身份证签发后三日内制作、发放；这里的计时起点是正式居民身份证签发。北京具体窗口是否有更短承诺时限，仍需核对。[{cite(norm)}]')
            coverage[topic]='normative_reference'
        elif topic in {'materials','procedure','eligibility','channels'} and (path:=source('procedure')):
            number=cite(path)
            if topic=='materials':
                items.append(f'北京“跨省通办”业务开通信息写明：预申请并经原籍审核签发、收到短信提示后，持《居民身份证领取凭证》到临时证窗口申请。[{number}]')
                if norm:=source('processing_time'):
                    items.append(f'公安部规范第八十七条另列《居民身份证异地受理登记表》作为申领依据；它与上述北京信息的材料名称不同，不能直接合并成两项都必须提交的清单。[{cite(norm)}]')
                items.append('当前完整材料清单及未成年人材料仍待核对，不能据动态页面的占位文字断言无需材料。')
                coverage[topic]='partial_conflicting_material_names'
                unresolved.append(topic)
            elif topic=='channels':
                items.append(f'已收录的北京信息介绍临时居民身份证窗口办理路径，尚未核实非京籍网上办理条件。[{number}]')
                coverage[topic]='offline_reference_only'
                unresolved.append(topic)
            else:
                items.append(f'北京2023年官方信息介绍的“跨省通办”路径：在京申领、换领、补领正式身份证期间急需用证，可向窗口预申请并登记手机号码；原籍审核签发通过并收到短信提示后，持《居民身份证领取凭证》到临时证窗口申请。[{number}]')
                coverage[topic]='service_path_reference'
        else:
            coverage[topic]='missing'
            unresolved.append(topic)
    if any(value=='missing' for value in coverage.values()):
        items.append('本次还询问了尚未取得对应依据的内容，暂不能给出完整回答。')
    return dict(status='needs_review' if unresolved else 'answer',
                answer='根据目前收录的待核验资料：\n'+'\n'.join('- '+item for item in items),
                sources=sources,unresolved_topics=unresolved,field_coverage=coverage)
