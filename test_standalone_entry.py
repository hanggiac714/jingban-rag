import configparser
from pathlib import Path
import tempfile
import unittest
from deployment.standalone import environment, initialize, check, command, SETTINGS


class StandaloneEntryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'config').mkdir()
        (self.root/SETTINGS).write_text('[project]\nmodels_dir=models\n',encoding='utf-8')
        (self.root/'config/connections.example.ini').write_text('[llm]\napi_key=\n[milvus]\ndatabase=REPLACE_WITH_EXISTING_DATABASE\n',encoding='utf-8')

    def test_init_preserves_existing_credentials(self):
        self.assertTrue(initialize(self.root)['created'])
        target=self.root/'config/connections.local.ini'
        target.write_text('private config',encoding='utf-8')
        self.assertTrue(initialize(self.root)['existing_config_preserved'])
        self.assertEqual(target.read_text(),'private config')

    def test_environment_never_reads_inherited_course_config(self):
        env=environment(self.root,{'BEIJING_GUIDE_COURSE_CONFIG':'old-private.ini','BEIJING_GUIDE_SETTINGS':'old.ini'})
        self.assertEqual(env['BEIJING_GUIDE_COURSE_CONFIG'],str(self.root/'config/connections.local.ini'))
        self.assertEqual(env['BEIJING_GUIDE_SETTINGS'],str(self.root/SETTINGS))

    def test_missing_and_placeholder_credentials_are_reported_without_values(self):
        initialize(self.root)
        result=check(self.root,{})
        self.assertIn('llm.api_key',result['missing_connection_fields'])
        self.assertIn('milvus.database',result['missing_connection_fields'])
        self.assertNotIn('REPLACE_WITH_EXISTING_DATABASE',str(result))

    def test_project_environment_can_supply_all_connection_values(self):
        env={v:'PRIVATE_VALUE' for v in ['BEIJING_GUIDE_LLM_API_KEY','BEIJING_GUIDE_LLM_BASE_URL','BEIJING_GUIDE_LLM_MODEL','BEIJING_GUIDE_MILVUS_URI','BEIJING_GUIDE_MILVUS_DATABASE','BEIJING_GUIDE_MYSQL_HOST','BEIJING_GUIDE_MYSQL_USER','BEIJING_GUIDE_MYSQL_PASSWORD']}
        result=check(self.root,env)
        self.assertFalse(result['missing_connection_fields'])
        self.assertNotIn('PRIVATE_VALUE',str(result))

    def test_build_and_migrate_are_separate_explicit_actions(self):
        self.assertIn('index_expansion.py',command('build-index')[-1])
        self.assertEqual(command('migrate')[-1],'migrate')
        self.assertNotIn('--activate',command('build-index'))

    def test_server_keeps_development_gate_and_requested_port(self):
        cmd=command('serve',18095)
        self.assertIn('--include-drafts',cmd)
        self.assertEqual(cmd[-2:],['--port','18095'])


if __name__=='__main__': unittest.main()
