"""Business boundaries for ordinary passports and HK/Macao permits."""
from regional_evidence import location_lookup
from overseas_evidence import scoped_overseas
DOCS={'passport_initial':'PP001','passport_renewal':'PP002','passport_replacement':'PP003',
      'hk_initial':'HM001','hk_renewal':'HM002','hk_replacement':'HM003',
      'passport_service':'PP001','hk_service':'HM001'}
NAMES={'passport_initial':'普通护照首次申请','passport_renewal':'普通护照换发','passport_replacement':'普通护照补发',
       'hk_initial':'往来港澳通行证首次或失效重新申请','hk_renewal':'往来港澳通行证换发','hk_replacement':'往来港澳通行证补发',
       'passport_service':'普通护照办理','hk_service':'往来港澳通行证办理'}

def is_outbound(matter):return matter in DOCS

def next_outbound_slot(state):
    f=state.facts;topics=set(state.topics)
    if scoped_overseas(state):return 'outbound_operation' if f['matter'].endswith('_service') else None
    if location_lookup(state):
        if not f.get('district'):return 'district'
        if topics=={'channels'}:return None
    if f['matter'].endswith('_service'):return 'outbound_operation'
    if 'procedure' in topics and not f.get('channel'):return 'channel'
    if 'processing_time' in topics and not f.get('hukou'):return 'hukou'
    if topics.intersection({'materials','overview'}):
        if 'age_under16' not in f:return 'age_under16'
        if not f.get('applicant_group'):return 'applicant_group'
    if 'validity' in topics and 'age_under16' not in f:return 'age_under16'
    return None

def section_kinds(state):
    topics=set(state.topics)
    if 'overview' in topics:topics.update({'eligibility','materials'})
    return [kind for kind in ('eligibility','materials','fees','processing_time','validity','delivery','procedure') if kind in topics]
