"""Keep advance-application questions distinct from document production time."""
import re
from runtime_paths import ROOT
from supplemental_evidence import load_sources


def asks_renewal_window(message,known_matter=None):
    if not ('身份证' in message or known_matter=='id_renewal'):return False
    if not (known_matter=='id_renewal' or re.search(r'换领|换证|到期|期满',message)):return False
    if '提前预约' in message:return False
    variable=re.search(r'(?:提前|到期前|期满前).{0,6}(?:多久|多长时间|几(?:天|日|个月)|多少(?:天|日|个月))',message)
    fixed=re.search(r'(?:提前|到期前|期满前).{0,6}(?:[一二三四五六七八九十\d]+个月|半年)',message)
    asks_permission=re.search(r'能否|能不能|可否|可不可以|可以.{0,5}(?:换|办理|申请)|(?:换领|换证).{0,4}吗|能.{0,3}(?:换领|换证|办理|申请)',message)
    return bool(variable or (fixed and asks_permission)
        or re.search(r'还(?:有|剩).{0,6}个月.{0,3}到期.{0,12}(?:能|可以|换)',message))


def prepare_renewal_window_parts(state,include_drafts,doc_id):
    if state.facts.get('matter')!='id_renewal' or not asks_renewal_window(state.last_question,'id_renewal'):
        return None
    result=dict(sources=[],items=[],held_topics={'eligibility'},unresolved_topics=['eligibility'],
        topic_results={'eligibility':dict(status='needs_review',source_ids=[])},review_required=True)
    if include_drafts and doc_id=='ID003' and state.facts.get('renewal_reason') in {None,'expired'}:
        refs=[s for s in load_sources(ROOT/'review/identity') if s['source_id']=='IBJWIN2024']
        if len(refs)!=1:raise ValueError('Missing reviewed application-window reference')
        s=refs[0]
        source=dict(source_id=s['source_id'],doc_id=s['source_id'],section_id=s['source_id']+':eligibility',
            section_kind='eligibility',heading=s['scope'],title=s['title'],text=s['text'],url=s['url'],
            page_date=s['page_date'],review_state=s['role'],snapshot_path=s['snapshot_path'],
            evidence_lines=s['evidence_lines'],version_id=s['snapshot_sha256'],scope=s['scope'],production_ready=False)
        result['sources']=[source];result['topic_results']['eligibility']['source_ids']=[source['source_id']]
        result['items'].append(dict(text='已收录的北京公安2024年12月16日问答，在本市户籍集中换证背景下写有以下提示（历史资料原文）：\n'+source['text']+'\n这不是本次已核实的现行受理期限。当前仍缺少能够确认北京现行提前申请期限的更新依据，不能据此判断你今天一定可以或不可以办理，也不能把其他省市的放宽说明直接套用于北京；90日不直接改写为三个自然月。',
            evidence=[dict(source_id=source['source_id'],quote=source['text'])]))
    else:
        result['items'].append(dict(text='目前没有收录足以确认本情形在北京现行提前申请期限的依据，不能据此判断今天能否受理。京籍历史提示或其他省市的放宽说明不能直接套用；这也不是申请后制证、发证所需天数。',evidence=[]))
    if 'processing_time' in state.topics:
        result['held_topics'].add('processing_time');result['unresolved_topics'].append('processing_time')
        result['topic_results']['processing_time']=dict(status='needs_review',source_ids=[])
        result['items'].append(dict(text='提前多久申请与申请后多久拿证是不同字段。本轮尚未完成对个人实际制证、发证时限的核对，不将历史提前申请提示拼成总领证承诺。',evidence=[]))
    return result
