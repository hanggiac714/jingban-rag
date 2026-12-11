"""Resolve private connections without logging values; legacy config remains optional."""
import configparser,os
from dataclasses import dataclass,field
from pathlib import Path
from settings import SETTINGS

def config(path=None,environ=None):
    env=os.environ if environ is None else environ
    selected=Path(path or env.get('BEIJING_GUIDE_CONNECTIONS') or SETTINGS.course_config)
    if not selected.is_absolute():
        from runtime_paths import ROOT
        selected=ROOT/selected
    parser=configparser.ConfigParser(interpolation=None);parser.read(selected,encoding='utf-8')
    return parser,env

def value(parser,env,name,section,keys,default=None,aliases=()):
    for key in (name,*aliases):
        if key in env:return env[key]
    for key in keys:
        if parser.has_option(section,key):return parser.get(section,key)
    return default

def required(v,label):
    if not v:raise ValueError(label+'未配置')
    return v

@dataclass(frozen=True)
class LLMConnection:
    api_key:str=field(repr=False)
    base_url:str=field(repr=False)
    model:str

def llm_connection(path=None,environ=None):
    p,e=config(path,environ)
    get=lambda name,keys,aliases=():value(p,e,'BEIJING_GUIDE_LLM_'+name,'llm',keys,aliases=aliases)
    return LLMConnection(required(get('API_KEY',('api_key','shangtang_api_key'),('SHANGTANG_API_KEY',)),'生成模型密钥'),required(get('BASE_URL',('base_url','shangtang_base_url'),('SHANGTANG_BASE_URL',)),'生成模型地址'),required(get('MODEL',('model',)),'生成模型名称'))

@dataclass(frozen=True)
class MilvusConnection:
    uri:str=field(repr=False)
    database:str
    token:str=field(default='',repr=False)
    def kwargs(self,timeout):
        return dict(uri=self.uri,db_name=self.database,timeout=timeout,**({'token':self.token} if self.token else {}))

def milvus_connection(path=None,environ=None):
    p,e=config(path,environ)
    uri=value(p,e,'BEIJING_GUIDE_MILVUS_URI','milvus',('uri',))
    if uri is None:
        host=value(p,e,'BEIJING_GUIDE_MILVUS_HOST','milvus',('host',))
        port=value(p,e,'BEIJING_GUIDE_MILVUS_PORT','milvus',('port',),'19530')
        uri='http://'+host+':'+str(port) if host else None
    db=value(p,e,'BEIJING_GUIDE_MILVUS_DATABASE','milvus',('database','database_name'))
    token=value(p,e,'BEIJING_GUIDE_MILVUS_TOKEN','milvus',('token',),'')
    return MilvusConnection(required(uri,'Milvus地址'),required(db,'Milvus命名空间'),token)

@dataclass(frozen=True)
class MySQLConnection:
    host:str=field(repr=False)
    port:int
    user:str=field(repr=False)
    password:str=field(repr=False)

def mysql_connection(path=None,environ=None):
    p,e=config(path,environ)
    get=lambda name,default=None:value(p,e,'BEIJING_GUIDE_MYSQL_'+name.upper(),'mysql',(name,),default)
    password=get('password')
    if password is None:raise ValueError('MySQL密码未配置')
    try:port=int(get('port','3306'))
    except (ValueError,TypeError):raise ValueError('MySQL端口无效') from None
    if not 1<=port<=65535:raise ValueError('MySQL端口无效')
    return MySQLConnection(required(get('host'),'MySQL地址'),port,required(get('user'),'MySQL用户'),password)
