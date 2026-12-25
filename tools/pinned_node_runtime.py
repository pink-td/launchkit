"""Select the exact already-pinned Studio Node executable, without running it."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import stat

NODE_SHA256='5c976096e04e5c2c1f091938926234cc9fbebfe9787ddd149351b3b0ecc707b5'
LOCAL_RELATIVE=('.runtime','studio-tools','node.exe')
LEGACY_POSIX='D:/nodejs/node.exe'
MAX_BYTES=160*1024*1024
_MIN_BYTES=64
_REPARSE=getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400)


class PinnedNodeError(ValueError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)


def _fail(code):
    raise PinnedNodeError(code)


def _legacy(path):
    return isinstance(path,Path) and path.as_posix()==LEGACY_POSIX


def _plain(path):
    st=path.lstat()
    if stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0)&_REPARSE:
        _fail('pinned_node_reparse_not_admitted')
    return st


def _ancestors(path,*,root_required=False):
    """Walk from volume to path, rejecting a reparse even if leaf is absent."""
    parts=(*reversed(path.parents),path)
    for idx,p in enumerate(parts):
        try:
            st=_plain(p)
        except FileNotFoundError:
            if root_required:_fail('pinned_node_root_not_available')
            raise
        except OSError as exc:
            raise PinnedNodeError('pinned_node_path_unreadable') from exc
        if idx<len(parts)-1 and not stat.S_ISDIR(st.st_mode):
            _fail('pinned_node_ancestor_not_directory')
    try:
        if path.resolve(strict=True)!=path:
            _fail('pinned_node_path_not_canonical')
    except OSError as exc:
        raise PinnedNodeError('pinned_node_path_unreadable') from exc
    return st


def _anchor(root):
    try:
        text=os.fspath(root)
        raw=Path(text)
        normalized=Path(os.path.abspath(text))
    except (TypeError,ValueError,OSError) as exc:
        raise PinnedNodeError('pinned_node_root_not_canonical') from exc
    if not raw.is_absolute() or '..' in raw.parts or normalized!=raw:
        _fail('pinned_node_root_not_canonical')
    if os.name=='nt' and (not re.fullmatch(r'[A-Za-z]:',raw.drive) or raw.drive.upper()=='D:'):
        _fail('pinned_node_root_not_canonical')
    st=_ancestors(raw,root_required=True)
    if not stat.S_ISDIR(st.st_mode):_fail('pinned_node_root_not_canonical')
    return raw


def _handle_fingerprint(s):
    # Windows path and CRT handle metadata may describe ctime differently.
    # Compare their shared file identity; compare ctime within each API.
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)


def _fingerprint(s):
    return (*_handle_fingerprint(s),s.st_ctime_ns)


def _read_digest(path,expected):
    sha=hashlib.sha256()
    total=0
    flags=os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)
    fd=os.open(path,flags)
    with os.fdopen(fd,'rb') as f:
        opened=os.fstat(f.fileno())
        if _handle_fingerprint(opened)!=_handle_fingerprint(expected):
            _fail('pinned_node_changed_during_verification')
        for chunk in iter(lambda:f.read(512*1024),b''):
            if total==0 and not chunk.startswith(b'MZ'):
                _fail('pinned_node_not_windows_executable')
            total+=len(chunk)
            if total>MAX_BYTES:_fail('pinned_node_binary_outside_budget')
            sha.update(chunk)
        if total!=expected.st_size or _fingerprint(os.fstat(f.fileno()))!=_fingerprint(opened):
            _fail('pinned_node_changed_during_verification')
    return sha.hexdigest()


def _verified(path):
    expected=_ancestors(path)
    if not stat.S_ISREG(expected.st_mode):
        _fail('pinned_node_not_regular_file')
    if not _MIN_BYTES<=expected.st_size<=MAX_BYTES:
        _fail('pinned_node_binary_outside_budget')
    try:
        digest=_read_digest(path,expected)
        current=_ancestors(path)
    except OSError as exc:
        raise PinnedNodeError('pinned_node_changed_or_unreadable') from exc
    if _fingerprint(current)!=_fingerprint(expected):
        _fail('pinned_node_changed_during_verification')
    if digest!=NODE_SHA256:_fail('pinned_node_sha256_mismatch')
    return path


def verify(path, *, anchor=None):
    """Reverify an exact portable path, or the one approved legacy spelling."""
    if anchor is None:
        if not _legacy(path):_fail('pinned_node_legacy_not_approved')
    else:
        from tools.source_preview_dependencies import dependency_root
        local=_anchor(dependency_root(anchor)).joinpath(*LOCAL_RELATIVE)
        if not isinstance(path,Path) or path!=local or '..' in path.parts:
            _fail('pinned_node_portable_location_not_approved')
    try:
        return _verified(path)
    except FileNotFoundError as exc:
        raise PinnedNodeError('pinned_node_missing') from exc


def select(root, *, legacy=None):
    """Portable wins. A present but invalid portable node is never bypassed."""
    from tools.source_preview_dependencies import profile as source_profile
    source=source_profile(root)
    root=_anchor(source.workspace if source is not None else root)
    if source is not None:legacy=None
    if legacy is not None and not _legacy(legacy):
        _fail('pinned_node_legacy_not_approved')
    try:
        return _verified(root.joinpath(*LOCAL_RELATIVE))
    except FileNotFoundError:
        if legacy is None:return None
    try:
        return _verified(legacy)
    except FileNotFoundError:
        return None


def describe_local(root):
    """No legacy inspection: present-pinned / missing / invalid only."""
    try:
        return 'present-pinned' if select(root) is not None else 'missing'
    except PinnedNodeError:
        return 'invalid'


def probe_local(root):
    return describe_local(root)
