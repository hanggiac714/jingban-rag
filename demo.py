"""Run a fixed, previously seen development demonstration; calls the live model.

Creates chat sessions and an unapproved import candidate. Never activates indexes.
Each run requires a new directory under evaluation/.
"""
from runtime_paths import ROOT, configure_runtime
configure_runtime()
import argparse
import html
import json
import subprocess
import sys
from pathlib import Path
import requests
from catalog import atomic, digest
from evaluate_dialogue import freeze, read_cases

SELECTED=('DIA-001','DIA-003','DIA-004')
SNAPSHOT_SHA256='53cdc8f43e460a51cff2490ad2b606e8b263670ab15f28be7dab81a3b99beb5f'
PREVIEW_BLOCKS_SHA256='43e85467f550a8b86049eab9fff7c5d3867045cbc3d87f8041a89b4d70213ac3'
EXCLUDED_BLOCKS=list(range(7))+list(range(32,37))


def render(home,receipt):
    esc=lambda value:html.escape(str(value),quote=True)
    blocks=[]
    report_path=home/'report.json'
    if report_path.exists():
        report=json.loads(report_path.read_text(encoding='utf-8'))
        for case in report['records']:
            turns=[]
            for turn in case['turns']:
                response=turn.get('response',{})
                sources=''.join('<details><summary>'+esc(s.get('section_id'))+'</summary><p>版本：'+esc(s.get('version_id'))+'</p><pre>'+esc(s.get('text',''))+'</pre></details>' for s in response.get('sources',[]))
                turns.append('<div class="turn"><b>提问</b><p>'+esc(turn['payload']['message'])+'</p><b>回答 · '+esc(response.get('status',turn.get('error','未完成')))+'</b><pre>'+esc(response.get('answer','无成功响应'))+'</pre>'+sources+'</div>')
            blocks.append('<section><h2>'+esc(case['id'])+'</h2>'+''.join(turns)+'</section>')
    maintenance=receipt.get('maintenance',{})
    blocks.append('<section><h2>资料维护演示</h2><p>重导入已有官方文本快照，展示解析与待审过程；没有采集新政策，也未发布资料。</p><pre>'+esc(json.dumps(maintenance,ensure_ascii=False,indent=2))+'</pre></section>')
    page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>京办 · 固定演示记录</title><style>
body{font:16px/1.7 system-ui,sans-serif;max-width:960px;margin:32px auto;padding:0 20px;background:#f4f6fa;color:#18243a}section{background:white;border:1px solid #dce2eb;border-radius:12px;padding:22px;margin:20px 0}.turn{border-top:1px solid #dce2eb;padding:18px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}details{padding:8px;background:#f4f6fa;margin:8px 0}summary{cursor:pointer}a{color:#2456a6}</style>
<h1>京办 · 固定演示记录</h1><p>已见开发题的演示运行，不是独立评估。展开来源可阅读本轮返回的原文与版本；结构检查通过不代表语义与政策现行性已核验。</p>'''
    page+='<p>问答结构验收退出码：'+esc(receipt.get('dialogue_exit_code','未运行'))+'；活动索引指针保持：'+esc(receipt.get('active_pointer_unchanged',False))+'</p>'
    if receipt.get('error_type'): page+='<p>演示未完成，错误类型：'+esc(receipt['error_type'])+'</p>'
    page+=''.join(blocks)+'<p><a href="report.json">问答原始报告</a> · <a href="demo_receipt.json">本次演示记录</a></p></html>'
    (home/'演示记录.html').write_text(page,encoding='utf-8')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home',type=Path,required=True,help='New directory under evaluation/; never overwrite')
    parser.add_argument('--port',type=int,default=8091)
    args=parser.parse_args(argv)
    home=args.home.resolve()
    if not home.is_relative_to((ROOT/'evaluation').resolve()) or home==(ROOT/'evaluation').resolve():
        parser.error('Demo artifacts must be in a new directory under project evaluation/')
    # Check the live service before reserving the demonstration directory.
    url=f'http://127.0.0.1:{args.port}'
    with requests.Session() as client:
        client.trust_env=False
        health=client.get(url+'/health',timeout=30);health.raise_for_status()
        if health.json().get('data_mode')!='draft': raise ValueError('Demonstration requires draft mode')
        home.mkdir(parents=True,exist_ok=False)
        pointer=ROOT/'run/active_index.json';before=digest(pointer.read_bytes())
        receipt=dict(kind='previously_seen_development_demo',independent_evaluation=False,
                     initial_health=health.json(),active_pointer_before_sha256=before,
                     driver_sha256=digest(Path(__file__).read_bytes()))
        code=3
        try:
            original=ROOT/'evaluation/dialogue_v2'
            cases={c['id']:c for c in read_cases(original)}
            cases['DIA-001']['messages'][0]='我准备在北京办理，我户口也是北京的，身份证被弄坏了得换一张，工本费按什么标准收？'
            receipt['case_adjustments']={'DIA-001':'明确办理城市；北京户籍本身不能证明在北京办理。不改历史题或把此调整当作系统效果提升。'}
            (home/'cases.jsonl').write_text(''.join(json.dumps(cases[k],ensure_ascii=False)+'\n' for k in SELECTED),encoding='utf-8')
            receipt['case_source']='evaluation/dialogue_v2/cases.jsonl'
            receipt['case_source_sha256']=digest((original/'cases.jsonl').read_bytes())
            freeze(home)
            with (home/'dialogue.log').open('w',encoding='utf-8') as log:
                result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'manage.py'),
                    'evaluate-dialogue','run','--home',str(home),'--port',str(args.port)],
                    cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            receipt['dialogue_exit_code']=result.returncode
            active=json.loads(pointer.read_text(encoding='utf-8'))
            docs=json.loads((ROOT/active['documents_path']).read_text(encoding='utf-8'))
            doc=next(d for d in docs if d['doc_id']=='ID003')
            raw=(ROOT/doc['snapshot_path']).read_bytes()
            if digest(raw)!=SNAPSHOT_SHA256:
                raise ValueError('Fixed demo snapshot changed; review exclusions before using new material')
            response=client.post(url+'/api/imports/file',params={'filename':'ID003-demo.txt'},
                data=raw,headers={'Content-Type':'application/octet-stream'},timeout=60)
            response.raise_for_status();preview=response.json();atomic(home/'import_preview.json',preview)
            if digest(json.dumps(preview['blocks'],ensure_ascii=False,sort_keys=True).encode('utf-8'))!=PREVIEW_BLOCKS_SHA256:
                raise ValueError('Parser blocks changed; review fixed exclusions first')
            atomic(home/'preview_selection.json',dict(snapshot_sha256=SNAPSHOT_SHA256,
                excluded_blocks=[b for b in preview['blocks'] if b['block_id'] in EXCLUDED_BLOCKS],
                note='仅适用于已核对的固定快照；原文件、归档标识和风险检查不因此失效。'))
            response=client.post(url+'/api/imports/'+preview['preview_id']+'/candidate',json=dict(
                doc_id=doc['doc_id'],title=doc['title'],source_url=doc['source_url'],
                page_date=doc.get('page_display_date'),confirmed=True,exclude_blocks=EXCLUDED_BLOCKS),timeout=90)
            atomic(home/'candidate_http.json',dict(status=response.status_code,response=response.json()))
            response.raise_for_status();candidate=response.json();atomic(home/'import_candidate.json',candidate)
            response=client.get(url+'/api/reviews/'+candidate['candidate_id'],timeout=60)
            response.raise_for_status();detail=response.json();atomic(home/'review_detail.json',detail)
            receipt['maintenance']=dict(snapshot_path=doc['snapshot_path'],snapshot_sha256=digest(raw),
                preview_id=preview['preview_id'],parsed_blocks=len(preview['blocks']),
                candidate_id=candidate['candidate_id'],changed_document='ID003',
                candidate_documents=len(detail['documents']),diff_entries=len(detail['diff']['changes']),
                excluded_block_ids=EXCLUDED_BLOCKS,
                release_allowed=detail['status']['release_allowed'],
                status='draft_candidate_created',review_page=url+'/reviews',
                note='差异条数含解析、位置和元数据变化，不代表政策变化；没有新政策采集或审核批准。')
            code=0 if result.returncode==0 and not detail['status']['release_allowed'] else 2
        except Exception as exc:
            receipt['error_type']=type(exc).__name__
        finally:
            receipt['active_pointer_after_sha256']=digest(pointer.read_bytes())
            receipt['active_pointer_unchanged']=before==receipt['active_pointer_after_sha256']
            if not receipt['active_pointer_unchanged']: code=3
            receipt['exit_code']=code
            atomic(home/'demo_receipt.json',receipt)
            render(home,receipt)
        print(json.dumps(dict(exit_code=code,receipt=str(home/'demo_receipt.json'),html=str(home/'演示记录.html')),ensure_ascii=False))
        return code


if __name__=='__main__': raise SystemExit(main())
