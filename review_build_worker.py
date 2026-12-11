"""Persistent background build worker; never activates an index."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import subprocess
import sys
from catalog import read,atomic
from review_management import ReviewManager

def main(job_id):
    manager=ReviewManager(); path=manager.job_path(job_id); job=read(path)
    if job['state']!='queued': return
    log=path.with_suffix('.log')
    try:
        manager.catalog.verify_release('catalog/releases/'+job['candidate_id']+'/release.json')
        job.update(state='running',message='正在构建并校验索引；活动版本保持不变')
        atomic(path,job)
        with log.open('w',encoding='utf-8') as output:
            result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'index_expansion.py'),'--release','catalog/releases/'+job['candidate_id']+'/release.json'],
                cwd=ROOT,stdout=output,stderr=subprocess.STDOUT,timeout=1800,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode!=0: raise RuntimeError('构建命令失败')
        report=manager.staged(job['candidate_id'])
        job.update(state='succeeded',collection=report['collection'],message='构建及本地文件校验通过，尚未切换；切换时会再次检查Milvus实际行数')
    except Exception as exc:
        job.update(state='failed',message='构建或校验失败，活动索引未切换',error_type=type(exc).__name__)
    atomic(path,job)

if __name__=='__main__': main(sys.argv[1])
