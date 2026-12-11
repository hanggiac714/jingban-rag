import unittest
from dialogue import Conversation,DialogueEngine,next_slot,sections_for
from test_dialogue import FakeModel,FakeRetriever,extraction
from residence_parts import prepare_residence_parts
from supplemental_evidence import load_sources,field_sources
from runtime_paths import ROOT

class ResidenceFlowTests(unittest.TestCase):
    def run_case(self,matter,channel=None,topics=None,drafts=True):
        msg='北京居住证办理流程'
        facts=dict(city='北京市',matter=matter)
        if channel:facts['channel']=channel
        state=Conversation(facts=facts,topics=topics or ['procedure'])
        model=FakeModel([extraction(msg)])
        retriever=FakeRetriever()
        result=DialogueEngine(model,retriever,drafts).respond(state,msg)
        return result,state,model,retriever

    def test_process_only_asks_channel_not_material_conditions(self):
        r,s,_,retriever=self.run_case('initial')
        self.assertEqual(r['clarification_field'],'channel')
        self.assertEqual(retriever.calls,[])
        self.assertIn('procedure',sections_for(s))

    def test_offline_reference_is_reviewed_and_not_generated(self):
        r,s,model,retriever=self.run_case('initial','offline')
        self.assertEqual(r['status'],'needs_review')
        self.assertEqual(r['unresolved_topics'],['procedure'])
        self.assertEqual([x['section_id'] for x in r['sources']],['RCFLOW2016:procedure'])
        self.assertIn('一次性告知补正',r['answer'])
        self.assertEqual(len(model.calls),1)
        self.assertEqual(retriever.calls,[])
        self.assertNotIn('proxy',s.facts)

    def test_online_preserves_card_permit_scope_discrepancy(self):
        r,_,model,_=self.run_case('initial','online')
        self.assertIn('电子居住登记卡',r['answer'])
        self.assertIn('标题写居住证',r['answer'])
        self.assertEqual(r['sources'][0]['source_id'],'RCONLINE2026')
        self.assertEqual(r['topic_results']['procedure']['status'],'needs_review')
        self.assertEqual(len(model.calls),1)

    def test_signature_and_address_change_never_borrow_initial_flow(self):
        for matter in ['endorsement','address_change']:
            for channel in ['online','offline']:
                r,_,model,_=self.run_case(matter,channel)
                self.assertEqual([s['source_id'] for s in r['sources']],['RCENTRY2026'] if channel=='online' else [])
                self.assertIn('尚未收录',r['answer'])
                self.assertEqual(r['status'],'needs_review')
                self.assertEqual(len(model.calls),1)

    def test_flow_gap_does_not_discard_fee_answer(self):
        r,_,_,retriever=self.run_case('address_change','offline',['procedure','fees'])
        self.assertEqual(retriever.calls[0]['kinds'],['fees'])
        self.assertEqual(r['topic_results']['fees']['status'],'answer')
        self.assertEqual(r['unresolved_topics'],['procedure'])
        self.assertIn('BJ003:fees',[s['section_id'] for s in r['sources']])

    def test_draft_gate_does_not_leak_reference(self):
        r,_,_,_=self.run_case('initial','offline',drafts=False)
        self.assertEqual(r['status'],'no_published_data')
        self.assertEqual(r['sources'],[])

    def test_snapshot_integrity_and_scope(self):
        sources=load_sources(ROOT/'review/residence_flow')
        self.assertEqual(len(sources),4)
        self.assertTrue(all(not s['full_procedure_available'] for s in sources))
        self.assertEqual(sources[-1]['supports_docs'],['BJ002','BJ003'])
        self.assertEqual(field_sources('BJ001','procedure',True),[])

    def test_police_shared_entry_never_inherits_household_proof_result(self):
        for matter in ['endorsement','address_change']:
            r,_,_,retriever=self.run_case(matter,'online')
            self.assertIn('北京警务',r['answer'])
            self.assertIn('共同入口和提交环节',r['answer'])
            self.assertIn('不能套用为居住证',r['answer'])
            source=next(s for s in r['sources'] if s['source_id']=='RCENTRY2026')
            self.assertEqual(source['evidence_lines'],[106,112,114,115,117,119])
            self.assertNotIn('下载打印',source['text'])
            self.assertNotIn('RCGENERAL2020',{s['source_id'] for s in r['sources']})
            self.assertEqual(retriever.calls,[])

    def test_channel_reply_retains_procedure_topic(self):
        model=FakeModel([extraction('北京首次申领居住证流程',dict(city='北京市',matter='initial'),['procedure']),extraction('线下',dict(channel='offline'))])
        state=Conversation();engine=DialogueEngine(model,FakeRetriever(),True)
        self.assertEqual(engine.respond(state,'北京首次申领居住证流程')['clarification_field'],'channel')
        result=engine.respond(state,'线下')
        self.assertEqual(result['sources'][0]['source_id'],'RCFLOW2016')
        self.assertEqual(state.topics,['procedure'])

    def test_other_matter_process_only_also_clarifies_channel(self):
        for matter in ['endorsement','address_change']:
            r,_,_,retriever=self.run_case(matter)
            self.assertEqual(r['clarification_field'],'channel')
            self.assertEqual(retriever.calls,[])

    def test_channel_change_does_not_reuse_online_steps(self):
        model=FakeModel([extraction('网上流程',dict(channel='online')),extraction('线下流程',dict(channel='offline'))])
        state=Conversation(facts=dict(city='北京市',matter='endorsement'),topics=['procedure'])
        engine=DialogueEngine(model,FakeRetriever(),True)
        self.assertEqual(engine.respond(state,'网上流程')['sources'][0]['source_id'],'RCENTRY2026')
        self.assertEqual(engine.respond(state,'线下流程')['sources'],[])

    def test_online_partial_process_keeps_fee_separate(self):
        for matter in ['endorsement','address_change']:
            r,s,_,retriever=self.run_case(matter,'online',['procedure','fees'])
            self.assertEqual(r['topic_results']['fees']['status'],'answer')
            self.assertEqual(r['topic_results']['procedure']['status'],'needs_review')
            self.assertEqual(retriever.calls[0]['kinds'],['fees'])
            self.assertIn('RCENTRY2026',[x['source_id'] for x in r['sources']])
            self.assertNotIn('proxy',s.facts)

    def test_general_notice_is_not_used_as_initial_or_offline_procedure(self):
        for doc,channel in [('BJ001','online'),('BJ001','offline'),('BJ002','offline'),('BJ003','offline')]:
            state=Conversation(facts=dict(channel=channel),topics=['procedure'])
            refs=prepare_residence_parts(state,True,doc)['sources']
            self.assertNotIn('RCENTRY2026',[s['source_id'] for s in refs])

    def test_online_material_gap_preserves_flow_and_fee(self):
        r,s,model,retriever=self.run_case('endorsement','online',['materials','procedure','fees'])
        self.assertEqual(set(r['unresolved_topics']),{'materials','procedure'})
        self.assertEqual(r['topic_results']['fees']['status'],'answer')
        self.assertEqual(r['topic_results']['materials']['status'],'needs_review')
        ids={s['section_id'] for s in r['sources']}
        self.assertEqual(ids,{'BJ002:fees','BJ002:endorsement_channels','RCENTRY2026:procedure'})
        self.assertNotIn('offline_materials',{k for call in retriever.calls for k in call['kinds']})
        self.assertNotIn('proxy',s.facts)
        self.assertIn('线上签注材料',r['answer'])

    def test_online_material_fee_without_flow_still_answers_fee(self):
        r,_,_,_=self.run_case('endorsement','online',['materials','fees'])
        self.assertEqual(r['unresolved_topics'],['materials'])
        self.assertEqual(r['topic_results']['fees']['status'],'answer')
        self.assertNotIn('RCENTRY2026',[s['source_id'] for s in r['sources']])

    def test_material_gap_without_channel_evidence_stays_explicit(self):
        from residence_parts import add_online_material_gap
        result=add_online_material_gap(None,[])
        self.assertEqual(result['sources'],[])
        self.assertEqual(result['topic_results']['materials']['status'],'needs_review')
        self.assertEqual(result['items'][0]['evidence'],[])

    def test_material_flow_fee_and_channel_share_one_channel_reference(self):
        r,_,_,retriever=self.run_case('endorsement','online',['materials','procedure','fees','channels'])
        self.assertEqual([s['section_id'] for s in r['sources']].count('BJ002:endorsement_channels'),1)
        self.assertEqual(r['topic_results']['channels']['status'],'reference')
        self.assertEqual(r['topic_results']['fees']['status'],'answer')
        self.assertEqual([c['kinds'] for c in retriever.calls],[['endorsement_channels'],['fees']])

    def test_flow_and_channel_status_uses_actual_section_alias(self):
        r,_,_,_=self.run_case('endorsement','online',['procedure','channels'])
        self.assertEqual(r['topic_results']['channels']['status'],'answer')
        self.assertTrue(r['topic_results']['channels']['source_ids'])

if __name__=='__main__':unittest.main()
