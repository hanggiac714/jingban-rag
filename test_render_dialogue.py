import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from runtime_paths import ROOT
from render_dialogue import render
from semantic_review import prepare

class RenderDialogueTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='render-dialogue-');self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name);self.output=self.home/'reading.html'
        for name in ('cases.jsonl','freeze.json','report.json'):
            (self.home/name).write_bytes((ROOT/'evaluation/dialogue_v2'/name).read_bytes())

    def review(self):
        path=self.home/'checklist.json';value=prepare(self.home,path)
        for row in value['items']:
            row.update(status='reviewed',claim_support=True,critical_facts=True,severe_errors=False,
                reviewer='synthetic_reviewer',reviewer_relationship='developer',notes='合成显示测试，不代表实际语义判断。')
        path.write_text(json.dumps(value),encoding='utf-8');return path

    def test_missing_review_is_visible_and_not_a_pass(self):
        receipt=render(self.home,self.output);page=self.output.read_text(encoding='utf-8')
        self.assertEqual(receipt['structural_exit_code'],0);self.assertEqual(receipt['review_exit_code'],2)
        self.assertIn('尚未提供复核清单',page);self.assertIn('本轮语义复核：待复核',page)
        self.assertIn('<details>',page)

    def test_valid_review_can_be_shown_separately(self):
        result=render(self.home,self.output,self.review());page=self.output.read_text(encoding='utf-8')
        self.assertEqual(result['review_exit_code'],0)
        self.assertIn('复核记录完整且通过',page);self.assertIn('synthetic_reviewer',page)

    def test_stale_review_does_not_display_old_verdict_as_pass(self):
        path=self.review();value=json.loads(path.read_text());value['items'][0]['response_sha256']='0'*64
        path.write_text(json.dumps(value),encoding='utf-8')
        self.assertEqual(render(self.home,self.output,path)['review_exit_code'],3)
        page=self.output.read_text(encoding='utf-8');self.assertNotIn('synthetic_reviewer',page)
        self.assertIn('清单无效，不能使用',page)

    def test_untrusted_answer_is_escaped(self):
        path=self.home/'report.json';value=json.loads(path.read_text(encoding='utf-8'))
        value['records'][0]['turns'][0]['response']['answer']='<script>alert(1)</script>'
        path.write_text(json.dumps(value),encoding='utf-8')
        render(self.home,self.output);page=self.output.read_text(encoding='utf-8')
        self.assertNotIn('<script>',page);self.assertIn('&lt;script&gt;',page)

    def test_failed_report_remains_failed_in_reading_page(self):
        for name in ('cases.jsonl','freeze.json','report.json'):
            (self.home/name).write_bytes((ROOT/'evaluation/dialogue_v1'/name).read_bytes())
        result=render(self.home,self.output)
        self.assertEqual(result['structural_exit_code'],2)
        self.assertIn('结构检查未通过',self.output.read_text(encoding='utf-8'))

    def test_output_cannot_overwrite_old_page_or_render_invalid_report(self):
        self.output.write_text('keep',encoding='utf-8')
        with self.assertRaises(FileExistsError):render(self.home,self.output)
        self.assertEqual(self.output.read_text(),'keep')
        (self.home/'report.json').write_text('{}',encoding='utf-8')
        with self.assertRaises(ValueError):render(self.home,self.home/'invalid.html')
        self.assertFalse((self.home/'invalid.html').exists())

    def test_render_never_replays_requests_or_changes_report(self):
        before=(self.home/'report.json').read_bytes()
        with patch('requests.Session',side_effect=AssertionError),patch('evaluate_dialogue.run',side_effect=AssertionError):
            result=render(self.home,self.output)
        self.assertEqual(result['model_calls'],0);self.assertEqual(result['database_writes'],0)
        self.assertEqual(before,(self.home/'report.json').read_bytes())

if __name__=='__main__':unittest.main()
