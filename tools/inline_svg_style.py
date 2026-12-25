"""Recognize only tiny, inert geometric data-SVG images in stylesheet URLs."""
from __future__ import annotations
import re
from urllib.parse import unquote_to_bytes
from xml.etree import ElementTree

SVG='{http://www.w3.org/2000/svg}'
URL=re.compile(r'\burl\s*\(\s*(?:"([^"\r\n]{1,3000})"|\'([^\'\r\n]{1,3000})\')\s*\)',re.I)
PREFIX='data:image/svg+xml,'
NUMBER=r'[+-]?(?:[0-9]{1,4}(?:\.[0-9]{1,5})?|\.[0-9]{1,5})'
ONE=re.compile(NUMBER)
NUMBERS=re.compile(rf'\s*{NUMBER}(?:[\s,]+{NUMBER})*\s*')
EXTRACT=re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)')
COLOR=re.compile(r'(?:#[0-9a-fA-F]{3,8}|[a-zA-Z]{1,25})')
PATH=re.compile(r'[MmLlHhVvCcSsQqTtAaZz0-9.,+ \t-]{1,580}')
STROKE_ENUM={
 'stroke-linecap':frozenset(('butt','round','square')),
 'stroke-linejoin':frozenset(('miter','round','bevel')),
 'fill-rule':frozenset(('nonzero','evenodd'))
}
NUMERIC_KEYS=frozenset('x y width height rx ry cx cy r x1 y1 x2 y2 stroke-width opacity fill-opacity stroke-opacity'.split())
BASE=frozenset(('fill','stroke','stroke-width','opacity','fill-opacity','stroke-opacity',*STROKE_ENUM))
SHAPES={
 'path':frozenset(('d',)),
 'rect':frozenset(('x','y','width','height','rx','ry')),
 'circle':frozenset(('cx','cy','r')),
 'ellipse':frozenset(('cx','cy','rx','ry')),
 'line':frozenset(('x1','y1','x2','y2')),
 'polyline':frozenset(('points',)),
 'polygon':frozenset(('points',)),
}


def _bounded(value):
    return bool(ONE.fullmatch(value)) and abs(float(value))<=4096


def _numbers(value):
    if not value or len(value)>380 or not NUMBERS.fullmatch(value):return []
    found=EXTRACT.findall(value)
    return [float(x) for x in found] if 0<len(found)<=72 and all(_bounded(x) for x in found) else []


def _plain(nodes):
    return all(not (getattr(x,k) or '').strip() for x in nodes for k in ('text','tail'))


def inert_data_svg(value):
    if (not isinstance(value,str) or not value.startswith(PREFIX) or
            not value.isascii() or '\\' in value or '#' in value or
            re.search(r'%(?![0-9a-fA-F]{2})',value)):return False
    raw=unquote_to_bytes(value[len(PREFIX):])
    if (not 0<len(raw)<=1450 or not raw.isascii() or b'&' in raw or b'<!' in raw or b'<?' in raw or
            any(x not in (9,10,13) and not 32<=x<=126 for x in raw)):return False
    try:doc=ElementTree.fromstring(raw)
    except (ElementTree.ParseError,ValueError):return False
    if (doc.tag!=SVG+'svg' or len(doc)<1 or len(doc)>10 or not _plain([doc,*doc]) or
        set(doc.attrib)-{'viewBox','width','height','fill','stroke'}):
        return False
    view=_numbers(doc.get('viewBox',''))
    if view and (len(view)!=4 or not 0<view[2]<=512 or not 0<view[3]<=512):return False
    dims=tuple(doc.get(n) for n in ('width','height'))
    if not view and not all(dims) or 'viewBox' in doc.attrib and not view:return False
    if any(x is not None and (not _bounded(x) or not 0<float(x)<=512) for x in dims):return False
    for key in ('fill','stroke'):
        if key in doc.attrib and not COLOR.fullmatch(doc.attrib[key]):return False
    for node in doc:
        if not node.tag.startswith(SVG):return False
        kind=node.tag[len(SVG):]
        if kind not in SHAPES or len(node) or set(node.attrib)-(SHAPES[kind]|BASE):return False
        if kind=='path' and 'd' not in node.attrib or kind in ('polyline','polygon') and 'points' not in node.attrib:
            return False
        for k,v in node.attrib.items():
            if k in NUMERIC_KEYS:
                if not _bounded(v) or k.endswith('opacity') and not 0<=float(v)<=1:return False
            elif k in ('fill','stroke'):
                if not COLOR.fullmatch(v):return False
            elif k in STROKE_ENUM:
                if v not in STROKE_ENUM[k]:return False
            elif k=='points':
                pts=_numbers(v)
                if len(pts)<4 or len(pts)%2:return False
            elif k=='d':
                nums=EXTRACT.findall(v)
                if not PATH.fullmatch(v) or not v.lstrip().startswith(('M','m')) or len(nums)>96 or not all(_bounded(x) for x in nums):
                    return False
            else:return False
    return True


def mask_verified_icons_for_static_check(css):
    """Return a scanner view; the browser receives the untouched original CSS."""
    count=0
    def replace(m):
        nonlocal count
        value=m[1] if m[1] is not None else m[2]
        if count>=12 or not inert_data_svg(value):return m[0]
        count+=1
        return 'none'
    return URL.sub(replace,css)
