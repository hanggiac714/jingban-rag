"""Build manually scoped cross-check evidence from saved official-page excerpts."""
from runtime_paths import ROOT
import hashlib
import json
import re

FOLDER = ROOT/'review/identity'

def build():
    specs = [
        dict(source_id='IXNORM2021',title='户口居民身份证管理工作规范（试行）第八十七条',
             url='https://www.beijing.gov.cn/zhengce/zhengcefagui/202211/t20221116_2860246.html',
             publisher='公安部',page_date='2021-07-30',
             role='field_support',section_kind='processing_time',supports_docs=['nonlocal_id_temporary'],quote_lines=[316],
             validity_label='是',validity_evidence_line=12,effective_from='2021-10-01',
             scope='全国异地申领临时居民身份证的规范依据；自居民身份证签发后三日内制作、发放，不改成申请日起或三工作日，不代替北京窗口承诺时限。'),
        dict(source_id='ITEMPFEE',title='北京市实用价格和缴费标准查询：临时第二代居民身份证费',
             url='https://www.beijing.gov.cn/fwcj/jiage/hzfw1/65e593f911a82834a86397f6.html',
             publisher='首都之窗（来源依据：北京市公安局行政事业性收费项目）',page_date=None,
             role='field_support',section_kind='fees',supports_docs=['nonlocal_id_temporary'],quote_lines=[14,15],
             validity_label=None,
             scope='只取临时第二代居民身份证工本费10元一项，不推广该表其他收费字段，不包括寄递等服务费用。'),
        dict(source_id='IHRDYNAMIC',title='对公民申请领取临时居民身份证进行办理（怀柔区事项页）',
             url='https://banshi.beijing.gov.cn/pubtask/task/1/110116000000/ad991b35-dd8e-4c3c-9eae-de1cd743454d.html?locationCode=110116000000',
             publisher='北京市公安局怀柔区公安分局',page_date=None,
             role='review_only',section_kind='materials',supports_docs=['nonlocal_id_temporary'],quote_lines=[86,115,123,130],
             validity_label=None,
             scope='动态情形表含无需提交材料占位文本；未完成情形选择，不能据此断言免材料或取得完整清单；区级和渠道时限不外推全市非京籍。'),
        dict(source_id='IFEE2018',title='北京市财政局 北京市发展和改革委员会关于停征首次申领居民身份证工本费有关事项的通知',
             url='https://www.beijing.gov.cn/zhengce/zhengcefagui/201905/t20190522_61140.html',
             publisher='北京市财政局、北京市发展和改革委员会',page_date='2018-05-29',
             role='field_support',section_kind='fees',supports_docs=['ID002'],quote_lines=[28],
             validity_label='是',validity_evidence_line=12,effective_from='2018-04-01',
             scope='北京市首次申领居民身份证工本费，不延伸至寄递等其他服务费用。'),
        dict(source_id='IXTEMP2023',title='五项户政业务实现“跨省通办”',
             url='https://www.beijing.gov.cn/fuwu/bmfw/sy/jrts/202312/t20231212_3496096.html',
             publisher='首都之窗（来源：北京日报）',page_date='2023-12-12',
             role='supplementary_reference',section_kind='procedure',supports_docs=['nonlocal_id_temporary'],quote_lines=[36],
             validity_label=None,
             scope='外省市户籍居民在京申领、换领、补领正式证期间急需用证的临时证办理路径；不是完整材料、费用、时限指南。'),
        dict(source_id='IHUBTIME',title='身份证办理服务指南（专题首页）',
             url='https://www.beijing.gov.cn/fuwu/bmfw/bmzt/sfz/index.html',
             publisher='首都之窗',page_date=None,
             role='conflict_reference',section_kind='processing_time',supports_docs=['ID004','ID006'],quote_lines=[8],
             validity_label=None,
             scope='全市专题的异地补领、换领提示；20日内从原籍审核签发通过后计，不自行换算工作日。'),
        dict(source_id='ITIMECHA',title='申请异地换领《居民身份证》（朝阳区事项页）',
             url='https://banshi.beijing.gov.cn/pubtask/task/1/110105000000/25b12375-9565-11e9-8300-507b9d3e4710_app.html',
             publisher='北京市公安局朝阳分局',page_date=None,
             role='review_only',section_kind='processing_time',supports_docs=['ID004'],quote_lines=[94,96,98,100,102,104],
             validity_label=None,
             scope='仅朝阳区该实施事项；法定43工作日、承诺15工作日，说明限于审查与决定环节，不覆盖全市。'),
        dict(source_id='IOLDTEMP2019',title='外省市户籍公民是否可以在京办理临时居民身份证？（2019年答复）',
             url='https://gaj.beijing.gov.cn/hudong/rddf/202003/t20200331_1771779.html',
             publisher='北京市公安局人口基层管理总队',page_date='2019-06-10',
             date_basis='正文答复时间，不使用URL年份充当答复日期',
             role='excluded_history',section_kind='eligibility',supports_docs=['nonlocal_id_temporary'],quote_lines=[12,13],
             validity_label=None,
             scope='历史答复在业务开通前称不可办理；不用于当前临时证办理结论，与2023年开通信息建立字段级版本关系。'),
    ]
    for sid,doc,reason,line in [('IDNETDAM','ID003','damaged',7),('IDNETLOST','ID005',None,6)]:
        required={'channel':'online','hukou':'beijing'}
        if reason:required['renewal_reason']=reason
        specs.append(dict(source_id=sid,title='北京警方推行居民身份证“全程网办”服务（限定流程参考）',
            url='https://gaj.beijing.gov.cn/xxfb/jwbd/202501/t20250102_3979560.html',
            publisher='北京市公安局',page_date=None,checked_on='2026-10-29',
            role='field_support',section_kind='procedure',supports_docs=[doc],
            requires_facts=required,quote_lines=[line,10,11,12,13],validity_label=None,
            scope='仅京籍'+('损坏换领' if reason else '丢失补领')+'明确线上流程咨询；同时保留年龄、近期办理/采像和指纹条件，不确认个人资格。1工作日为审核提示，非制证寄递总时限；材料及实时界面未核实。'))
    specs.append(dict(source_id='IDNETTEMP',title='北京警方全程网办：非京籍临时居民身份证限定参考',
        url='https://gaj.beijing.gov.cn/xxfb/jwbd/202501/t20250102_3979560.html',
        publisher='北京市公安局',page_date=None,checked_on='2026-10-29',
        role='field_support',section_kind='procedure',supports_docs=['nonlocal_id_temporary'],
        requires_facts={'channel':'online','hukou':'non_beijing'},quote_lines=[4,8,10,11,12,13],validity_label=None,
        scope='仅非京籍临时居民身份证线上咨询；保留16周岁以上、正式证已在京受理且原籍已审核签发、尚未制成及急需用证等条件，不确认个人资格。材料和网办总时限仍缺，1工作日仅审核短信，寄递费用另计。'))
    specs.append(dict(source_id='IBJWIN2024',title='身份证换领“十问十答”（2024年到期换领提示）',
        url='https://www.beijing.gov.cn/fuwu/bmfw/sy/jrts/tzxx/202412/t20241216_3966855.html',
        publisher='北京市公安局（首都之窗转载）',page_date='2024-12-16',checked_on='2026-10-29',
        role='review_only',section_kind='eligibility',supports_docs=['ID003'],quote_lines=[20],validity_label=None,
        scope='仅作为北京2024年本市户籍集中换证背景下的历史提示；未核实现行提前受理期限，不将90日换算三个月，不跨户籍或城市泛化，不确认个人今天可受理。'))
    for source in specs:
        path=FOLDER/'evidence'/f'{source["source_id"]}.txt'
        raw=path.read_text(encoding='utf-8')
        lines={int(m[1]):m[2].strip() for line in raw.splitlines() if (m:=re.match(r'^L(\d+):\s?(.*)$',line))}
        source.update(checked_on=source.get('checked_on','2026-10-27'),snapshot_path=path.relative_to(ROOT).as_posix(),
                      snapshot_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                      acquisition_method='web_tool_line_excerpt',raw_html_available=False,
                      evidence_lines=source.pop('quote_lines'),production_ready=False)
        source['text']='\n'.join(lines[n] for n in source['evidence_lines'])
        if source.get('validity_evidence_line') is not None:
            source['validity_label_text']=lines[source['validity_evidence_line']]
    result=dict(checked_on='2026-10-29',production_ready=False,sources=specs,
                field_relations=[dict(older='IOLDTEMP2019',newer='IXTEMP2023',
                    field='nonlocal_id_temporary_service_availability',
                    decision='Exclude older denial from current-answer evidence; newer source describes service opening, not wholesale repeal of old page.')])
    (FOLDER/'sources.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'Built {len(specs)} scoped review sources; original vector corpus unchanged.')

if __name__=='__main__':
    build()
