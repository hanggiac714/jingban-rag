"""Identify startup Python sources; not a signature or provider/environment attestation."""
import hashlib,json
from pathlib import Path
from runtime_paths import ROOT

def code_digest(files):
    code={name:value for name,value in files.items() if '/' not in name and '\\' not in name and name.endswith('.py')}
    if not code:raise ValueError('No Python sources in identity')
    return hashlib.sha256(json.dumps(code,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def source_hashes(root):
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(root).glob('*.py'))}

class RuntimeCodeIdentity:
    def __init__(self,root=ROOT):
        self.root=Path(root)
        self.startup_code_sha256=code_digest(source_hashes(self.root))
    def status(self):
        try:disk=code_digest(source_hashes(self.root))
        except (OSError,ValueError):disk=None
        return dict(schema_version=1,startup_code_sha256=self.startup_code_sha256,
            disk_code_sha256=disk,code_matches_disk=disk==self.startup_code_sha256)

# Captured at module import in this process, not recalculated by each health request.
PROCESS_CODE=RuntimeCodeIdentity()

class RuntimeIdentityError(ValueError):pass

def require_runtime_identity(frozen,health):
    identity=health.get('runtime_identity')
    if not isinstance(identity,dict) or identity.get('schema_version')!=1:
        raise RuntimeIdentityError('runtime_code_identity_missing_restart_required')
    expected=code_digest(frozen['inputs']['files'])
    if identity.get('code_matches_disk') is not True:
        raise RuntimeIdentityError('runtime_code_changed_restart_required')
    if identity.get('startup_code_sha256')!=expected or identity.get('disk_code_sha256')!=expected:
        raise RuntimeIdentityError('runtime_code_differs_from_frozen_version')
    return expected
