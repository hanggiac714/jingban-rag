import copy
import json
import unittest
from pathlib import Path

from dialogue import Conversation, DialogueEngine, apply_facts, next_slot, parse_extraction, validate_items, explicit_updates
from llm_client import ModelResponseError

ROOT = Path(__file__).resolve().parent

def extraction(message,updates=None,topics=None,focus=None,action='consult'):
    return {'action':action,'updates':{k:{'value':v,'evidence':message} for k,v in (updates or {}).items()},
            'requested_topics':topics or [],'material_focus':focus}

class FakeModel:
    model = 'test-model'
    def __init__(self, results):
        self.results = list(results)
        self.calls = []
    def complete_json(self,system,payload,max_tokens):
        self.calls.append(payload)
        if 'sources' in payload:
            return {'items':[{'text':'资料中的对应说明。','evidence':[{'source_id':s['source_id'],'quote':s['text'][:35]}]} for s in payload['sources']]}
        return self.results.pop(0)

class FakeRetriever:
    model = None
    def __init__(self):
        self.calls = []
        self.documents = json.loads((ROOT/'draft/documents.json').read_text(encoding='utf-8'))
    def connect(self):
        return self
    def has_published_data(self):
        return False
    def review_sources(self,doc_id):
        return [{'source_id':'R1','title':'待核对资料','url':'https://www.beijing.gov.cn/'}]
    def retrieve(self,query,doc_id,kinds,include_drafts):
        self.calls.append({'query':query,'doc_id':doc_id,'kinds':kinds})
        doc = next(d for d in self.documents if d['doc_id']==doc_id)
        return [dict(source_id='S'+str(i+1),doc_id=doc_id,section_id=s['section_id'],
                     section_kind=s['kind'],title=doc['title'],heading=s['heading'],
                     text=s['text'],url=doc['source_url'],page_date=doc['page_display_date'])
                for i,s in enumerate(s for s in doc['sections'] if s['kind'] in kinds)]

class DialogueTests(unittest.TestCase):
    def test_multiturn_short_answers_keep_matter_and_negative_condition(self):
        messages = ['我在北京要线下签注居住证，需要什么材料？','地址没变','本人办']
        model = FakeModel([
            extraction(messages[0],{'city':'北京市','matter':'endorsement','channel':'offline'},['materials'],'all'),
            extraction(messages[1],{'address_changed':False}),
            extraction(messages[2],{'proxy':False}),
        ])
        retriever = FakeRetriever()
        engine = DialogueEngine(model,retriever,include_drafts=True)
        state = Conversation()
        first = engine.respond(state,messages[0])
        self.assertEqual(first['clarification_field'],'address_changed')
        self.assertEqual(retriever.calls,[])
        second = engine.respond(state,messages[1])
        self.assertEqual(second['clarification_field'],'proxy')
        third = engine.respond(state,messages[2])
        self.assertEqual(third['status'],'answer')
        self.assertFalse(state.facts['address_changed'])
        self.assertFalse(state.facts['proxy'])
        self.assertEqual(state.facts['matter'],'endorsement')
        self.assertEqual(retriever.calls[0]['doc_id'],'BJ002')
        self.assertIn('[1]',third['answer'])

    def test_fee_and_time_query_fetches_both_without_personal_questions(self):
        message = '北京居住证地址变更收费多少、多久能办好？'
        model = FakeModel([extraction(message,{'city':'北京市','matter':'address_change'},['fees','processing_time'])])
        retriever = FakeRetriever()
        result = DialogueEngine(model,retriever,True).respond(Conversation(),message)
        self.assertEqual(result['status'],'answer')
        self.assertEqual(set(retriever.calls[0]['kinds']),{'fees','processing_time'})
        self.assertEqual(len(result['sources']),2)

    def test_changed_matter_resets_previous_case_conditions(self):
        state = Conversation(facts={'city':'北京市','matter':'endorsement','channel':'offline','address_changed':False,'proxy':False},
                             topics=['materials'],last_question='旧问题')
        apply_facts(state,{'matter':'initial'})
        self.assertEqual(state.facts,{'city':'北京市','matter':'initial'})
        self.assertEqual(state.last_question,'')

    def test_invalid_extracted_evidence_does_not_mutate_session(self):
        state = Conversation(facts={'city':'北京市'})
        original = copy.deepcopy(state)
        bad = {'action':'consult','updates':{'proxy':{'value':True,'evidence':'不在用户原话中'}},'requested_topics':[]}
        model = FakeModel([bad,bad])
        with self.assertRaises(ModelResponseError):
            DialogueEngine(model,FakeRetriever(),True).respond(state,'本人办')
        self.assertEqual(state,original)

    def test_other_city_cannot_retrieve_beijing_evidence(self):
        msg = '上海居住证怎么签注？'
        retriever = FakeRetriever()
        result = DialogueEngine(FakeModel([extraction(msg,{'city':'上海市','matter':'endorsement'},['overview'])]),retriever,True).respond(Conversation(),msg)
        self.assertEqual(result['status'],'out_of_scope')
        self.assertEqual(retriever.calls,[])

    def test_progress_request_does_not_fake_personal_lookup(self):
        msg = '帮我查居住证审批到哪一步了'
        retriever = FakeRetriever()
        result = DialogueEngine(FakeModel([extraction(msg,action='progress')]),retriever,True).respond(Conversation(),msg)
        self.assertEqual(result['status'],'unsupported')
        self.assertEqual(retriever.calls,[])

    def test_initial_eligibility_conflict_is_not_resolved_by_model_guess(self):
        msg = '在北京登记卡五个月，能不能申领居住证？'
        retriever = FakeRetriever()
        result = DialogueEngine(FakeModel([extraction(msg,{'city':'北京市','matter':'initial'},['eligibility'])]),retriever,True).respond(Conversation(),msg)
        self.assertEqual(result['status'],'needs_review')
        self.assertTrue(result['sources'])
        self.assertEqual(retriever.calls,[])

    def test_missing_housing_type_is_asked_only_for_materials(self):
        state = Conversation(facts={'city':'北京市','matter':'address_change','permit_valid':True},topics=['materials'])
        self.assertEqual(next_slot(state),'housing_type')
        state.topics = ['fees']
        self.assertIsNone(next_slot(state))

    def test_fake_quote_and_unknown_source_rejected(self):
        sources = [{'source_id':'S1','text':'这是一段已保存的官方资料原文，用于验证引用。'}]
        for sid,quote in [('S1','这是模型编出来的并不存在的原文'),('S999','这是一段已保存的官方资料原文')]:
            with self.assertRaises(ModelResponseError):
                validate_items({'items':[{'text':'回答','evidence':[{'source_id':sid,'quote':quote}]}]},sources)

    def test_nonboolean_and_unrecognized_slots_rejected(self):
        for updates in [{'proxy':'false'},{'passport_number':'123'}]:
            with self.assertRaises(ModelResponseError):
                parse_extraction(extraction('本人办理',updates),'本人办理')

    def test_explicit_offline_endorsement_channel_is_retained(self):
        msg='北京居住证线下签注，本人办，地址没变，要哪些材料？'
        parsed=explicit_updates(extraction(msg,{'matter':'endorsement'}),msg,None)
        self.assertEqual(parse_extraction(parsed,msg)[1]['channel'],'offline')
        hypothetical=explicit_updates(extraction('如果线下签注呢'),'如果线下签注呢',None)
        self.assertNotIn('channel',hypothetical['updates'])

    def test_explicit_validity_omission_recovered_but_hypothesis_not_assumed(self):
        parsed = explicit_updates({'updates':{}},'我在北京，居住证还有效，搬家改地址',None)
        self.assertTrue(parsed['updates']['permit_valid']['value'])
        hypothetical = explicit_updates({'updates':{}},'如果居住证还有效，怎么改地址？',None)
        self.assertNotIn('permit_valid',hypothetical['updates'])

    def test_closed_negative_reply_overrides_wrong_model_boolean(self):
        value = explicit_updates(extraction('地址没变',{'address_changed':True}),'地址没变','address_changed')
        self.assertFalse(value['updates']['address_changed']['value'])

    def test_internal_state_names_cannot_leak_into_user_answer(self):
        sources = [{'source_id':'S1','text':'申请人现住地址未发生变化的，不需提供住所证明。'}]
        with self.assertRaises(ModelResponseError):
            validate_items({'items':[{'text':'因address_changed=false，无需住所证明。',
                'evidence':[{'source_id':'S1','quote':'申请人现住地址未发生变化的，不需提供住所证明。'}]}]},sources)

    def test_invalid_generation_is_repaired_before_returning_to_user(self):
        message='北京居住证地址变更收费多少？'
        class RepairModel(FakeModel):
            def __init__(self):
                super().__init__([extraction(message,{'city':'北京市','matter':'address_change'},['fees'])])
                self.generation_calls=0
            def complete_json(self,system,payload,max_tokens):
                if 'sources' in payload:
                    self.generation_calls+=1
                    if self.generation_calls==1:
                        s=payload['sources'][0]
                        return {'items':[{'text':'因proxy=false，不收费。',
                            'evidence':[{'source_id':s['source_id'],'quote':s['text']}]}]}
                return super().complete_json(system,payload,max_tokens)
        model=RepairModel()
        result=DialogueEngine(model,FakeRetriever(),True).respond(Conversation(),message)
        self.assertEqual(model.generation_calls,2)
        self.assertEqual(result['status'],'answer')
        self.assertNotIn('proxy',result['answer'])

    def test_repeated_invalid_generation_is_not_published_or_committed(self):
        message='北京居住证地址变更收费多少？'
        class AlwaysInvalidModel(FakeModel):
            def __init__(self):
                super().__init__([extraction(message,{'city':'北京市','matter':'address_change'},['fees'])])
                self.generation_calls=0
            def complete_json(self,system,payload,max_tokens):
                if 'sources' in payload:
                    self.generation_calls+=1
                    return {'items':[{'text':'无证据回答','evidence':[{'source_id':'invented','quote':'不存在的原文证据片段'}]}]}
                return super().complete_json(system,payload,max_tokens)
        model=AlwaysInvalidModel()
        state=Conversation()
        with self.assertRaises(ModelResponseError):
            DialogueEngine(model,FakeRetriever(),True).respond(state,message)
        self.assertEqual(model.generation_calls,2)
        self.assertEqual(state,Conversation())

    def test_short_source_requires_complete_quote_not_filler(self):
        sources=[{'source_id':'S1','text':'不收费。'}]
        good={'items':[{'text':'资料说明不收费。','evidence':[{'source_id':'S1','quote':'不收费。'}]}]}
        self.assertEqual(len(validate_items(good,sources)),1)
        good['items'][0]['evidence'][0]['quote']='不收费'
        with self.assertRaises(ModelResponseError):
            validate_items(good,sources)

    def test_online_endorsement_does_not_return_offline_material_checklist(self):
        message='北京线上签注居住证需要提交什么材料？'
        model=FakeModel([extraction(message,{'city':'北京市','matter':'endorsement','channel':'online'},['materials'],'all')])
        result=DialogueEngine(model,FakeRetriever(),True).respond(Conversation(),message)
        self.assertEqual(result['status'],'needs_review')
        self.assertEqual([s['section_kind'] for s in result['sources']],['endorsement_channels'])

    def test_other_station_question_collects_only_relevant_conditions(self):
        state=Conversation(facts={'city':'北京市','matter':'endorsement'},topics=['channels'],last_question='北京能去别的派出所签注吗？')
        self.assertEqual(next_slot(state),'address_changed')
        state.facts['address_changed']=False
        self.assertEqual(next_slot(state),'identity_changed')
        state.facts['identity_changed']=False
        self.assertIsNone(next_slot(state))

    def test_uncertain_validity_retracts_previous_confirmed_value(self):
        message='我不确定居住证是否还有效，改地址要什么材料？'
        state=Conversation(facts={'city':'北京市','matter':'address_change','permit_valid':True},topics=['materials'])
        model=FakeModel([extraction(message,{'permit_valid':True},['materials'],'all')])
        result=DialogueEngine(model,FakeRetriever(),True).respond(state,message)
        self.assertEqual(result['status'],'clarify')
        self.assertEqual(result['clarification_field'],'permit_valid')
        self.assertNotIn('permit_valid',state.facts)

    def test_source_interpretation_is_not_a_personal_eligibility_verdict(self):
        sources=[{'source_id':'S1','text':'申请人身份信息和现住地址均未发生变化，可以按指南办理。'}]
        with self.assertRaises(ModelResponseError):
            validate_items({'items':[{'text':'你符合异地签注条件，可以直接办理。',
                'evidence':[{'source_id':'S1','quote':sources[0]['text']}]}]},sources)

    def test_exact_full_conditional_section_is_valid_evidence(self):
        doc=next(d for d in FakeRetriever().documents if d['doc_id']=='BJ002')
        section=next(s for s in doc['sections'] if s['kind']=='offline_materials')
        paragraph=section['text']
        self.assertGreater(len(paragraph),180)
        result=validate_items({'items':[{'text':'按对应住所情形提供证明材料。',
            'evidence':[{'source_id':'S1','quote':paragraph}]}]},[{'source_id':'S1','text':section['text']}])
        self.assertEqual(len(result),1)

    def test_passage_reference_uses_original_text_not_model_quote(self):
        sources=[{'source_id':'S1','text':'办理条件：\n不收费。'}]
        result=validate_items({'items':[{'text':'不收费。','evidence':[{'source_id':'S1','passage_id':'P2'}]}]},sources)
        self.assertEqual(result[0]['evidence'][0]['quote'],'不收费。')

    def test_invented_passage_id_rejected(self):
        with self.assertRaises(ModelResponseError):
            validate_items({'items':[{'text':'回答','evidence':[{'source_id':'S1','passage_id':'P999'}]}]},[{'source_id':'S1','text':'不收费。'}])

    def test_other_station_answer_explains_source_without_model_verdict(self):
        message='北京居住证可以去别的派出所签注吗？身份信息和地址都没变。'
        model=FakeModel([extraction(message,{'city':'北京市','matter':'endorsement','identity_changed':False,'address_changed':False},['channels'])])
        result=DialogueEngine(model,FakeRetriever(),True).respond(Conversation(),message)
        self.assertEqual(result['status'],'answer')
        self.assertIn('收录指南',result['answer'])
        self.assertNotIn('你符合',result['answer'])
        self.assertEqual(len(model.calls),1)

if __name__=='__main__':
    unittest.main()
