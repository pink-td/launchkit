"""Resolve browser paths to exact ZIP member names without expanding access."""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import unquote_to_bytes

_RAW_MAX=3072
_CANONICAL_MAX=239
_SEGMENTS_MAX=48
_BAD_ESCAPE=re.compile(r'%(?![0-9a-fA-F]{2})|%(?:2[fF]|5[cC])')
_FORBIDDEN=set('\\:@?#%<>"*|')


def _bad_character(ch):
    return ch in _FORBIDDEN or unicodedata.category(ch) in ('Cc','Cf','Cs','Zl','Zp')


def _filename_segment(name):
    return (bool(name) and name not in ('.','..') and not name.endswith(('.',' ')) and
            all(not _bad_character(ch) for ch in name))


def _canonical(parts):
    value='/'.join(parts)
    return value if 0<len(value)<=_CANONICAL_MAX and len(parts)<=_SEGMENTS_MAX else None


def _stored_path(value):
    if not isinstance(value,str) or not value or len(value)>_CANONICAL_MAX:return None
    parts=value.split('/')
    return parts if _canonical(parts) and all(_filename_segment(s) for s in parts) else None


def _decode(raw,*,relative):
    if (not isinstance(raw,str) or not raw or len(raw)>_RAW_MAX or raw[0].isspace() or raw[-1].isspace() or
        raw.startswith('//') or _BAD_ESCAPE.search(raw) or
        any(ch!='%' and _bad_character(ch) for ch in raw)):return None
    rooted=raw.startswith('/')
    if not rooted and not relative:return None
    tokens=(raw[1:] if rooted else raw).split('/')
    if not tokens or len(tokens)>_SEGMENTS_MAX:return None
    result=[]
    for token in tokens:
        try:s=unquote_to_bytes(token).decode('utf-8','strict')
        except (UnicodeDecodeError,UnicodeEncodeError):return None
        if s in ('.','..'):
            # Only local relative-resolution syntax may contain dot segments.
            # Encoded dot spellings are deliberately not aliases, even here.
            if not relative or s!=token:return None
        elif not _filename_segment(s):return None
        result.append(s)
    return rooted,result


def route_path(raw_url_path):
    """Accept a raw absolute request path, e.g. URL split's exact path.

    This does not authorize an origin, document, MIME type, or archive member.
    Root, directory paths, and normalized request aliases have no fallback.
    """
    decoded=_decode(raw_url_path,relative=False)
    return _canonical(decoded[1]) if decoded else None


def referenced_path(entry,script_relative):
    """Resolve a local reference against an already-canonical ZIP document."""
    entry_parts=_stored_path(entry)
    decoded=_decode(script_relative,relative=True)
    if not entry_parts or not decoded:return None
    rooted,tokens=decoded
    if tokens[-1] in ('.','..'):return None
    path=[] if rooted else entry_parts[:-1]
    for part in tokens:
        if part=='.':continue
        if part=='..':
            if not path:return None
            path.pop()
        else:
            path.append(part)
    return _canonical(path)
