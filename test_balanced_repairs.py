import unittest
from dialogue import Conversation,DialogueEngine,explicit_updates,parse_extraction
from fact_context import explicit_self_application
from llm_client import ModelResponseError
from test_dialogue import FakeModel,FakeRetriever,extraction

class BalancedRepairTests(unittest.TestCase):
    def test_identity_channel_omission(self):
        message='更正一下：不是损坏，是有效期已经届满。仍在北京现场换领，只说工本费。'
        result=explicit_updates(extraction(message,{'renewal_reason':'expired'},['fees']),message,None,'id_renewal')
        self.assertEqual(parse_extraction(result,message)[1]['channel'],'offline')
    def test_channel_not_inferred_from_hypothesis_negation_or_choice(self):
        for message in ['如果我去现场换领，费用多少？','我不去现场换领','现场还是网上换领？','不知道，现场换领是否可行？']:
            result=explicit_updates(extraction(message),message,None,'id_renewal')
            self.assertNotIn('channel',parse_extraction(result,message)[1],message)
    def test_self_not_merely_companion(self):
        for message in ['我在北京签注，本人到现住地所属派出所现场办。','本人办理居住证。','我现在只了解网上签注的上传材料和办理步骤，本人操作。']:
            self.assertIs(explicit_self_application(message)['value'],False)
        for message in ['如果本人办理，要带什么？','不是本人办理','本人陪同孩子办理','本人到现场，监护人代办','我帮母亲办，本人到现场','是否本人办理？']:
            self.assertIsNone(explicit_self_application(message),message)
    def test_pending_proxy_full_question_replaces_topics(self):
        message='我现在只了解网上签注的上传材料和办理步骤，本人操作。'
        state=Conversation(facts={'city':'北京市','matter':'endorsement','address_changed':False,'channel':'offline'},topics=['materials','fees','processing_time'],pending_slot='proxy',last_question='旧材料费用时限')
        model=FakeModel([extraction(message,{},['materials','fees','processing_time'])])
        response=DialogueEngine(model,FakeRetriever(),True).respond(state,message)
        self.assertEqual(set(state.topics),{'materials','procedure'})
        self.assertFalse(state.facts['proxy']);self.assertEqual(state.facts['channel'],'online')
        self.assertEqual(set(response['unresolved_topics']),{'materials','procedure'})
        self.assertNotIn('fees',response['topic_results']);self.assertNotIn('processing_time',response['topic_results'])
    def test_closed_self_reply_keeps_old_questions(self):
        message='本人办理'
        result=explicit_updates(extraction(message),message,'proxy','endorsement')
        self.assertEqual(result['requested_topics'],[])
    def test_draft_currency_claim_triggers_bounded_repair(self):
        class CurrencyModel(FakeModel):
            def __init__(self,always_bad=False):super().__init__([]);self.generated=0;self.always_bad=always_bad
            def complete_json(self,system,payload,max_tokens):
                self.calls.append(payload)
                if 'sources' not in payload:return extraction(payload['message'],{'city':'北京市','matter':'address_change'},['fees'])
                self.generated+=1;s=payload['sources'][0]
                text='按现行规定，不收费。' if self.always_bad or self.generated==1 else '按收录资料，不收费。'
                return {'items':[{'text':text,'evidence':[{'source_id':s['source_id'],'passage_id':s['passages'][0]['passage_id']}]}]}
        model=CurrencyModel();response=DialogueEngine(model,FakeRetriever(),True).respond(Conversation(),'北京居住证地址变更工本费多少？')
        self.assertEqual(model.generated,2);self.assertNotIn('现行规定',response['answer'])
        with self.assertRaises(ModelResponseError):DialogueEngine(CurrencyModel(True),FakeRetriever(),True).respond(Conversation(),'北京居住证地址变更工本费多少？')
if __name__=='__main__':unittest.main()
