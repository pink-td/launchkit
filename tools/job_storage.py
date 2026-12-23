"""Resolve copy-owned job media without moving or enumerating legacy records."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
LEGACY=ROOT/"workbench"/"holdouts"
APPROVED=Path("D:/StudioDot-Render-20261223-PM")
BUCKET="studio-job-media-v1"
MARKER=".studio-job-media-owner"
RUN=re.compile(r"[a-z0-9](?:[a-z0-9-]{0,43}[a-z0-9])?")
ARCHIVE=re.compile(r"(?:[A-Za-z0-9_-]{1,90}\.zip|incoming-[a-f0-9]{24}\.part)",re.I)
WINDOWS_RESERVED=re.compile(r"(?:aux|con|prn|nul|com[0-9]|lpt[0-9])(?:\..*)?",re.I)
META_BYTES=4*1024**2
D_RESERVE=512*1024**2


def _safe(p,anchor):
    p=Path(p);anchor=Path(anchor)
    if ".." in p.parts or not p.is_absolute() or not p.is_relative_to(anchor) or p.resolve()!=p or anchor.resolve()!=anchor:
        raise ValueError("Ownership boundary for job media")
    for part in (p,*p.parents):
        if part.is_symlink() or getattr(part,"is_junction",lambda:False)():
            raise ValueError("Job media cannot use a reparse path")
        if part==anchor:break
    return p


def _name(s,pattern):
    if not isinstance(s,str) or not pattern.fullmatch(s) or WINDOWS_RESERVED.fullmatch(s):
        raise ValueError("Invalid job media identity")
    return s


def _storage():
    """Recognize an already owned legacy bucket without creating or updating it."""
    from tools.media_workspace import render_scratch
    grant=render_scratch()
    if not grant or grant!=APPROVED:return None
    home=_safe(grant/BUCKET,grant);mark=_safe(home/MARKER,grant)
    if not home.exists():return None
    proof=("studio-job-media/1 "+hashlib.sha256((str(ROOT)+"|"+str(grant)).encode()).hexdigest()+"\n").encode('ascii')
    if not home.is_dir() or not mark.is_file() or mark.stat().st_size!=len(proof) or mark.read_bytes()!=proof:
        raise ValueError("Unowned legacy job media bucket")
    return _safe(home/"holdouts",grant)


def _roots():
    old=_safe(LEGACY,ROOT)
    try:legacy=_storage()
    except (OSError,ValueError,TypeError):legacy=None
    return old,legacy


def job_dir(did,*,new=False):
    """Read an existing job, or resolve new=True exclusively for local writes."""
    did=_name(did,RUN)
    if did=="input":raise ValueError("Reserved media identity")
    local,legacy=_roots()
    a=_safe(local/did,local);b=_safe(legacy/did,legacy) if legacy else None
    if b and b.exists():
        if a.exists():raise ValueError("Ambiguous duplicate job media identity")
        if not b.is_dir():raise ValueError("Legacy job media path is not a directory")
        if new:raise ValueError("Old job media is read-only; start a new local attempt")
        return b
    if a.exists() and not a.is_dir():raise ValueError("Local media path is not a directory")
    return a


def archive_dir(*,new=False):
    """The only path for input allocation. Read ZIPs by exact archive_path instead."""
    local=_safe(LEGACY,ROOT)
    return _safe(local/"input",local)


def archive_path(name,*,new=False):
    """Optional existing content-addressed ZIP on D is for hash-checked reads only."""
    name=_name(name,ARCHIVE)
    local,legacy=_roots()
    a=_safe(local/"input"/name,local)
    if new and a.suffix.lower()=='.part':return a
    b=_safe(legacy/"input"/name,legacy) if legacy else None
    if b and b.exists():
        if a.exists():raise ValueError("Ambiguous duplicate archive identity")
        if not b.is_file():raise ValueError("Legacy archive is not a regular file")
        if new and not re.fullmatch(r"[a-f0-9]{64}[.]zip",name):
            raise ValueError("Only complete content-addressed legacy ZIPs may be reused")
        return b
    if a.exists() and not a.is_file():raise ValueError("Archive is not a regular local file")
    return a


def allowed_job(path,did,*,write=False):
    try:return Path(path)==job_dir(did,new=write)
    except (TypeError,ValueError,OSError):return False


def allowed_archive(path):
    try:
        p=Path(path)
        return p.suffix.lower()=='.zip' and p==archive_path(p.name) and p.is_file()
    except (TypeError,ValueError,OSError):return False


def _task_relative(p,base):
    if not p.is_relative_to(base):return False
    rel=p.relative_to(base).parts
    if len(rel)<1:return True
    if rel[0]=='input':
        return len(rel)==1 or len(rel)==2 and bool(ARCHIVE.fullmatch(rel[1]))
    return bool(RUN.fullmatch(rel[0])) and not WINDOWS_RESERVED.fullmatch(rel[0])


def allowed_media(path):
    if writable_media(path):return True
    try:
        _,now=_roots();p=Path(path)
        if now and _task_relative(p,now):
            _safe(p,now);return True
        if now:
            operators=_operator_base(now)
            if _operator_relative(p,operators):
                _safe(p,operators);return True
        return False
    except (TypeError,ValueError,OSError):return False


def is_separate(path):
    """Whether a given approved media path is charged to D, rather than C."""
    p=Path(path)
    if p.is_relative_to(ROOT):return False
    _,now=_roots()
    if now and _task_relative(p,now):
        _safe(p,now)
        return True
    if now:
        operators=_operator_base(now)
        if _operator_relative(p,operators):
            _safe(p,operators);return True
    return False


OPERATOR_DID=re.compile(r"diag-[a-f0-9]{18}")
OPERATOR_KEY=re.compile(r"[a-f0-9]{16}")
OPERATOR_FILES={"original.media","receipt.json","assessment.json"}

def _operator_base(holdouts):
    return _safe(holdouts.parent/"operator-inputs",holdouts.parent)

def _operator_relative(p,base):
    if not p.is_relative_to(base):return False
    rel=p.relative_to(base).parts
    if not rel:return True
    if not OPERATOR_DID.fullmatch(rel[0]):return False
    if len(rel)==1:return True
    if not OPERATOR_KEY.fullmatch(rel[1]):return False
    return len(rel)==2 or len(rel)==3 and rel[2] in OPERATOR_FILES

def writable_media(path):
    """Whether this is an exact approved, non-linked media path inside this copy."""
    try:
        p=Path(path)
        for base,belongs in ((LEGACY,_task_relative),(ROOT/"workbench"/"recordings",_operator_relative)):
            if belongs(p,base):
                _safe(base,ROOT);_safe(p,base);return True
        return False
    except (TypeError,ValueError,OSError):return False


def operator_recording_dirs(did):
    """Browse this job's recordings, including intact read-only legacy records."""
    did=_name(did,OPERATOR_DID)
    old=_safe(ROOT/"workbench"/"recordings",ROOT)
    _,now=_roots()
    if not now:return (_safe(old/did,old),)
    new=_operator_base(now)
    return _safe(new/did,new),_safe(old/did,old)

def operator_recording_dir(did,key,*,new=False):
    did=_name(did,OPERATOR_DID);key=_name(key,OPERATOR_KEY)
    dirs=operator_recording_dirs(did)
    options=[_safe(base/key,base) for base in dirs]
    found=[p for p in options if p.exists()]
    if len(found)>1:raise ValueError("Ambiguous same-job recording ID across old and new copies")
    if new:
        if found:raise ValueError("Recording ID already in use")
        target=options[-1]
        if not writable_media(target):raise ValueError("Recording requires a writable copy-owned folder")
        return target
    if not found or not found[0].is_dir():raise ValueError("No matching local recording")
    return found[0]
