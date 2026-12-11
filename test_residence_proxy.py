import unittest
from dialogue import Conversation,DialogueEngine,next_slot
from residence_parts import initial_online_proxy_conflict
from test_dialogue import FakeModel,FakeRetriever,extraction

class InitialProxyChannelTests(unittest.TestCase):
    def run_case(self,topics=None,drafts=True,retriever=None):
        state=Conversation(facts=dict(city='北京市',matter='initial',channel='online',proxy=True),topics=topics or ['materials'])
        model=FakeModel([extraction('想了解要带哪些材料')]);retriever=retriever or FakeRetriever()
        result=DialogueEngine(model,retriever,drafts).respond(state,'想了解要带哪些材料')
        return result,state,model,retriever

    def test_conflicting_channel_stops_unrelated_collection(self):
        result,state,model,retriever=self.run_case()
        self.assertEqual(result['status'],'needs_review')
        self.assertNotIn('clarification_field',result)
        self.assertIn('不能代办',result['answer'])
        self.assertEqual(result['unresolved_topics'],['materials'])
        self.assertEqual([c['kinds'] for c in retriever.calls],[['handling_method']])
        self.assertEqual(len(model.calls),1)
        self.assertIsNone(state.pending_slot)
        self.assertEqual(result['sources'][0]['section_id'],'BJ001:handling_method')

    def test_explicit_eligibility_gets_the_channel_reason(self):
        result,_,_,_=self.run_case(['eligibility'])
        self.assertIn('不能代办',result['answer'])
        self.assertEqual(result['topic_results']['eligibility']['status'],'needs_review')

    def test_fee_preserved_without_generating_materials_or_flow(self):
        result,_,_,retriever=self.run_case(['overview','procedure','fees','processing_time'])
        self.assertEqual(result['topic_results']['fees']['status'],'answer')
        self.assertEqual(result['topic_results']['procedure']['status'],'needs_review')
        self.assertNotIn('fees',result['unresolved_topics'])
        self.assertEqual([c['kinds'] for c in retriever.calls],[['handling_method'],['fees']])
        self.assertNotIn('RCONLINE2026',[s['source_id'] for s in result['sources']])

    def test_offline_self_other_business_and_fee_only_unaffected(self):
        for changes,topics in [({'channel':'offline'},['materials']),({'proxy':False},['materials']),({'matter':'endorsement'},['materials']),({},['fees']),({},['processing_time'])]:
            facts=dict(city='北京市',matter='initial',channel='online',proxy=True);facts.update(changes)
            self.assertFalse(initial_online_proxy_conflict(Conversation(facts=facts,topics=topics)))

    def test_switch_to_offline_resumes_material_questions(self):
        state=Conversation(facts=dict(city='北京市',matter='initial',channel='online',proxy=True),topics=['materials'])
        model=FakeModel([extraction('材料'),extraction('改为线下办理',{'channel':'offline'})])
        engine=DialogueEngine(model,FakeRetriever(),True)
        self.assertEqual(engine.respond(state,'材料')['status'],'needs_review')
        result=engine.respond(state,'改为线下办理')
        self.assertEqual(result['status'],'clarify')
        self.assertEqual(result['clarification_field'],'initial_path')
        self.assertTrue(state.facts['proxy'])

    def test_no_policy_claim_without_matching_evidence(self):
        class Missing(FakeRetriever):
            def retrieve(self,*args,**kwargs):return []
        result,_,_,_=self.run_case(retriever=Missing())
        self.assertEqual(result['status'],'needs_review')
        self.assertEqual(result['sources'],[])
        self.assertNotIn('不能代办',result['answer'])
        self.assertIn('没有取到',result['answer'])

    def test_unpublished_gate_does_not_leak_guide(self):
        result,_,_,retriever=self.run_case(drafts=False)
        self.assertEqual(result['status'],'no_published_data')
        self.assertEqual(result['sources'],[])
        self.assertEqual(retriever.calls,[])

if __name__=='__main__':unittest.main()
