"""Select the command-prompt-local TEMP for this Studio installation only."""
from __future__ import annotations
import os,sys,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from tools.media_workspace import plain_path,enough_for

def process_temp(*,create=True):
    """Resolve the exact C: copy TEMP and never consult the old D: descriptor."""
    dest=plain_path(ROOT/'workbench'/'tmp',ROOT)
    if dest.exists():
        if not dest.is_dir():raise ValueError('Copy runtime scratch is not a directory')
    elif create:
        enough_for(ROOT,0)
        dest.mkdir(parents=True,exist_ok=True)
        plain_path(dest,ROOT)
    return dest

def scoped_env(source=None):
    local=str(process_temp())
    return {**(os.environ if source is None else source),'TEMP':local,'TMP':local,'TMPDIR':local}

if __name__=='__main__':
    try:
        target=process_temp()
        if sys.argv[1:]==['--check']:
            import json
            from backend.launch_profile import port_for
            actual={k:os.environ.get(k) for k in ('TEMP','TMP','TMPDIR')}
            if any(not v or Path(v)!=target for v in actual.values()):raise ValueError('Local process temporary settings do not match selected target')
            print(json.dumps({'workspace':str(ROOT),'scopedRuntimeTemp':str(target),'thisProcessEnv':actual,'freeWorkspaceMiB':shutil.disk_usage(ROOT).free//1048576,'freeTempMiB':shutil.disk_usage(target).free//1048576,'localPort':port_for(ROOT),'processScopeOnly':True},ensure_ascii=True))
        elif not sys.argv[1:]:print(target)
        else:raise ValueError('Unsupported diagnostic argument')
    except (OSError,ValueError) as exc:
        print('Cannot use this copy\'s runtime scratch: '+str(exc),file=sys.stderr);sys.exit(1)
