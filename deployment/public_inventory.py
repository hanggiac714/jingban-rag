"""Generate a review-only public-file inventory. Never exports or uploads files."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
DIRECTORIES=('web','requirements','migrations','draft','candidates','evidence','text','review','index','docs')
EXCLUDED_PARTS={'.git','.venv','.venv-eval','__pycache__','cache','models','run','incoming','imports'}
TEXT_SUFFIXES={'.py','.md','.txt','.ini','.json','.jsonl','.js','.cjs','.css','.html','.ps1','.yml','.yaml','.sql'}
SECRET=re.compile(r'(?i)(?:sk-[a-z0-9_-]{20,}|(?:api[_-]?key|password|secret|token)\s*[=:]\s*[\x22\x27]?[^\s\x22\x27]{20,})')
HOST_PATH=re.compile(r'(?i)(?:[c-z]:[\\/](?:users|edurag|rag2|soft)[\\/])')


def candidates(root):
    selected=set(root.glob('*.py'))
    selected.update(root/name for name in ['README.md','README.development.md','requirements.txt','.gitignore'])
    selected.update(root/'config'/name for name in ['connections.example.ini','standalone.example.ini'])
    selected.update(root/'deployment'/name for name in ['standalone.py','public_inventory.py'])
    for name in DIRECTORIES:
        folder=root/name
        if not folder.exists() or folder.is_symlink() or folder.is_junction():continue
        # Do not follow junctions or symbolic links into private directories.
        import os
        for base,dirs,files in os.walk(folder,followlinks=False):
            dirs[:]=[d for d in dirs if d not in EXCLUDED_PARTS and not (Path(base)/d).is_symlink() and not (Path(base)/d).is_junction()]
            selected.update(Path(base)/f for f in files)
    return sorted(p for p in selected if p.is_file() and not p.is_symlink() and not p.name.endswith('.local.ini') and p.suffix not in {'.pyc','.bin','.pt','.safetensors','.zip','.pdf','.docx'})


def inspect(root):
    rows=[];findings=[]
    for p in candidates(root):
        relative=p.relative_to(root).as_posix()
        raw=p.read_bytes()
        rows.append(dict(path=relative,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
        if len(raw)>5*1024*1024:
            findings.append(dict(path=relative,kind='large_file_requires_review'));continue
        if p.suffix in TEXT_SUFFIXES:
            try:text=raw.decode('utf-8-sig')
            except UnicodeDecodeError:
                findings.append(dict(path=relative,kind='non_utf8_requires_review'));continue
            for number,line in enumerate(text.splitlines(),1):
                if SECRET.search(line):findings.append(dict(path=relative,line=number,kind='possible_secret_or_test_fixture'))
                if HOST_PATH.search(line):findings.append(dict(path=relative,line=number,kind='machine_specific_path'))
    # Historical API prompts/results remain excluded until explicitly curated.
    return dict(mode='review_only',public_release_approved=False,git_history_scanned=False,
                file_count=len(rows),total_bytes=sum(r['bytes'] for r in rows),files=rows,findings=findings,
                excluded=['private configs','models and caches','runtime data','uploads/imports','all evaluation runs pending curation'],
                limitations=['Heuristic scan may miss credentials and personal data; findings can be synthetic fixtures.',
                             'Source and dependency licenses require human review.',
                             'README links into excluded evaluation folders need a curated evidence bundle before publication.'])


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);args=p.parse_args()
    result=inspect(ROOT)
    with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    counts={kind:sum(r['kind']==kind for r in result['findings']) for kind in {r['kind'] for r in result['findings']}}
    print(json.dumps(dict(file_count=result['file_count'],total_bytes=result['total_bytes'],findings=counts,public_release_approved=False),ensure_ascii=False))


if __name__=='__main__':main()
