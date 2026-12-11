"""Explicit unsupported certificate requests must not inherit Beijing facts."""
import unittest
from dialogue import Conversation, DialogueEngine
from test_dialogue import FakeModel, FakeRetriever, extraction


class ResidenceScopeTests(unittest.TestCase):
    def test_work_permit_requests_do_not_accept_wrong_residence_extraction(self):
        for message in ['北京工作居住证怎么续签？', '办理《北京市工作居住证》需要什么材料？',
                        '工作居住证地址变更网上流程是什么？']:
            with self.subTest(message=message):
                retriever=FakeRetriever()
                model=FakeModel([extraction(message,dict(city='北京市',matter='endorsement',channel='online'),['procedure'])])
                result=DialogueEngine(model,retriever,True).respond(Conversation(),message)
                self.assertEqual(result['status'],'out_of_scope')
                self.assertEqual(result['sources'],[])
                self.assertEqual(retriever.calls,[])
                self.assertIn('工作居住证',result['answer'])
                self.assertEqual(model.calls,[])

    def test_named_other_city_permit_does_not_keep_old_beijing_context(self):
        message='换个问题，上海居住证网上签注流程是什么？'
        state=Conversation(facts=dict(city='北京市',matter='endorsement',channel='online'),topics=['procedure'])
        model=FakeModel([extraction(message,topics=['procedure'])])
        retriever=FakeRetriever()
        result=DialogueEngine(model,retriever,True).respond(state,message)
        self.assertEqual(result['status'],'out_of_scope')
        self.assertEqual(result['sources'],[])
        self.assertEqual(retriever.calls,[])
        self.assertNotIn('matter',state.facts)
        self.assertNotIn('北京市',state.facts.values())

    def test_unsupported_switch_clears_previous_personal_conditions(self):
        message='现在我要办理工作居住证续签。'
        state=Conversation(facts=dict(city='北京市',matter='address_change',permit_valid=True,
                                      channel='online',housing_type='owned'),topics=['procedure'],pending_slot='proxy')
        model=FakeModel([extraction('材料呢？',topics=['materials'])])
        engine=DialogueEngine(model,FakeRetriever(),True)
        result=engine.respond(state,message)
        self.assertEqual(result['status'],'out_of_scope')
        self.assertEqual(state.facts,{})
        result=engine.respond(state,'材料呢？')
        self.assertEqual(result['status'],'clarify')
        self.assertEqual(result['sources'],[])

    def test_work_permit_can_remain_supporting_evidence(self):
        for message in ['我在北京首次申领普通居住证，用工作居住证证明居住时间，需要什么材料？',
                        '我不是要办理工作居住证，是问北京普通居住证签注网上流程。',
                        '我是上海户籍，在北京签注居住证，网上流程是什么？']:
            with self.subTest(message=message):
                matter='initial' if '首次申领' in message else 'endorsement'
                model=FakeModel([extraction(message,dict(city='北京市',matter=matter,channel='online'),['procedure'])])
                result=DialogueEngine(model,FakeRetriever(),True).respond(Conversation(),message)
                self.assertIn(result['status'],{'needs_review','clarify'})
                self.assertTrue(model.calls)

    def test_no_rule_for_unspecified_city_or_general_history(self):
        from residence_scope import residence_scope_message
        for message in ['我以前在上海生活，现在北京申领居住证。', '居住证怎样办理？',
                        '我有工作居住证，能用来证明普通居住证的居住时间吗？',
                        '不是上海居住证，是北京市居住证。',
                        '不是问上海居住证，是问北京居住证。',
                        '我拿上海居住证在北京补办身份证。',
                        '不办理工作居住证，我要北京普通居住证。']:
            self.assertIsNone(residence_scope_message(message),message)


if __name__=='__main__':unittest.main()
