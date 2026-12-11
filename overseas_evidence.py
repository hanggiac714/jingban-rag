"""Only explicit overseas-settled HK/Macao applicants use this reference."""
from runtime_paths import ROOT
from supplemental_evidence import load_sources

def scoped_overseas(state):
    return state.facts.get('matter','').startswith('hk_') and state.facts.get('applicant_group')=='overseas_settled'

def overseas_sources(state,include_drafts):
    if not include_drafts or not scoped_overseas(state):return []
    return [dict(source_id=s['source_id'],doc_id=s['source_id'],section_id=s['source_id']+':materials',section_kind='materials',heading=s['scope'],title=s['title'],text=s['text'],url=s['url'],page_date=s['page_date'],review_state=s['role'],snapshot_path=s['snapshot_path'],evidence_lines=s['evidence_lines'],version_id=s['snapshot_sha256'],scope=s['scope'],checked_on=s['checked_on'],production_ready=False) for s in load_sources(ROOT/'review/overseas')]
