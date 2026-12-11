import json
import unittest
from runtime_paths import ROOT
from catalog import Catalog
from dialogue import Conversation,DialogueEngine,next_slot,apply_facts,sections_for,explicit_updates,parse_extraction
from test_dialogue import FakeModel,FakeRetriever,extraction
from llm_client import ModelResponseError

class OutboundRetriever(FakeRetriever):
    def __init__(self):
        super().__init__()
        self.documents={d['doc_id']:d for d in json.loads((ROOT/'candidates/outbound/documents.json').read_text(encoding='utf-8'))}
    def retrieve(self,query,doc_id,kinds,include_drafts):
        self.calls.append(dict(doc_id=doc_id,kinds=kinds))
        d=self.documents[doc_id]
        return [dict(source_id=f'S{i+1}',doc_id=doc_id,section_id=s['section_id'],section_kind=s['kind'],title=d['title'],heading=s['heading'],text=s['text'],url=d['source_url'],page_date=d['page_display_date']) for i,s in enumerate(s for s in d['sections'] if s['kind'] in kinds)]

class OutboundTests(unittest.TestCase):
    def test_incomplete_minor_generation_gets_exact_original_conditional_clauses(self):
        msg='北京，14岁普通内地居民首次办护照材料'
        state=Conversation()
        model=FakeModel([extraction(msg,{'city':'北京市'},['materials'])])
        response=DialogueEngine(model,OutboundRetriever(),True).respond(state,msg)
        self.assertEqual(response['status'],'answer')
        for term in ('监护','陪同','复印件','2019','免'):self.assertIn(term,response['answer'])
        self.assertEqual(len(model.calls),1)

    def test_literal_routing_repairs_model_omission_and_document_specific_damage(self):
        for phrase,expected in [('护照损坏','passport_replacement'),('港澳通行证损坏','hk_renewal'),('港澳通行证过期','hk_initial'),('护照快到期换发','passport_renewal')]:
            msg='在北京，30岁普通内地居民，'+phrase+'，需要什么材料'
            facts=parse_extraction(explicit_updates(extraction(msg),msg,None),msg)[1]
            self.assertEqual(facts['matter'],expected)
            self.assertFalse(facts['age_under16'])
            self.assertEqual(facts['applicant_group'],'ordinary')
        msg='普通护照需要什么材料'
        facts=parse_extraction(explicit_updates(extraction(msg),msg,None),msg)[1]
        self.assertEqual(facts['matter'],'passport_service')
        self.assertNotIn('applicant_group',facts)
        self.assertNotIn('age_under16',facts)
        guessed=extraction(msg,{'matter':'passport_initial','outbound_operation':'initial'})
        self.assertEqual(parse_extraction(explicit_updates(guessed,msg,None),msg)[1]['matter'],'passport_service')
        self.assertEqual(parse_extraction(explicit_updates(guessed,msg,None,'passport_replacement'),msg)[1]['matter'],'passport_replacement')
    def test_source_completeness_and_integrity(self):
        docs=list(OutboundRetriever().documents.values())
        chunks=[json.loads(s) for s in (ROOT/'candidates/outbound/sections.jsonl').read_text(encoding='utf-8').splitlines()]
        Catalog().validate(docs,chunks)
        self.assertEqual((len(docs),len(chunks)),(7,41))
        self.assertEqual(len({d['source_url'] for d in docs}),7)
        for d in docs:
            self.assertFalse(d['production_ready'])
            self.assertEqual(d['archive_status'],'unverified')
            if d['doc_id']!='OUTBOUND':self.assertEqual({s['kind'] for s in d['sections']} & {'eligibility','materials','fees','processing_time','validity','delivery'},{'eligibility','materials','fees','processing_time','validity','delivery'})

    def test_six_matter_routes_use_own_source(self):
        for matter,sid in [('passport_initial','PP001'),('passport_renewal','PP002'),('passport_replacement','PP003'),('hk_initial','HM001'),('hk_renewal','HM002'),('hk_replacement','HM003')]:
            with self.subTest(matter=matter):
                msg='北京办理这项证件费用多少'
                r=OutboundRetriever()
                response=DialogueEngine(FakeModel([extraction(msg,{'city':'北京市','matter':matter},['fees'])]),r,True).respond(Conversation(),msg)
                self.assertEqual(response['status'],'answer')
                self.assertEqual({s['doc_id'] for s in response['sources']},{sid})
                self.assertEqual(r.calls[0]['kinds'],['fees'])

    def test_refining_operation_preserves_original_question_and_conditions(self):
        state=Conversation(facts={'city':'北京市','matter':'passport_service','age_under16':True},topics=['materials'],last_question='护照材料',pending_slot='outbound_operation')
        apply_facts(state,{'outbound_operation':'initial'})
        self.assertEqual(state.facts['matter'],'passport_initial')
        self.assertTrue(state.facts['age_under16'])
        self.assertEqual(state.topics,['materials'])
        self.assertEqual(next_slot(state),'applicant_group')
        apply_facts(state,{'matter':'hk_replacement'})
        self.assertEqual(state.facts,{'city':'北京市','matter':'hk_replacement'})

    def test_only_necessary_clarifications(self):
        s=Conversation(facts={'city':'北京市','matter':'passport_initial'},topics=['fees'])
        self.assertIsNone(next_slot(s))
        s.topics=['processing_time'];self.assertEqual(next_slot(s),'hukou')
        s.topics=['materials'];self.assertEqual(next_slot(s),'age_under16')
        s.facts['age_under16']=False;self.assertEqual(next_slot(s),'applicant_group')
        s.facts['applicant_group']='ordinary';self.assertIsNone(next_slot(s))
        self.assertEqual(sections_for(s),['materials'])

    def test_operation_input_is_consumed_when_refining_both_document_families(self):
        for family in ('passport','hk'):
            state=Conversation(facts={'city':'北京市','matter':family+'_service','age_under16':False},topics=['procedure'])
            apply_facts(state,{'outbound_operation':'renewal'})
            self.assertEqual(state.facts,{'city':'北京市','matter':family+'_renewal','age_under16':False})
            self.assertEqual(state.topics,['procedure'])

    def test_concrete_matter_wins_over_conflicting_alias_and_heals_old_session(self):
        state=Conversation(facts={'city':'北京市','matter':'passport_renewal','outbound_operation':'initial','hukou':'beijing'})
        apply_facts(state,{})
        self.assertEqual(state.facts,{'city':'北京市','matter':'passport_renewal','hukou':'beijing'})
        apply_facts(state,{'outbound_operation':'initial','outbound_document_valid':False})
        self.assertEqual(state.facts['matter'],'passport_renewal')
        self.assertNotIn('outbound_operation',state.facts)
        self.assertFalse(state.facts['outbound_document_valid'])

    def test_guessed_operation_does_not_bypass_generic_matter_clarification(self):
        msg='普通护照需要什么材料'
        guessed=extraction(msg,{'city':'北京市','matter':'passport_initial','outbound_operation':'initial'})
        facts=parse_extraction(explicit_updates(guessed,msg,None),msg)[1]
        state=Conversation()
        apply_facts(state,facts)
        self.assertEqual(state.facts['matter'],'passport_service')
        self.assertEqual(next_slot(state),'outbound_operation')

    def test_pending_operation_reply_keeps_original_question(self):
        state=Conversation(facts={'city':'北京市','matter':'passport_service','age_under16':False},topics=['materials'],pending_slot='outbound_operation',last_question='护照材料')
        msg='换发'
        facts=parse_extraction(explicit_updates(extraction(msg),msg,state.pending_slot,state.facts['matter']),msg)[1]
        apply_facts(state,facts)
        self.assertEqual(state.facts['matter'],'passport_renewal')
        self.assertNotIn('outbound_operation',state.facts)
        self.assertEqual(state.last_question,'护照材料')

    def test_endorsement_does_not_route_to_permit_renewal(self):
        for msg in ['北京港澳通行证续签多少钱','香港旅游签注需要什么材料']:
            self.assertEqual(DialogueEngine(FakeModel([]),OutboundRetriever(),True).respond(Conversation(),msg)['status'],'out_of_scope')

    def test_channels_separate_source_and_partial_topics_explicit(self):
        msg='在北京首次办护照哪里预约，多少钱'
        response=DialogueEngine(FakeModel([extraction(msg,{'city':'北京市','matter':'passport_initial'},['channels','fees'])]),OutboundRetriever(),True).respond(Conversation(),msg)
        self.assertEqual(response['status'],'needs_review')
        self.assertEqual(response['unresolved_topics'],[])
        self.assertEqual({s['doc_id'] for s in response['sources']},{'OUTBOUND','PP001'})
        self.assertEqual(response['topic_results']['fees']['status'],'answer')

    def test_historical_note_is_not_a_fee_requirement(self):
        doc=OutboundRetriever().documents['HM001'];sections={s['kind']:s['text'] for s in doc['sections']}
        self.assertIn('2019年9月13日',sections['historical_note'])
        self.assertNotIn('2019年9月13日',sections['fees'])

if __name__=='__main__':unittest.main()
