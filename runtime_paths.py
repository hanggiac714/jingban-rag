"""Keep this project's controllable temporary files and caches on D:.

Changes are limited to the current Python process and its children; Windows
user/system environment settings and existing model files are not moved.
"""
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEMP_ROOT = ROOT/'run'/'tmp'
CACHE_ROOT = ROOT/'cache'/'runtime'
_configured = False

def configure_runtime():
    global _configured
    paths = {
        'TEMP':TEMP_ROOT,'TMP':TEMP_ROOT,'TMPDIR':TEMP_ROOT,
        'HF_HOME':CACHE_ROOT/'huggingface',
        'HF_HUB_CACHE':CACHE_ROOT/'huggingface'/'hub',
        'TORCH_HOME':CACHE_ROOT/'torch',
        'XDG_CACHE_HOME':CACHE_ROOT/'xdg',
        'NUMBA_CACHE_DIR':CACHE_ROOT/'numba',
        'MPLCONFIGDIR':CACHE_ROOT/'matplotlib',
        'PIP_CACHE_DIR':CACHE_ROOT/'pip',
    }
    if not _configured:
        for key,path in paths.items():
            path.mkdir(parents=True,exist_ok=True)
            os.environ[key] = str(path)
        # tempfile may have already cached the Windows default before import.
        tempfile.tempdir = str(TEMP_ROOT)
        _configured = True
    return {key:str(value) for key,value in paths.items()}

if __name__=='__main__':
    print(json.dumps(configure_runtime(),ensure_ascii=False,indent=2))
