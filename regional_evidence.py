"""Office information references kept separate from individual eligibility."""
import re
from runtime_paths import ROOT
from supplemental_evidence import load_sources

LOCATION_PATTERN=r'哪里|哪儿|去哪|地点|地址|营业|开放时间|工作时间|办公时间|延时|几点|周六|周末|哪个大厅|哪个窗口|晚上|夜间|自助'

def location_lookup(state):
    question=state.last_question
    if re.search(r'预约|网上|线上|网站|网址|平台|小程序|APP',question,re.I) and not re.search(r'大厅|窗口|办公|营业|周六|周末|几点|地点',question):return False
    return 'channels' in state.topics and bool(re.search(LOCATION_PATTERN,question))

def office_sources(district,matter,include_drafts=False):
    if not include_drafts:return []
    folder=ROOT/'review/beijing_locations' if matter.startswith('passport_') else ROOT/'review/hk_locations' if matter.startswith('hk_') else None
    if folder is None:return []
    return [dict(source_id=s['source_id'],doc_id=s['source_id'],section_id=s['source_id']+':office_reference',section_kind='office_reference',heading=s['scope'],title=s['title'],text=s['text'],url=s['url'],page_date=s['page_date'],review_state=s['role'],snapshot_path=s['snapshot_path'],evidence_lines=s['evidence_lines'],version_id=s['snapshot_sha256'],scope=s['scope'],checked_on=s['checked_on'],production_ready=False) for s in load_sources(folder) if s['district']==district]
