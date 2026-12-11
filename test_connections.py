import tempfile,unittest,sys
from pathlib import Path
from unittest.mock import patch
from connections import llm_connection,milvus_connection,mysql_connection
from settings import load_settings
from runtime_paths import ROOT,configure_runtime
configure_runtime()

class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='connections-');self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'connections.ini'
        self.path.write_text('[llm]\nshangtang_api_key=LEGACY_SECRET\nshangtang_base_url=https://legacy.invalid/v1\nmodel=legacy\n[milvus]\nhost=127.0.0.1\nport=19530\ndatabase_name=legacy_db\n[mysql]\nhost=localhost\nuser=legacy_user\npassword=legacy%password\n',encoding='utf-8')

    def test_legacy_format_is_compatible_without_printing_credentials(self):
        llm=llm_connection(self.path,{});milvus=milvus_connection(self.path,{});mysql=mysql_connection(self.path,{})
        self.assertEqual(llm.model,'legacy');self.assertEqual(milvus.uri,'http://127.0.0.1:19530')
        self.assertEqual(milvus.database,'legacy_db');self.assertEqual(mysql.password,'legacy%password')
        self.assertNotIn('SECRET',repr(llm));self.assertNotIn('password',repr(mysql));self.assertNotIn('legacy.invalid',repr(llm))

    def test_all_services_can_resolve_environment_without_a_config_file(self):
        missing=Path(self.temp.name)/'absent.ini'
        env=dict(BEIJING_GUIDE_LLM_API_KEY='NEW_SECRET',BEIJING_GUIDE_LLM_BASE_URL='https://new.invalid/v1',BEIJING_GUIDE_LLM_MODEL='new',BEIJING_GUIDE_MILVUS_URI='http://127.0.0.1:19531',BEIJING_GUIDE_MILVUS_DATABASE='new_db',BEIJING_GUIDE_MILVUS_TOKEN='TOKEN_SECRET',BEIJING_GUIDE_MYSQL_HOST='127.0.0.1',BEIJING_GUIDE_MYSQL_USER='new_user',BEIJING_GUIDE_MYSQL_PASSWORD='NEW_PASSWORD')
        self.assertEqual(llm_connection(missing,env).model,'new')
        c=milvus_connection(missing,env);self.assertEqual(c.kwargs(3)['token'],'TOKEN_SECRET');self.assertNotIn('TOKEN_SECRET',repr(c))
        self.assertEqual(mysql_connection(missing,env).user,'new_user')

    def test_project_env_precedes_legacy_alias_and_empty_override_is_not_ignored(self):
        env=dict(BEIJING_GUIDE_LLM_API_KEY='PROJECT',SHANGTANG_API_KEY='OLD_ENV')
        self.assertEqual(llm_connection(self.path,env).api_key,'PROJECT')
        env['BEIJING_GUIDE_LLM_API_KEY']=''
        with self.assertRaisesRegex(ValueError,'未配置'):llm_connection(self.path,env)

    def test_explicit_connection_file_and_new_field_names(self):
        self.path.write_text('[llm]\napi_key=LOCAL_SECRET\nbase_url=https://new.invalid/v1\nmodel=new\n',encoding='utf-8')
        c=llm_connection(environ={'BEIJING_GUIDE_CONNECTIONS':str(self.path)})
        self.assertEqual(c.model,'new');self.assertEqual(c.api_key,'LOCAL_SECRET')

    def test_standalone_project_does_not_require_course_paths(self):
        p=Path(self.temp.name)/'project.ini';p.write_text('[project]\nmodels_dir=models\n',encoding='utf-8')
        s=load_settings(p,environ={})
        self.assertEqual(s.course_root,ROOT);self.assertEqual(s.course_config,ROOT/'config/connections.local.ini')
        self.assertEqual(s.python_executable,Path(sys.executable).resolve());self.assertEqual(s.settings_path,p.resolve())

    def test_mysql_invalid_port_has_no_value_in_error(self):
        with self.assertRaisesRegex(ValueError,'MySQL端口无效') as caught:mysql_connection(self.path,{'BEIJING_GUIDE_MYSQL_PORT':'SECRET_AS_PORT'})
        self.assertNotIn('SECRET_AS_PORT',str(caught.exception))

    def test_model_client_uses_project_model_and_key(self):
        from llm_client import JSONModelClient
        env={'BEIJING_GUIDE_LLM_MODEL':'env-model','BEIJING_GUIDE_LLM_API_KEY':'ENV_SECRET','BEIJING_GUIDE_LLM_BASE_URL':'https://env.invalid/v1'}
        with patch.dict('os.environ',env),patch('openai.OpenAI') as factory:
            client=JSONModelClient(self.path)
            self.assertEqual(client.model,'env-model');self.assertEqual(factory.call_args.kwargs['api_key'],'ENV_SECRET')

if __name__=='__main__':unittest.main()
