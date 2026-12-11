"""Author a fixed small development set before observing current retrieval results."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json

def build():
    specs=[
    ('BJ001','北京第一次申领居住证，居住时间证明等材料要怎么准备？','首次申领北京居住证需要交工本费吗？'),
    ('BJ002','北京居住证线下签注，地址没变，需要带哪些材料？','北京居住证办理签注收多少钱？'),
    ('BJ003','北京居住证还有效，要变更新住址需要提交什么材料？','北京居住证地址变更要付费吗？'),
    ('ID001','我是北京户籍，第一次办居民身份证要准备什么？','京籍居民首次申领身份证的费用是多少？'),
    ('ID002','外省户籍在北京首次申领居民身份证，材料清单是什么？','非京籍在北京首次办身份证，办理时限依据在哪？'),
    ('ID003','北京户口的身份证到期换领，应该带哪些证件材料？','京籍居民身份证到期换证要花多少钱？'),
    ('ID004','我是外地户口，身份证到期在北京换领需要带什么？','非京籍在北京到期换领身份证要交多少工本费？'),
    ('ID005','北京户籍身份证丢了，补领需要准备哪些材料？','京籍居民丢失身份证补办要多少钱？'),
    ('ID006','我是外地户口，身份证丢了，在北京补领需要什么材料？','非京籍居民在北京补办丢失的身份证，收费标准是什么？'),
    ('ID007','北京户籍办理临时居民身份证需要哪些申请材料？','京籍人员申领临时身份证的工本费是多少？'),
    ('PP001','在北京第一次申领普通护照，申请材料有哪些？','北京普通护照首次申请的本证工本费多少？'),
    ('PP002','在北京申请换发普通护照，要准备哪些材料？','北京普通护照换发的工本费多少？'),
    ('PP003','普通护照丢失，在北京补发需要哪些材料？','在北京补发遗失的普通护照要交多少钱？'),
    ('HM001','在北京首次申请往来港澳通行证本证，要准备什么材料？','北京首次申请往来港澳通行证本证收费多少？'),
    ('HM002','在北京换发往来港澳通行证本证，需要哪些材料？','北京往来港澳通行证本证换发的费用是多少？'),
    ('HM003','港澳通行证丢失，在北京补发本证要带什么材料？','北京补发遗失的往来港澳通行证本证要花多少钱？')]
    rows=[];reserve={'BJ003','ID002','PP003','HM002'}
    def add(doc,question,kinds,group):
        rows.append(dict(case_id=f'CUR-{len(rows)+1:03}',origin='assistant_authored_development',type='evidence_lookup',split='reserve' if doc in reserve else 'development',template_group=group,question=question,oracle_doc_id=doc,required_evidence_groups=[[doc+':'+k] for k in kinds],annotation_scope='Locate evidence in frozen unverified corpus; not a personalized eligibility verdict'))
    for doc,q1,q2 in specs:
        add(doc,q1,['offline_materials' if doc=='BJ002' else 'materials'],doc)
        add(doc,q2,['processing_time' if doc=='ID002' else 'fees'],doc)
    for doc,q in [('BJ001','北京首次办理居住证，收费标准和办理时间分别怎么说？'),('BJ002','北京居住证签注要多久，收费吗？'),('ID003','北京户籍身份证到期换领，费用和办理时限是什么？'),('ID005','京籍身份证丢失补领，费用多少、要等多久？'),('PP003','北京普通护照补发，工本费及办理时限分别是什么？'),('HM002','北京港澳通行证本证换发，要多少钱、办理时限如何规定？')]:
        add(doc,q,['fees','processing_time'],doc)
    add('OUTBOUND','在北京办理出入境证件，可以通过哪些官方平台预约？',['channels'],'OUTBOUND')
    add('OUTBOUND','北京网上换补发出入境证件，需要核对哪些网办条件？',['online_conditions'],'OUTBOUND')
    path=ROOT/'evaluation/current_v1/cases.jsonl';path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raise FileExistsError('Version already authored; create a new version instead')
    path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    print(dict(cases=len(rows),development=sum(r['split']=='development' for r in rows),reserve=sum(r['split']=='reserve' for r in rows)))

if __name__=='__main__':build()
