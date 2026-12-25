"""Mount only exact committed PNG links for the standard Vite public directory."""
from __future__ import annotations

import hashlib
from html.parser import HTMLParser
import json
import re

LEAF=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,59}\.png")
VITE_CONFIGS=('vite.config.js','vite.config.mjs','vite.config.cjs','vite.config.ts','vite.config.mts','vite.config.cts')


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_head=False
        self.links=[]
        self.ambiguous=False
    def handle_starttag(self,tag,attrs):
        if tag=='head':self.in_head=True
        if tag not in ('link','base'):return
        if tag=='base':self.ambiguous=True;return
        if not self.in_head:return
        info=dict(attrs)
        if len(info)!=len(attrs) or not isinstance(info.get('rel'),str):
            self.ambiguous=True;return
        if set(info['rel'].lower().split()) not in ({'icon'},{'shortcut','icon'},{'apple-touch-icon'}):
            return
        ref=info.get('href')
        if info.get('type') not in (None,'image/png') or not isinstance(ref,str) or not ref.startswith('/'):
            return
        name=ref[1:]
        if LEAF.fullmatch(name) and '..' not in name:
            self.links.append(name)
    def handle_endtag(self,tag):
        if tag=='head':self.in_head=False
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)


def _png(data):
    if (not isinstance(data,bytes) or not 45<=len(data)<=384*1024 or
            data[:16]!=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
        return False
    w=int.from_bytes(data[16:20],'big');h=int.from_bytes(data[20:24],'big')
    return 0<w<=512 and 0<h<=512 and data.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82")


def candidates(entry,html,read,has):
    if entry!='index.html' or not isinstance(html,bytes) or not 0<len(html)<=128*1024:
        return {}
    meta=read('package.json')
    if not isinstance(meta,bytes) or not 0<len(meta)<=80*1024:return {}
    try:
        meta=json.loads(meta)
        if not isinstance(meta,dict) or not any(isinstance(meta.get(k),dict) and
                    isinstance(meta[k].get('vite'),str) for k in ('dependencies','devDependencies')):
            return {}
        configs=[n for n in VITE_CONFIGS if has(n)]
        if len(configs)>1:return {}
        if configs:
            data=read(configs[0])
            # Never execute the config or guess an overridden public directory.
            if not isinstance(data,bytes) or not 0<len(data)<=48*1024 or re.search(rb'publicDir|\.\.\.|\\',data):
                return {}
        p=_Links()
        p.feed(html.decode('utf-8-sig'))
        p.close()
    except (ValueError,UnicodeError,TypeError,RecursionError):
        return {}
    if p.ambiguous or len(p.links)>5:return {}
    assets={}
    for name in p.links:
        member='public/'+name
        if has(name) or not has(member):continue
        image=read(member)
        if not _png(image):continue
        assets[name]={'archiveMember':member,'sha256':hashlib.sha256(image).hexdigest(),'bytes':len(image)}
    return assets


def bound_member(route,entry,aliases,read):
    if entry!='index.html' or not isinstance(route,str) or not LEAF.fullmatch(route):
        return None
    record=aliases.get(route)
    if not isinstance(record,dict) or record.get('archiveMember')!='public/'+route:
        return None
    member=record['archiveMember']
    data=read(member)
    if _png(data) and len(data)==record.get('bytes') and hashlib.sha256(data).hexdigest()==record.get('sha256'):
        return member
    return None
