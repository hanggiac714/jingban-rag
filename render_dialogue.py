"""Render saved dialogue evidence offline; never replay chat or import requests."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,html,json,os
from pathlib import Path
from urllib.parse import quote
from evaluate_dialogue import check_report
from semantic_review import check as check_review

def render(home,output,review=None):
    code,structural=check_report(home)
    if code==3:raise ValueError('原报告无效或不完整，不能生成验收阅读页')
    review=review or home/'semantic_review_checklist.json'
    review_code,semantic=check_review(home,review)
    report=json.loads((home/'report.json').read_text(encoding='utf-8'))
    esc=lambda value:html.escape(str(value),quote=True)
    def link(path,label):
        relative=Path(os.path.relpath(path,output.parent)).as_posix()
        return '<a href="'+esc(quote(relative,safe='/'))+'">'+esc(label)+'</a>'
    structure_label='结构检查通过' if code==0 else '结构检查未通过'
    review_label=('复核记录完整且通过' if review_code==0 else
        '复核记录无效或与回答版本不符' if review_code==3 else
        '尚未提供复核清单' if semantic.get('status')=='review_missing' else '语义复核待完成或未通过')
    review_rows={}
    if review_code!=3 and review.exists():
        value=json.loads(review.read_text(encoding='utf-8'))
        review_rows={(r['case_id'],r['turn']):r for r in value['items']}
    blocks=[]
    for case in report['records']:
        turns=[]
        for index,turn in enumerate(case['turns'],1):
            response=turn.get('response',{})
            sources=''.join('<details><summary>'+esc(s.get('section_id','未知章节'))+'</summary><p>'+esc(s.get('title',''))+'</p><p>版本：'+esc(s.get('version_id','未提供'))+'</p><p>来源：'+esc(s.get('url','未提供'))+' · 页面日期：'+esc(s.get('page_date','未提供'))+'</p><p>范围：'+esc(s.get('scope','以本轮回答和原文条件为准'))+'</p><pre>'+esc(s.get('text',''))+'</pre></details>' for s in response.get('sources',[]))
            row=review_rows.get((case['id'],index))
            if row and row['status']=='reviewed':
                passed=row['claim_support'] and row['critical_facts'] and not row['severe_errors']
                note='<p><b>复核记录：'+('通过' if passed else '未通过')+'</b> · '+esc(row['reviewer'])+'（自报关系：'+esc(row['reviewer_relationship'])+'）</p><pre>'+esc(row['notes'])+'</pre>'
            else:
                note='<p>本轮语义复核：'+('清单无效，不能使用' if review_code==3 else '待复核' if response else '无成功回答可复核')+'</p>'
            state=response.get('status',turn.get('error','未完成'))
            turns.append('<article><h3>第'+str(index)+'轮 · '+esc(state)+'</h3><b>提问</b><pre>'+esc(turn['payload']['message'])+'</pre><b>实际回答</b><pre>'+esc(response.get('answer','请求失败或未完成，没有成功回答'))+'</pre>'+note+sources+'</article>')
        blocks.append('<section><h2>'+esc(case['id'])+'</h2>'+''.join(turns)+'</section>')
    summary=structural['summary']
    page='''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>京办 · 已保存问答验收阅读页</title><style>
body{font:16px/1.7 system-ui,sans-serif;max-width:960px;margin:32px auto;padding:0 20px;background:#f4f6fa;color:#18243a}header,section{background:white;border:1px solid #dce2eb;border-radius:12px;padding:22px;margin:20px 0}article{border-top:1px solid #dce2eb;padding:16px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}details{padding:8px;background:#f4f6fa;margin:8px 0}summary{cursor:pointer}a{color:#2456a6}.status{font-weight:600}</style></head><body>
<header><h1>京办 · 已保存问答验收阅读页</h1><p>离线展示已保存的开发题结果，不会重新提问、导入资料或调用模型。不证明当前服务状态、政策现行性或独立准确率。</p>'''
    page+='<p class="status">'+esc(structure_label)+' · '+esc(review_label)+'</p>'
    page+='<p>计划 '+str(structural['planned_turns'])+' 轮；成功完成 '+str(summary['completed_turns'])+' 轮；结构通过 '+str(summary['structural_passed_turns'])+' 轮；执行错误 '+str(summary['error_turns'])+' 轮；跳过 '+str(structural['skipped_turns'])+' 轮。</p>'
    page+='<p>复核门槛只检查署名判断是否完整且绑定原回答，不会自动判断内容对错或认证审阅者身份。未提供或失配的复核记录不会计为通过。</p></header>'
    page+=''.join(blocks)+'<footer>'+link(home/'report.json','原始报告')+' · '+link(home/'freeze.json','冻结清单')
    if review.exists():page+=' · '+link(review,'所选复核清单')
    page+='</footer></body></html>'
    with output.open('x',encoding='utf-8') as handle:handle.write(page)
    return dict(output=str(output),structural_exit_code=code,review_exit_code=review_code,
                model_calls=0,database_writes=0,independent_evaluation=False)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True,help='新HTML文件，父目录须存在；不覆盖旧文件')
    parser.add_argument('--review',type=Path)
    args=parser.parse_args(argv)
    try:result=render(args.home.resolve(),args.output.resolve(),args.review.resolve() if args.review else None)
    except (OSError,ValueError,KeyError,TypeError):
        print(json.dumps(dict(exit_code=3,error='cannot_render_invalid_report_or_overwrite_file')));return 3
    print(json.dumps(dict(exit_code=0,**result),ensure_ascii=False));return 0

if __name__=='__main__':raise SystemExit(main())
