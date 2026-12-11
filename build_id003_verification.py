"""Reproduce the historical 2026-10-27 research record, not a fresh web fetch.

Excerpts below were checked with web open on that date. They are deliberately
partial, not HTML snapshots or proof of dynamic page state.
"""
from catalog import ROOT,read,atomic,digest
from verification_evidence import text_identity,scope_identity

EXPECTED_DOCUMENT_TEXT_SHA256 = 'a62f3c1c99eaa911c870f8e8514ad82e40143649727d62bce7a6f7541aca685c'

def main():
    active=read(ROOT/'run/active_index.json')
    doc=next(d for d in read(ROOT/active['documents_path']) if d['doc_id']=='ID003')
    if text_identity(doc)!=EXPECTED_DOCUMENT_TEXT_SHA256: raise ValueError('Historical research cannot be rebound to changed document text')
    expected_scope=dict(region=dict(city='北京市',district=None),hukou='beijing',operation='renewal',document_type='identity_card')
    if scope_identity(doc)!=expected_scope: raise ValueError('Historical research cannot be rebound to changed scope')
    folder=ROOT/'review/verification/ID003'
    sources=[]
    rows=[
        ('CITY','京籍换领专题指南',doc['source_url'],[
            (19,'原《居民身份证》'),(44,'10个工作日'),(48,'损坏换领每证40元、其他原因换领证件每证20元。'),
            (68,'已归档')]),
        ('INDEX','身份证办理指南目录','https://www.beijing.gov.cn/fuwu/bmfw/bmzt/sfz/blzn/',[(4,'公民换领居民身份证（京籍）'),(15,'已归档')]),
        ('DAXING','大兴区换领事项页','https://banshi.beijing.gov.cn/pubtask/task/1/110115000000/997e82c1-a8dd-4451-935b-a0675b72515f.html?locationCode=110115000000',[
            (6,'北京市公安局大兴区公安分局'),(86,'承诺时限为办理流程中“审查与决定”环节的计时时限'),
            (113,'请选择情形'),(123,'该事项无需提交申请材料')]),
        ('SHIJINGSHAN','石景山区换领事项页','https://banshi.beijing.gov.cn/pubtask/task/1/110107000000/c3f0e96a-cbb9-4a8a-bf06-d4c7424d4339.html?locationCode=110107000000',[
            (6,'北京市公安局石景山区公安分局'),(86,'承诺时限为办理流程中“审查与决定”环节的计时时限'),(123,'该事项无需提交申请材料')]),
    ]
    for sid,title,url,excerpts in rows:
        path=folder/'evidence'/(sid+'.json')
        snapshot=dict(url=url,checked_on='2026-10-27',acquisition_method='web_tool_selected_text_excerpts',
            complete_page=False,raw_html_available=False,
            excerpts=[dict(source_line=line,quote=text,partial_line=True) for line,text in excerpts])
        atomic(path,snapshot)
        sources.append(dict(source_id=sid,title=title,url=url,snapshot_path=path.relative_to(ROOT).as_posix(),snapshot_sha256=digest(path.read_bytes())))
    # Search results exposed rows absent from the direct-open rendering. Preserve
    # this acquisition difference; do not invent DOM line numbers or a live click.
    indexed=[
        ('DAXING_INDEX','大兴区事项搜索索引材料线索',rows[2][2],['申领人原中华人民共和国居民身份证','监护人中华人民共和国居民身份证']),
        ('SHIJINGSHAN_INDEX','石景山区事项搜索索引减免线索',rows[3][2],['免收“二代证”工本费']),
    ]
    for sid,title,url,quotes in indexed:
        path=folder/'evidence'/(sid+'.json')
        atomic(path,dict(url=url,checked_on='2026-10-27',acquisition_method='web_search_index_excerpt',
            complete_page=False,raw_html_available=False,live_dynamic_expansion_verified=False,
            excerpts=[dict(position='search_result_excerpt_without_line_number',quote=q,partial_line=True) for q in quotes]))
        sources.append(dict(source_id=sid,title=title,url=url,snapshot_path=path.relative_to(ROOT).as_posix(),snapshot_sha256=digest(path.read_bytes())))
    findings=[
        dict(topic='材料',status='partially_crosschecked',source_ids=['CITY','DAXING','DAXING_INDEX'],
             conclusion='专题指南与区级搜索索引均出现原身份证和未成年人监护人身份证要求；直接打开的区级页面却含情形选择与无材料占位，尚未实时展开完整清单，不能推断无需材料。'),
        dict(topic='费用',status='exemptions_require_review',source_ids=['CITY','SHIJINGSHAN_INDEX'],
             conclusion='原指南仍区分损坏与其他原因的工本费；区级搜索索引另有减免线索，适用人群、凭证和当前有效性待核实，不能扩展为所有人无例外收费。其他服务费用也未完成核验。'),
        dict(topic='时限',status='scope_requires_review',source_ids=['CITY','DAXING','SHIJINGSHAN'],
             conclusion='专题指南与区级事项均含十个工作日，但区级承诺限定办理环节，不能把它当作跨来源证明整个拿证周期。'),
        dict(topic='归档状态',status='unresolved',source_ids=['CITY','INDEX'],
             conclusion='专题与目录提取结果均带归档图像文字；浏览器直接访问连接关闭，未核实实际显示。既不能判定整页失效，也不能标为未归档。'),
        dict(topic='当前适用性',status='unresolved',source_ids=['CITY','INDEX'],
             conclusion='当前目录仍链接该指南，但被收录与页面日期均不足以单独证明所有字段现行有效。'),
    ]
    atomic(folder/'audit.json',dict(doc_id='ID003',checked_on='2026-10-27',document_text_sha256=text_identity(doc),
        sources=sources,findings=findings,applicable_scope=expected_scope,review_state='needs_review',grants_approval=False,
        access_limitations=['浏览器访问官方指南返回ERR_CONNECTION_CLOSED，未绕过警告或关闭TLS校验',
                            '实际运行环境DNS返回198.18网段地址；使用既有代理只读访问两个官方地址均返回403，未修改网络设置',
                            '简洁版和打印版图标链接仅返回图片，未取得可读打印正文',
                            '搜索索引与直接打开的提取内容不同，搜索索引线索不是实时展开材料的证据',
                            '网页文字提取不等于原始HTML或动态状态证据']))
    print('Saved historical ID003 verification notes; publication remains blocked.')

if __name__=='__main__': main()
