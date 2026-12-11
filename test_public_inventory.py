import tempfile
from pathlib import Path
import unittest
from deployment.public_inventory import inspect


class PublicInventoryTests(unittest.TestCase):
    def test_private_files_and_runtime_never_enter_candidates(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for path in ['config/connections.local.ini','config/ragas-judge.local.ini','cache/private.json','run/trace.json','evaluation/raw.json','docs/private.local.ini']:
                p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('DO_NOT_EXPORT',encoding='utf-8')
            (root/'README.md').write_text('public',encoding='utf-8')
            result=inspect(root)
            self.assertEqual([r['path'] for r in result['files']],['README.md'])
            self.assertNotIn('DO_NOT_EXPORT',str(result))

    def test_secret_scan_records_location_without_recording_value(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            value='sk-'+'x'*32
            (root/'app.py').write_text('api_key = '+value,encoding='utf-8')
            result=inspect(root)
            self.assertEqual(result['findings'][0]['kind'],'possible_secret_or_test_fixture')
            self.assertNotIn(value,str(result))
            self.assertFalse(result['public_release_approved'])
            self.assertFalse(result['git_history_scanned'])

    def test_large_files_are_flagged_without_text_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'docs').mkdir()
            (root/'docs/large.txt').write_bytes(b'x'*(5*1024*1024+1))
            result=inspect(root)
            self.assertEqual(result['findings'],[{'path':'docs/large.txt','kind':'large_file_requires_review'}])


if __name__=='__main__':unittest.main()
