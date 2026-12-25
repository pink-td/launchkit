"""Job-owned copies of verified public snapshots; never garbage collect caches."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import secrets
import stat

from tools.job_storage import archive_dir, archive_path

_DIAG = re.compile(r'diag-[a-f0-9]{18}')
_DIGEST = re.compile(r'[a-f0-9]{64}')
_PART = re.compile(r'incoming-[a-f0-9]{24}\.part')


def _identity(info):
    if not stat.S_ISREG(info.st_mode) or not info.st_ino:
        raise ValueError('source_zip_not_an_identifiable_regular_file')
    return info.st_dev, info.st_ino


def _digest(stream, size):
    h = hashlib.sha256()
    remaining = size
    while remaining:
        block = stream.read(min(remaining, 1024 * 1024))
        if not block:
            return ''
        h.update(block)
        remaining -= len(block)
    return '' if stream.read(1) else h.hexdigest()


def _remove_windows(path, identity, digest, size):
    """Check and mark the same open Windows file for deletion, not a later pathname."""
    if os.name != 'nt':
        return False  # Do not fall back to a check-then-unlink race.
    import ctypes as C
    from ctypes import wintypes as W
    import msvcrt

    kernel = C.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID, W.DWORD, W.DWORD, W.HANDLE]
    create.restype = W.HANDLE
    close = kernel.CloseHandle
    close.argtypes = [W.HANDLE]
    close.restype = W.BOOL
    setinfo = kernel.SetFileInformationByHandle
    setinfo.argtypes = [W.HANDLE, C.c_int, W.LPVOID, W.DWORD]
    setinfo.restype = W.BOOL
    # GENERIC_READ | DELETE; share reads only; OPEN_EXISTING; OPEN_REPARSE_POINT.
    handle = create(str(path), 0x80010000, 1, None, 3, 0x00200000, None)
    if handle == C.c_void_p(-1).value:
        return False
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        close(handle)
        return False
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(source.fileno())
        if (_identity(info) != identity or info.st_size != size or info.st_nlink != 1
                or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or _digest(source, size) != digest):
            return False
        delete = W.BOOL(True)
        return bool(setinfo(handle, 4, C.byref(delete), C.sizeof(delete)))


class OwnedSourceZip:
    """Only the publishing invocation can retire this archive."""

    def __init__(self, did):
        if not isinstance(did, str) or not _DIAG.fullmatch(did):
            raise ValueError('invalid_owned_source_diagnosis')
        self._prefix = 'owned-' + did + '-'
        self._published = None

    def publish(self, part, digest, size):
        if self._published is not None:
            raise ValueError('source_zip_already_published')
        if (not isinstance(digest, str) or not _DIGEST.fullmatch(digest)
                or type(size) is not int or size < 4):
            raise ValueError('invalid_owned_source_snapshot')
        part = Path(part)
        folder = archive_dir(new=True)
        if (not _PART.fullmatch(part.name) or part.parent != folder
                or archive_path(part.name, new=True) != part):
            raise ValueError('invalid_owned_source_partial')
        with part.open('rb') as stream:
            info = os.fstat(stream.fileno())
            identity = _identity(info)
            if info.st_size != size or _digest(stream, size) != digest:
                raise ValueError('invalid_owned_source_snapshot')
        dest = archive_path(self._prefix + secrets.token_hex(12) + '.zip', new=True)
        if dest.parent != folder or dest.exists():
            raise FileExistsError('owned_source_zip_path_not_new')
        os.link(part, dest)  # Always exclusive; do not catch destination collisions.
        if _identity(dest.stat()) != identity:
            raise ValueError('owned_source_zip_identity_changed')
        self._published = dest, identity, digest, size
        return dest

    def cleanup(self, *, archived, digest, archive_name):
        if archived is not True or self._published is None:
            return False
        path, identity, expected, size = self._published
        if archive_name != path.name or digest != expected:
            return False
        try:
            if (path.parent != archive_dir(new=True) or archive_path(path.name) != path
                    or not _remove_windows(path, identity, expected, size)):
                return False
        except (OSError, ValueError):
            return False
        self._published = None
        return True
