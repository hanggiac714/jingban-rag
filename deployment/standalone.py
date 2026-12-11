"""Portable local setup/check/build/migrate/serve entry. Never uses legacy config."""
import argparse
import configparser
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = 'config/standalone.example.ini'
CONNECTIONS = 'config/connections.local.ini'


def environment(root, inherited=None):
    env = dict(os.environ if inherited is None else inherited)
    env['BEIJING_GUIDE_SETTINGS'] = str(root / SETTINGS)
    env['BEIJING_GUIDE_CONNECTIONS'] = str(root / CONNECTIONS)
    # Do not inherit the developer's original course paths/configuration.
    env['BEIJING_GUIDE_COURSE_ROOT'] = str(root)
    env['BEIJING_GUIDE_COURSE_CONFIG'] = str(root / CONNECTIONS)
    env['BEIJING_GUIDE_PYTHON_EXECUTABLE'] = sys.executable
    return env


def initialize(root):
    target = root / CONNECTIONS
    if target.exists():
        return dict(created=False, existing_config_preserved=True)
    # Exclusive creation: preserve credentials even under concurrent init calls.
    with target.open('x', encoding='utf-8') as stream:
        stream.write((root / 'config/connections.example.ini').read_text(encoding='utf-8'))
    return dict(created=True, next='Fill config/connections.local.ini locally; do not send credentials in chat')


def check(root, env):
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(root / CONNECTIONS, encoding='utf-8-sig')
    fields = [
        ('llm', 'api_key', 'BEIJING_GUIDE_LLM_API_KEY'),
        ('llm', 'base_url', 'BEIJING_GUIDE_LLM_BASE_URL'),
        ('llm', 'model', 'BEIJING_GUIDE_LLM_MODEL'),
        ('milvus', 'uri', 'BEIJING_GUIDE_MILVUS_URI'),
        ('milvus', 'database', 'BEIJING_GUIDE_MILVUS_DATABASE'),
        ('mysql', 'host', 'BEIJING_GUIDE_MYSQL_HOST'),
        ('mysql', 'user', 'BEIJING_GUIDE_MYSQL_USER'),
        ('mysql', 'password', 'BEIJING_GUIDE_MYSQL_PASSWORD'),
    ]
    missing = []
    for section, key, variable in fields:
        value = env.get(variable, parser.get(section, key, fallback='')).strip()
        if not value or value in {'CHANGE_ME', 'REPLACE_WITH_EXISTING_DATABASE'}:
            missing.append(section + '.' + key)
    models = Path(env.get('BEIJING_GUIDE_MODELS_DIR', 'models'))
    if not models.is_absolute():
        models = root / models
    return dict(
        missing_connection_fields=missing,
        model_directory_exists=(models / 'bge-m3').is_dir(),
        settings_exists=(root / SETTINGS).is_file(),
        active_index_exists=(root / 'run/active_index.json').is_file(),
        network_checked=False, credentials_disclosed=False,
        note='Local preparation only; use doctor --live after building an index and migrating MySQL',
    )


def command(action, port=None):
    if action == 'build-index':
        return [sys.executable, '-X', 'utf8', str(ROOT / 'index_expansion.py')]
    args = {'doctor': ['doctor', '--live'], 'migrate': ['migrate'],
            'serve': ['serve', '--include-drafts']}[action]
    if action == 'serve' and port is not None:
        args += ['--port', str(port)]
    return [sys.executable, '-X', 'utf8', str(ROOT / 'manage.py'), *args]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['init', 'check', 'doctor', 'build-index', 'migrate', 'serve'])
    p.add_argument('--port', type=int)
    args = p.parse_args()
    if args.port is not None and (args.action != 'serve' or not 1 <= args.port <= 65535):
        p.error('--port is only valid for serve and must be 1..65535')
    env = environment(ROOT)
    if args.action == 'init':
        print(json.dumps(initialize(ROOT), ensure_ascii=False)); return 0
    report = check(ROOT, env)
    if args.action == 'check':
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2 if report['missing_connection_fields'] or not report['model_directory_exists'] or not report['settings_exists'] else 0
    if report['missing_connection_fields'] or not report['model_directory_exists']:
        print(json.dumps(dict(error='Local configuration incomplete', preparation=report), ensure_ascii=False))
        return 2
    return subprocess.call(command(args.action, args.port), cwd=ROOT, env=env)


if __name__ == '__main__':
    raise SystemExit(main())
