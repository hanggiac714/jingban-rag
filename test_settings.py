import tempfile
import unittest
from pathlib import Path
from settings import load_settings
from runtime_paths import TEMP_ROOT,ROOT

class SettingsTests(unittest.TestCase):
    def test_retrieval_mode_defaults_to_hybrid_and_is_explicitly_overridden(self):
        self.assertEqual(load_settings(environ={}).retrieval_mode,'hybrid')
        self.assertEqual(load_settings(environ={'BEIJING_GUIDE_RETRIEVAL_MODE':'direct_fields'}).retrieval_mode,'direct_fields')
        with self.assertRaises(ValueError):load_settings(environ={'BEIJING_GUIDE_RETRIEVAL_MODE':'typo'})
    def test_environment_overrides_are_public_paths_and_port(self):
        value=load_settings(environ={'BEIJING_GUIDE_PORT':'8092','BEIJING_GUIDE_MODELS_DIR':'models'})
        self.assertEqual(value.port,8092)
        self.assertEqual(value.models_dir,ROOT/'models')
        self.assertEqual(value.course_config,load_settings(environ={}).course_config)

    def test_missing_file_and_invalid_port_are_rejected(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as directory:
            with self.assertRaises(ValueError):
                load_settings(Path(directory)/'absent.ini',environ={})
        with self.assertRaises(ValueError):
            load_settings(environ={'BEIJING_GUIDE_PORT':'70000'})

    def test_relative_settings_file_is_relative_to_project(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as directory:
            path=Path(directory)/'settings.ini'
            path.write_text('[project]\nmodels_dir = models-fixture\n',encoding='utf-8')
            value=load_settings(environ={'BEIJING_GUIDE_SETTINGS':str(path.relative_to(ROOT))})
            self.assertEqual(value.models_dir,(ROOT/'models-fixture').resolve())
            self.assertEqual(value.settings_path,path.resolve())

if __name__=='__main__':
    unittest.main()
