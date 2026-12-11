"""Refresh current coverage reports after integrity checks, preserving prior reports."""
import argparse
import json
from pathlib import Path
from runtime_paths import ROOT,configure_runtime
configure_runtime()
from evidence_audit import collect,fingerprint
from catalog import atomic,digest

REPORTS=('evaluation/knowledge_coverage.json','evaluation/business_coverage.json',
         'docs/资料缺口清单.md','docs/业务覆盖盘点.md')

def refresh(output,root=ROOT):
    root=Path(root).resolve()
    folder=Path(output)
    folder=(root/folder).resolve() if not folder.is_absolute() else folder.resolve()
    if not folder.is_relative_to(root) or folder==root:
        raise ValueError('Output must stay inside project')
    # Exclusive creation prevents replacing a previous maintenance run.
    folder.mkdir(parents=True,exist_ok=False)
    before=collect(root)
    atomic(folder/'audit_before.json',before)
    result=dict(status='integrity_error',grants_approval=False,
                model_called=False,database_access=False,official_sites_fetched=False,
                baseline_updated=False,reports_refreshed=False)
    if before['integrity_errors']:
        result['integrity_errors']=before['integrity_errors']
        atomic(folder/'receipt.json',result)
        return 3,result
    previous={}
    for name in REPORTS:
        path=root/name
        if path.exists():
            data=path.read_bytes();previous[name]=digest(data)
            dest=folder/'before'/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
    result['previous_report_sha256']=previous
    try:
        from build_coverage import build as coverage
        from build_business_coverage import build as business
        # Builders write only their existing current-report outputs.
        coverage(root);business(root)
        after=collect(root)
        atomic(folder/'audit_after.json',after)
        if fingerprint(before)!=fingerprint(after):
            result.update(status='inputs_changed_during_refresh',review_required=True)
            code=2
        else:
            result.update(status='refreshed',reports_refreshed=True,counts=after['counts'],
                          active_pointer_unchanged=True)
            code=0
        output_hashes={}
        for name in REPORTS:
            path=root/name;data=path.read_bytes();output_hashes[name]=digest(data)
            dest=folder/'after'/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
        result['current_report_sha256']=output_hashes
    except Exception as exc:
        result.update(status='generation_failed',error_type=type(exc).__name__,
                      recovery='Inspect current reports and saved before/ copies; no automatic rollback was performed')
        code=3
    atomic(folder/'receipt.json',result)
    return code,result

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path,help='New project directory for before/after records')
    args=parser.parse_args(argv)
    code,result=refresh(args.output)
    print(json.dumps(result,ensure_ascii=False))
    return code

if __name__=='__main__':raise SystemExit(main())
