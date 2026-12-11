"""Central public configuration. Secrets remain in the existing model config/env."""
import configparser
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from runtime_paths import ROOT

@dataclass(frozen=True)
class Settings:
    course_root: Path
    course_config: Path
    models_dir: Path
    python_executable: Path
    port: int
    session_backend: str = 'memory'
    mysql_database: str = 'beijing_guide_dev'
    retrieval_mode: str = 'hybrid'
    settings_path: Path | None = None

def load_settings(path=None,environ=None):
    env=os.environ if environ is None else environ
    path=Path(path or env.get('BEIJING_GUIDE_SETTINGS',ROOT/'config/project.ini')).expanduser()
    if not path.is_absolute():
        path=ROOT/path
    config=configparser.ConfigParser(interpolation=None)
    if not config.read(path,encoding='utf-8'):
        raise ValueError('找不到项目路径配置：'+str(path))
    def value(name):
        defaults=dict(course_root=str(ROOT),course_config=str(ROOT/'config/connections.local.ini'),models_dir=str(ROOT/'models'),python_executable=sys.executable,port='8091')
        return env.get('BEIJING_GUIDE_'+name.upper()) or config.get('project',name,fallback=defaults.get(name))
    def local_path(name):
        selected=Path(value(name)).expanduser()
        return (selected if selected.is_absolute() else ROOT/selected).resolve()
    port=int(value('port'))
    if not 1<=port<=65535:
        raise ValueError('项目端口必须在1到65535之间')
    backend=env.get('BEIJING_GUIDE_SESSION_BACKEND') or config.get('project','session_backend',fallback='memory')
    if backend not in {'mysql','memory'}:
        raise ValueError('会话存储仅支持mysql或memory')
    database=env.get('BEIJING_GUIDE_MYSQL_DATABASE') or config.get('project','mysql_database',fallback='beijing_guide_dev')
    retrieval_mode=env.get('BEIJING_GUIDE_RETRIEVAL_MODE') or config.get('project','retrieval_mode',fallback='hybrid')
    if retrieval_mode not in {'hybrid','direct_fields'}:
        raise ValueError('取证模式仅支持hybrid或direct_fields')
    return Settings(**{name:local_path(name) for name in ['course_root','course_config','models_dir','python_executable']},
                    port=port,session_backend=backend,mysql_database=database,retrieval_mode=retrieval_mode,settings_path=path.resolve())

SETTINGS=load_settings()
