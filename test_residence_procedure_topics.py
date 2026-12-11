import json
import unittest

from dialogue import Conversation, DialogueEngine, explicit_updates
from runtime_paths import ROOT
from residence_parts import repair_residence_procedure_topics
from test_dialogue import FakeModel, FakeRetriever, extraction


class ResidenceProcedureTopicsTests(unittest.TestCase):
    def original_message(self):
        cases = (ROOT/'evaluation/claim_support_v1/cases.jsonl').read_text(encoding='utf-8').splitlines()
        return next(row['messages'][0] for row in map(json.loads, cases) if row['id']=='SUP-001')

    def repair(self, message, topics, matter='endorsement'):
        return explicit_updates(extraction(message, dict(city='北京市', matter=matter), topics), message, None)

    def test_actual_saved_topic_combination_no_longer_blocks_original_flow_question(self):
        message = self.original_message()
        state = Conversation()
        model = FakeModel([extraction(message, dict(city='北京市', matter='endorsement'), ['procedure', 'overview'])])
        retriever = FakeRetriever()
        body = DialogueEngine(model, retriever, True).respond(state, message)
        self.assertEqual(state.topics, ['procedure'])
        self.assertIsNone(state.pending_slot)
        self.assertEqual(body['status'], 'needs_review')
        self.assertIn('RCENTRY2026:procedure', {s['section_id'] for s in body['sources']})
        self.assertIn('不能套用为居住证的领取方法', body['answer'])
        self.assertNotIn('expiry_status', state.facts)
        self.assertEqual(len(model.calls), 1)
        self.assertEqual(retriever.calls, [])

    def test_explicit_personal_eligibility_keeps_expiry_question(self):
        for message in ['北京居住证网上签注流程是什么，我现在能签注吗？',
                        '北京居住证网上签注步骤是什么，需要满足什么条件？',
                        '北京居住证网上签注步骤是什么，是否可以办理？']:
            with self.subTest(message=message):
                state = Conversation()
                model = FakeModel([extraction(message, dict(city='北京市', matter='endorsement'), ['procedure', 'overview', 'eligibility'])])
                body = DialogueEngine(model, FakeRetriever(), True).respond(state, message)
                self.assertEqual(body['status'], 'clarify')
                self.assertEqual(body['clarification_field'], 'expiry_status')

    def test_explicit_overview_or_materials_not_removed(self):
        for message in ['介绍一下北京居住证网上签注整体流程。',
                        '北京居住证网上签注步骤和材料清单是什么？',
                        '北京居住证签注流程、资格和费用全部介绍一下。']:
            self.assertIn('overview', self.repair(message, ['procedure', 'overview'])['requested_topics'])

    def test_other_requested_fields_survive_narrow_overview_repair(self):
        message = '北京居住证网上签注步骤是什么，收费多少？'
        self.assertEqual(self.repair(message, ['procedure', 'overview', 'fees'])['requested_topics'], ['procedure', 'fees'])

    def test_explicit_eligibility_topic_keeps_personal_condition_gate(self):
        message = self.original_message()
        value = self.repair(message, ['procedure', 'overview', 'eligibility'])
        self.assertIn('eligibility', value['requested_topics'])

    def test_other_document_families_and_broad_questions_keep_topics(self):
        for message, matter in [('北京护照网上补发流程是什么？', 'passport_replacement'),
                                ('北京居住证网上签注怎么办理？', 'endorsement')]:
            result = dict(requested_topics=['procedure', 'overview'])
            repair_residence_procedure_topics(result, message, matter)
            self.assertEqual(result['requested_topics'], ['procedure', 'overview'])

    def test_condition_only_followup_does_not_clear_previous_topics(self):
        message = '还没过期'
        value = explicit_updates(extraction(message), message, 'expiry_status', 'endorsement')
        self.assertEqual(value['requested_topics'], [])


if __name__ == '__main__':
    unittest.main()
