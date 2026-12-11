"""Portable static publication checks; never reads local keys or makes network calls."""
from pathlib import Path
import json
import re
import sys
from urllib.parse import unquote

ROOT=Path(__file__).resolve().parents[1]
SKIP={'.git','.venv','.venv-eval','__pycache__','cache','models','node_modules'}
BLOCKED_SUFFIXES={'.pyc','.pyd','.dll','.bin','.pt','.safetensors','.dump','.zip'}


def check(root):
    issues=[];files=[]
    import os
    for current,dirs,names in os.walk(root,followlinks=False):
        dirs[:]=[d for d in dirs if d not in SKIP and not (Path(current)/d).is_symlink()]
        for name in names:
            path=Path(current)/name;relative=path.relative_to(root).as_posix()
            if relative.startswith(('run/','incoming/','imports/')):continue
            files.append(path)
            if name.endswith('.local.ini') or name=='.env' or path.suffix in BLOCKED_SUFFIXES:
                issues.append(dict(path=relative,kind='private_or_binary_file'))
            if path.stat().st_size>10*1024*1024:issues.append(dict(path=relative,kind='large_file'))
            if path.suffix=='.md':
                for target in re.findall(r'\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
                    if '://' in target or target.startswith('#') or target.startswith('mailto:'):continue
                    if not (path.parent/unquote(target.split('#')[0])).exists():
                        issues.append(dict(path=relative,kind='missing_local_link',target=target))
            if path.suffix in {'.py','.ini','.md','.json','.js','.yaml','.yml'}:
                text=path.read_text(encoding='utf-8-sig')
                # Provider-style keys; intentionally avoid flagging variable names.
                if re.search(r'\bsk-[A-Za-z0-9_-]{20,}\b',text):issues.append(dict(path=relative,kind='possible_api_key'))
    config=(root/'config/project.ini').read_text(encoding='utf-8')
    if re.search(r'(?i)[a-z]:[\\/]',config):issues.append(dict(path='config/project.ini',kind='absolute_host_path'))
    return dict(files_checked=len(files),issues=issues,passed=not issues,network_calls=0,
                limitations='Heuristic check; no Git-history, dependency license or complete privacy audit')


if __name__=='__main__':
    result=check(ROOT);print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(0 if result['passed'] else 2)
