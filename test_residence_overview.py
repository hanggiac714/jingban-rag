import unittest
from dialogue import Conversation,DialogueEngine,next_slot,explicit_updates
from test_dialogue import FakeModel,FakeRetriever,extraction


class ResidenceOverviewTests(unittest.TestCase):
    def answer(self,facts,topics,drafts=True):
        state=Conversation(facts=dict(city='北京市',**facts),topics=topics)
        model=FakeModel([extraction('怎么处理')]);retriever=FakeRetriever()
        result=DialogueEngine(model,retriever,drafts).respond(state,'怎么处理')
        return result,retriever,state

    def test_online_overview_keeps_fee_and_material_gap(self):
        result,retriever,_=self.answer(dict(matter='endorsement',channel='online',expiry_status='not_expired'),['overview','fees'])
        self.assertEqual(result['topic_results']['fees']['status'],'answer')
        self.assertEqual(result['topic_results']['materials']['status'],'needs_review')
        self.assertEqual(result['topic_results']['overview']['status'],'needs_review')
        self.assertIn('BJ002:fees',{s['section_id'] for s in result['sources']})
        self.assertNotIn('offline_materials',{k for c in retriever.calls for k in c['kinds']})
        self.assertEqual(result['topic_results']['eligibility']['status'],'reference')
        self.assertIn('仅知道证件未过期',result['answer'])
        self.assertEqual([c['kinds'] for c in retriever.calls],[['endorsement_channels'],['eligibility'],['fees']])

    def test_expired_overview_preserves_scope_before_fee(self):
        result,retriever,_=self.answer(dict(matter='address_change',permit_valid=False),['overview','fees','processing_time'])
        self.assertEqual(result['status'],'needs_review')
        self.assertEqual(result['topic_results']['fees']['status'],'answer')
        self.assertEqual(result['topic_results']['overview']['status'],'needs_review')
        self.assertTrue({'materials','eligibility','processing_time'}.issubset(result['unresolved_topics']))
        self.assertIn('有效证地址变更指南的一般参考',result['answer'])
        self.assertNotIn('BJ003:processing_time',{s['section_id'] for s in result['sources']})

    def test_online_material_gap_does_not_cite_channels_as_material_evidence(self):
        result,_,_=self.answer(dict(matter='endorsement',channel='online'),['materials','fees'])
        self.assertEqual(result['status'],'needs_review')
        self.assertIn('materials',result['unresolved_topics'])
        self.assertEqual(result['topic_results']['materials']['source_ids'],[])
        self.assertEqual(result['topic_results']['fees']['status'],'answer')
        gap=next(i for i in result['evidence_items'] if i['text'].startswith('线上签注材料'))
        self.assertEqual(gap['evidence'],[])
        self.assertNotIn('现有指南明确列出的是线下',result['answer'])
        self.assertNotIn('流程参考不代表',result['answer'])
        channels=[i for i in result['evidence_items'] if i['text'].startswith('已收录的签注渠道参考')]
        self.assertEqual(len(channels),1)
        sources={s['source_id']:s for s in result['sources']}
        for citation in channels[0]['evidence']:
            self.assertIn(citation['quote'],sources[citation['source_id']]['text'])

    def test_online_overview_lists_channel_reference_once(self):
        result,_,_=self.answer(dict(matter='endorsement',channel='online',expiry_status='not_expired'),['overview','fees'])
        channels=[i for i in result['evidence_items'] if '签注渠道参考：' in i['text']]
        self.assertEqual(len(channels),1)

    def test_missing_channel_source_never_fabricates_material_or_channel_citation(self):
        from residence_parts import add_online_material_gap
        result=add_online_material_gap(None,[],channels_requested=True)
        self.assertEqual(result['sources'],[])
        self.assertEqual(set(result['unresolved_topics']),{'materials','channels'})
        self.assertTrue(all(not item['evidence'] for item in result['items']))

    def test_borrowed_overview_preserves_available_fields(self):
        result,retriever,_=self.answer(dict(matter='address_change',permit_valid=True,housing_type='borrowed'),['overview','fees'])
        self.assertEqual(result['status'],'needs_review')
        self.assertIn('materials',result['unresolved_topics'])
        self.assertEqual(result['topic_results']['fees']['status'],'answer')
        self.assertNotIn('BJ003:materials',{s['section_id'] for s in result['sources']})
        self.assertNotIn('proxy',result.get('confirmed_conditions',{}))

    def test_known_gaps_do_not_collect_irrelevant_proxy(self):
        for facts in [dict(matter='address_change',permit_valid=False),
                      dict(matter='address_change',permit_valid=True,housing_type='borrowed')]:
            state=Conversation(facts=dict(city='北京市',**facts),topics=['overview','fees'])
            self.assertIsNone(next_slot(state))

    def test_online_overview_fee_does_not_generate_extra_eligibility(self):
        model=FakeModel([extraction('介绍一下怎么办理')])
        state=Conversation(facts=dict(city='北京市',matter='endorsement',channel='online',expiry_status='not_expired'),topics=['overview','fees'])
        result=DialogueEngine(model,FakeRetriever(),True).respond(state,'介绍一下怎么办理')
        self.assertEqual(len(model.calls),1)
        self.assertIn('签注费用参考：不收费',result['answer'])
        fee_items=[item for item in result['evidence_items'] if item['text'].startswith('签注费用参考')]
        self.assertEqual(len(fee_items),1)
        self.assertNotIn('线上办理',fee_items[0]['text'])

    def test_draft_gate_does_not_expose_scope_reference(self):
        result,retriever,_=self.answer(dict(matter='address_change',permit_valid=False),['overview','fees'],False)
        self.assertEqual(result['status'],'no_published_data')
        self.assertEqual(result['sources'],[])
        self.assertEqual(retriever.calls,[])

    def test_borrowed_material_only_still_holds_materials(self):
        result,_,_=self.answer(dict(matter='address_change',permit_valid=True,housing_type='borrowed'),['materials','fees'])
        self.assertEqual(result['topic_results']['fees']['status'],'answer')
        self.assertEqual(result['unresolved_topics'],['materials'])

    def test_signing_validity_uses_expiry_slot_only_with_explicit_evidence(self):
        for message in ['我的居住证还没过期，网上签注怎么办理？','居住证仍在有效期内，签注收费吗？']:
            value=explicit_updates(extraction(message,dict(matter='endorsement')),message,None,None)
            self.assertEqual(value['updates']['expiry_status']['value'],'not_expired')
            self.assertIn(value['updates']['expiry_status']['evidence'],message)
        for message in ['如果居住证还没过期，怎么办理？','不知道居住证还没过期还是已经过期','居住证已经过期，怎么办理？','居住证还没过期吗？','居住证还没过期还是过期了？']:
            value=explicit_updates(extraction(message,dict(matter='endorsement')),message,None,None)
            self.assertNotIn('expiry_status',value['updates'])
        message='居住证还没过期，地址变更怎么办理？'
        value=explicit_updates(extraction(message,dict(matter='address_change')),message,None,None)
        self.assertNotIn('expiry_status',value['updates'])

if __name__=='__main__':unittest.main()
