import unittest
from material_display import material_excerpts,IDENTITY_LINE,EXPIRED_REAPPLICATION,MIXED_APPEARANCE
from dialogue import Conversation,DialogueEngine
from test_dialogue import FakeModel,extraction
from test_outbound import OutboundRetriever

class MaterialDisplayTests(unittest.TestCase):
    def source(self,text):return dict(doc_id='HM001',source_id='S1',text=text)
    def test_ordinary_adult_identity_keeps_copies_and_omits_other_categories(self):
        source=self.source(IDENTITY_LINE)
        rows=material_excerpts(source,'hk_initial',dict(age_under16=False,applicant_group='ordinary'))
        joined='\n'.join(r['text'] for r in rows)
        self.assertIn('身份证原件',joined);self.assertIn('复印件或者电子扫描图片',joined)
        self.assertNotIn('军人',joined);self.assertNotIn('未满16',joined)
        for row in rows:self.assertIn(row['quote'],source['text'])

    def test_minor_identity_keeps_household_alternative_and_copies(self):
        rows=material_excerpts(self.source(IDENTITY_LINE),'hk_initial',dict(age_under16=True,applicant_group='ordinary'))
        text='\n'.join(r['text'] for r in rows)
        self.assertIn('也可交验居民户口簿',text);self.assertIn('复印件',text);self.assertNotIn('军人',text)

    def test_military_identity_uses_military_proof_and_keeps_copies(self):
        rows=material_excerpts(self.source(IDENTITY_LINE),'hk_initial',dict(age_under16=False,applicant_group='military'))
        text='\n'.join(r['text'] for r in rows)
        self.assertIn('军人身份证明',text);self.assertIn('复印件',text);self.assertNotIn('居民身份证原件',text)

    def test_initial_omits_expired_reapplication_but_renewal_keeps_old_permit(self):
        source=self.source(EXPIRED_REAPPLICATION)
        self.assertEqual(material_excerpts(source,'hk_initial',{}),[])
        self.assertEqual(material_excerpts(source,'hk_renewal',{})[0]['quote'],EXPIRED_REAPPLICATION)
        source=self.source('5.原往来港澳通行证原件。')
        self.assertEqual(material_excerpts(source,'hk_renewal',{})[0]['quote'],source['text'])

    def test_unknown_conditions_retained_and_passport_clause_not_applied(self):
        source=self.source(MIXED_APPEARANCE+'\n1.外文资料需翻译成中文。\n5.如为境外遗失的情况，需提交境外签发的旅行证或回国凭证等回国证件原件。')
        rows=material_excerpts(source,'hk_replacement',{})
        self.assertNotIn('护照','\n'.join(r['text'] for r in rows))
        self.assertTrue(all(r['text'].startswith('如') for r in rows))
        for row in rows:self.assertIn(row['quote'],source['text'])

    def test_changed_wording_is_not_silently_dropped_or_split(self):
        changed=IDENTITY_LINE+'新增条件需核验。'
        self.assertEqual(material_excerpts(self.source(changed),'hk_initial',dict(age_under16=False,applicant_group='ordinary'))[0]['quote'],changed)

    def test_national_minor_clauses_remain_complete(self):
        source=dict(doc_id='NHMINOR2023',source_id='NHMINOR2023',text='监护人或者监护人委托他人陪同申请。\n根据监护人意见，可以不采集16周岁以下申请人的指纹信息。')
        rows=material_excerpts(source,'hk_initial',dict(age_under16=True))
        self.assertEqual([r['quote'] for r in rows],source['text'].splitlines())

    def test_end_to_end_exact_excerpts_do_not_add_generation_call(self):
        msg='北京30岁普通内地居民首次申请港澳通行证材料'
        model=FakeModel([extraction(msg,{'city':'北京市'},['materials'])])
        result=DialogueEngine(model,OutboundRetriever(),True).respond(Conversation(),msg)
        self.assertEqual(result['status'],'answer');self.assertEqual(len(model.calls),1)
        self.assertNotIn('证件过期再次申请',result['answer']);self.assertNotIn('军人应交验',result['answer'])
        source=result['sources'][0]
        self.assertIn('军人应交验',source['text'])
        for item in result['evidence_items']:
            for ref in item['evidence']:self.assertIn(ref['quote'],source['text'])

if __name__=='__main__':unittest.main()
