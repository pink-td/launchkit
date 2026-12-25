"""Explicit local acceptance profile. A normal checkout keeps its existing port."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
import stat

PRIMARY_PORT=44328
ACCEPTANCE_PORT=44329
MARKER=".launchkit-acceptance.json"
SCHEMA="launchkit.local-acceptance/v1"

@dataclass(frozen=True)
class AcceptanceProfile:
    workspace:Path
    commit:str
    port:int
    source_preview:bool=False


def _plain(p, *, directory):
    st=p.lstat()
    return (p.is_absolute() and p.resolve()==p and not p.is_symlink() and
            not getattr(st,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT and
            (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)))


def profile(root):
    root=Path(root)
    from tools.source_preview_dependencies import profile as source_preview
    source=source_preview(root)
    if source is not None:
        return AcceptanceProfile(source.workspace,source.commit,source.port,True)
    marker=root/MARKER
    if not marker.exists() and not marker.is_symlink():
        return None
    try:
        if not _plain(root,directory=True) or not _plain(marker,directory=False) or marker.stat().st_size>1800:
            raise ValueError
        meta=json.loads(marker.read_bytes())
        if not isinstance(meta,dict) or set(meta)!={"schema","workspace","commit","port"} or meta["schema"]!=SCHEMA or type(meta["port"]) is not int or meta["port"]!=ACCEPTANCE_PORT:
            raise ValueError
        rev=meta["commit"]
        if not isinstance(rev,str) or not re.fullmatch(r"[a-f0-9]{40}",rev) or not isinstance(meta["workspace"],str):
            raise ValueError
        parent=Path(meta["workspace"])
        releases=parent/"workbench"/"release-builds"
        if (root.parent!=releases or not re.fullmatch("accept-"+rev[:12]+r"-[a-f0-9]{8}",root.name) or
            not all(_plain(p,directory=True) for p in (parent,parent/"workbench",releases,parent/".git"))):
            raise ValueError
        return AcceptanceProfile(parent,rev,ACCEPTANCE_PORT)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError):
        raise ValueError("Unsafe local acceptance profile") from None


def port_for(root):
    p=profile(root)
    return p.port if p else PRIMARY_PORT


if __name__=="__main__":
    print(port_for(Path(__file__).resolve().parents[1]))
