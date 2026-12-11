"""Bind national-guide excerpts to limited development uses; grant no approval."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import hashlib,json,re
from catalog import atomic

def build():
    folder=ROOT/'review/outbound'
    pages={s['sid']:s for s in json.loads((folder/'acquisition.json').read_text(encoding='utf-8'))['sources']}
    specs=[
        ('NPFLOW2019','NIA_PASSPORT','procedure',[90,94,96,98,99],['PP001','PP002','PP003'],'field_support','普通护照签发：全国现场办理基本流程','2019-09-14','仅解释全国现场基本流程；不作为北京具体窗口预约、缴费及线上换补发操作指引，不确认资料现行效力。'),
        ('NHFLOW2023','NIA_HK','procedure',[152,154,163,164,166,168],['HM001','HM002','HM003'],'field_support','往来港澳通行证：全国现场办理基本流程','2023-02-09','仅取通行证本证现场基本流程与未成年人陪同条款；不引入签注代办例外或签注业务，不作为北京具体窗口和线上办理步骤。'),
        ('NPTIME2019','NIA_PASSPORT','processing_time',[103],['PP001','PP002','PP003'],'review_only','普通护照时限：国家指南版本一','2019-09-14','仅供特殊情况延长时限差异核对，不用于替代正常时限，不据此保证最长领取日期。'),
        ('NPALTTIME2019','NIA_PASSPORT_ALT','processing_time',[101],['PP001','PP002','PP003'],'review_only','普通护照时限：国家指南版本二','2019-09-14','与同名国家指南特殊情况延长时限表述不同；保留完整计时条件，不自动选新或合并天数。'),
    ]
    sources=[]
    for sid,page,kind,numbers,docs,role,title,date,scope in specs:
        p=pages[page];path=ROOT/p['snapshot_path']
        # These are explicitly labelled partial excerpts, not complete snapshots.
        rows={int(m[1]):m[2] for line in path.read_text(encoding='utf-8').splitlines() if (m:=re.match(r'^L(\d+): ?(.*)$',line))}
        text='\n'.join(rows[n].strip() for n in numbers)
        sources.append(dict(source_id=sid,title=title,url=p['url'],publisher='国家移民管理局',page_date=date,role=role,section_kind=kind,supports_docs=docs,scope=scope,checked_on='2026-10-27',snapshot_path=p['snapshot_path'],snapshot_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),acquisition_method='web_tool_line_excerpt',complete_page_snapshot=False,raw_html_available=False,evidence_lines=numbers,text=text,production_ready=False,effective_status='unverified',archive_status='unverified',validity_label=None))
    atomic(folder/'sources.json',dict(checked_on='2026-10-27',production_ready=False,sources=sources))
    print(dict(distinct_pages=3,excerpt_records=len(sources),answer_flow_records=2,comparison_only_records=2))
    return sources

if __name__=='__main__':build()
