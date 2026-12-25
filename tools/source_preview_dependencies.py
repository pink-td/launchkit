"""Validated read-only dependency locations for a separately staged source preview."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat

MARKER=".launchkit-source-preview.json"
SCHEMA="launchkit.local-source-preview/v1"
PORT=44330
_HEX=re.compile(r"[0-9a-f]{40}")
_PIECE=re.compile(r"[A-Za-z0-9_@.-]{1,160}")
_VENDOR={"vendor_local_react","vendor_local_react18","vendor_tailwind"}
_REPARSE=getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400)
_RESERVED=re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:[.].*)?",re.I)


@dataclass(frozen=True)
class SourcePreview:
    workspace:Path
    commit:str
    port:int=PORT


def _plain(p,dir):
    if not p.is_absolute() or p.resolve()!=p or p.is_symlink():
        raise ValueError("source preview path is not canonical")
    info=p.lstat()
    if getattr(info,"st_file_attributes",0)&_REPARSE or not (stat.S_ISDIR if dir else stat.S_ISREG)(info.st_mode):
        raise ValueError("source preview path is linked or wrong type")
    return info


def _pairs(items):
    out={}
    for k,v in items:
        if k in out:raise ValueError("duplicate source preview metadata")
        out[k]=v
    return out


def profile(project):
    """A marker is valid only in a new staging root attached to its actual checkout."""
    root=Path(project)
    marker=root/MARKER
    if not marker.exists() and not marker.is_symlink():
        if (root.parent.name=="release-builds" and root.parent.parent.name=="workbench" and
            re.fullmatch(r"source-[0-9a-f]{12}-[0-9a-f]{8}",root.name)):
            raise ValueError("Missing source-only LaunchKit preview marker")
        return None
    try:
        _plain(root,True);size=_plain(marker,False).st_size
        if not 1<=size<=1400:raise ValueError()
        raw=marker.read_bytes()
        if len(raw)!=size:raise ValueError()
        data=json.loads(raw,object_pairs_hook=_pairs)
        if (not isinstance(data,dict) or set(data)!={"schema","workspace","commit","port"} or
            data["schema"]!=SCHEMA or type(data["port"]) is not int or data["port"]!=PORT or
            not isinstance(data["workspace"],str) or not isinstance(data["commit"],str) or
            not _HEX.fullmatch(data["commit"])):
            raise ValueError()
        parent=Path(data["workspace"]);rev=data["commit"]
        path=parent/"workbench"/"release-builds"
        if root.parent!=path or not re.fullmatch(r"source-"+rev[:12]+r"-[0-9a-f]{8}",root.name):
            raise ValueError()
        for q in (parent,parent/".git",path.parent,path):
            _plain(q,True)
        if (root/".launchkit-acceptance.json").exists() or (root/".launchkit-acceptance.json").is_symlink():
            raise ValueError()
        for group in (".runtime","node_modules"):
            _plain(parent/group,True)
            if (root/group).exists() or (root/group).is_symlink():
                raise ValueError()
        return SourcePreview(parent,rev,PORT)
    except (OSError,TypeError,ValueError,UnicodeError,RuntimeError):
        raise ValueError("Unsafe or incomplete source-only LaunchKit preview") from None


def dependency_root(project):
    source=profile(project)
    return source.workspace if source is not None else Path(project)


def dependency_path(project,*parts,directory=False,missing=False):
    """Anchor existing dependency files; callers still check their customary pins."""
    root=dependency_root(project)
    if (not parts or not all(isinstance(x,str) and _PIECE.fullmatch(x) and x not in (".","..") and
            not x.endswith(".") and not _RESERVED.fullmatch(x) for x in parts) or
        not (parts[0] in (".runtime","node_modules") or
             len(parts)>1 and parts[0]=="tools" and parts[1] in _VENDOR)):
        raise ValueError("Unknown dependency path")
    p=root.joinpath(*parts)
    if p.resolve()!=p or not p.is_relative_to(root):
        raise ValueError("Dependency left its checked root")
    for i in range(1,len(parts)+1):
        check=root.joinpath(*parts[:i])
        try:_plain(check,directory if i==len(parts) else True)
        except FileNotFoundError:
            if missing:return p
            raise
    return p


def runtime_path(project):
    return dependency_path(project,".runtime",directory=True)
