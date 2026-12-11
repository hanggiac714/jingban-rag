"""One entry point for local serving, checks, clients and development evaluation."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse
import importlib.metadata
import json
import subprocess
import sys
from settings import SETTINGS

def doctor(live=False):
    checks=[]
    for name,path in [('路径配置',SETTINGS.settings_path or ROOT/'config/project.ini'),
                      ('推荐Python',SETTINGS.python_executable),
                      ('BGE-M3',SETTINGS.models_dir/'bge-m3')]:
        checks.append(dict(name=name,ok=path.exists(),path=str(path)))
    checks.append(dict(name='重排模型（离线实验可选）',ok=True,available=(SETTINGS.models_dir/'bge-reranker-v2-m3').exists(),required=False))
    for package in ['fastapi','pymilvus','FlagEmbedding','openai','rank-bm25','PyMySQL','pypdf','python-docx','beautifulsoup4','requests']:
        try:
            version=importlib.metadata.version(package)
            checks.append(dict(name=package,ok=True,version=version))
        except importlib.metadata.PackageNotFoundError:
            checks.append(dict(name=package,ok=False))
    try:
        from llm_client import JSONModelClient
        model=JSONModelClient()
        checks.append(dict(name='生成模型配置可读取',ok=True,model=model.model))
        model.client.close()
    except Exception as exc:
        checks.append(dict(name='生成模型配置可读取',ok=False,error_type=type(exc).__name__))
    try:
        from live_retriever import LiveRetriever
        retriever=LiveRetriever()
        checks.append(dict(name='资料与索引版本',ok=True,collection=retriever.collection,
                           documents=len(retriever.documents),sections=len(retriever.chunks)))
        if live:
            retriever.check_ready()
            checks.append(dict(name='Milvus实际连接',ok=True))
            retriever.client.close()
    except Exception as exc:
        checks.append(dict(name='Milvus实际连接' if live else '资料与索引版本',ok=False,error_type=type(exc).__name__))
    if live and SETTINGS.session_backend=='mysql':
        try:
            from mysql_store import MySQLRepository
            repository=MySQLRepository()
            repository.check_ready()
            checks.append(dict(name='MySQL持久化',ok=True,database=repository.database))
        except Exception as exc:
            checks.append(dict(name='MySQL持久化',ok=False,error_type=type(exc).__name__))
    report=dict(python=sys.executable,checks=checks,all_passed=all(row['ok'] for row in checks),
                live_milvus_checked=live,generation_model_called=False,
                temporary_directory=str(ROOT/'run/tmp'),port=SETTINGS.port)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report['all_passed'] else 2

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    serve=commands.add_parser('serve',help='启动本机聊天网页和API')
    serve.add_argument('--port',type=int,default=SETTINGS.port)
    serve.add_argument('--include-drafts',action='store_true')
    check=commands.add_parser('doctor',help='只读检查配置、依赖、资料版本；不输出密钥')
    check.add_argument('--live',action='store_true',help='额外探测Milvus及已配置的MySQL连接，不调用生成模型')
    commands.add_parser('test',help='离线回归，不调用真实模型')
    commands.add_parser('migrate',help='初始化独立MySQL命名空间并登记当前资料版本')
    commands.add_parser('verify-storage',help='在隔离测试数据库验证持久化，不调用真实模型')
    catalog=commands.add_parser('catalog',help='候选导入、差异、人工审核及发布包管理')
    catalog.add_argument('catalog_args',nargs=argparse.REMAINDER)
    chat=commands.add_parser('chat',help='启动终端客户端')
    chat.add_argument('--port',type=int,default=SETTINGS.port)
    verify=commands.add_parser('verify',help='对运行中的API做真实开发场景验收，会调用模型')
    verify.add_argument('--suite',choices=['identity','expanded','temporary'],default='identity')
    verify.add_argument('--port',type=int,default=SETTINGS.port)
    evaluate=commands.add_parser('evaluate',help='10份指南的检索对比，不调用生成模型')
    evaluate.add_argument('--bm25-only',action='store_true')
    dialogue_eval=commands.add_parser('evaluate-dialogue',help='冻结、运行或离线判定全链路开发评估；run会调用真实生成模型')
    dialogue_eval.add_argument('action',choices=['freeze','run','check'])
    dialogue_eval.add_argument('--home',required=True,help='指定独立版本目录；禁止覆盖已运行的版本')
    dialogue_eval.add_argument('--port',type=int,default=SETTINGS.port)
    review_eval=commands.add_parser('review-dialogue',help='准备或校验离线语义复核清单，不自动裁判、不调用模型')
    review_eval.add_argument('action',choices=['prepare','check'])
    review_eval.add_argument('--home',required=True)
    review_eval.add_argument('--review')
    render_eval=commands.add_parser('render-dialogue',help='从保存记录生成新的离线问答阅读页，不调用模型或重放导入')
    render_eval.add_argument('--home',required=True)
    render_eval.add_argument('--output',required=True)
    render_eval.add_argument('--review')
    evidence=commands.add_parser('evidence-audit',help='本地资料完整性和范围变更巡检；不联网、不批准资料')
    evidence.add_argument('action',choices=['snapshot','check'])
    evidence.add_argument('--baseline',required=True)
    evidence.add_argument('--output')
    inventory=commands.add_parser('refresh-inventory',help='校验本地资料并更新当前覆盖/缺口报告；不联网、不批准资料')
    inventory.add_argument('--output',required=True,help='项目内尚不存在的留档目录')
    recovery=commands.add_parser('index-recovery',help='检查旧索引并生成回退计划；apply仅在停止本地API后显式切换指针')
    recovery.add_argument('recovery_args',nargs=argparse.REMAINDER)
    args=parser.parse_args()
    if args.command=='doctor':
        return doctor(args.live)
    if args.command=='migrate':
        from mysql_store import initialize_project_storage
        initialize_project_storage()
        return 0
    if args.command=='catalog':
        from catalog import main as catalog_main
        catalog_main(args.catalog_args)
        return 0
    forwarded=[]
    if args.command=='serve':
        script='server.py'
        forwarded=['--port',str(args.port)]+(['--include-drafts'] if args.include_drafts else [])
    elif args.command=='chat':
        script='chat_cli.py'; forwarded=['--url',f'http://127.0.0.1:{args.port}']
    elif args.command=='verify':
        script='check_scenarios.py'; forwarded=['--suite',args.suite,'--url',f'http://127.0.0.1:{args.port}']
    elif args.command=='evaluate':
        script='evaluate_expanded.py'; forwarded=['--bm25-only'] if args.bm25_only else []
    elif args.command=='evaluate-dialogue':
        script='evaluate_dialogue.py';forwarded=[args.action,'--home',args.home,'--url',f'http://127.0.0.1:{args.port}']
    elif args.command=='review-dialogue':
        script='semantic_review.py';forwarded=[args.action,'--home',args.home]+(['--review',args.review] if args.review else [])
    elif args.command=='render-dialogue':
        script='render_dialogue.py';forwarded=['--home',args.home,'--output',args.output]+(['--review',args.review] if args.review else [])
    elif args.command=='evidence-audit':
        script='evidence_audit.py';forwarded=[args.action,'--baseline',args.baseline]+(['--output',args.output] if args.output else [])
    elif args.command=='refresh-inventory':
        script='refresh_inventory.py';forwarded=['--output',args.output]
    elif args.command=='index-recovery':
        script='index_recovery.py';forwarded=args.recovery_args
    elif args.command=='verify-storage':
        script='verify_mysql.py'
    else:
        script='run_tests.py'
    return subprocess.call([sys.executable,'-X','utf8',str(ROOT/script),*forwarded],cwd=ROOT)

if __name__=='__main__':
    raise SystemExit(main())
