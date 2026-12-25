"""Mount only exact committed PNG links for the standard Vite public directory."""
from __future__ import annotations

import hashlib
from io import BytesIO
from html.parser import HTMLParser
import json
import re

LEAF=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,59}\.png")
VITE_CONFIGS=('vite.config.js','vite.config.mjs','vite.config.cjs','vite.config.ts','vite.config.mts','vite.config.cts')

# Recognize only the closed subset we can actually prove without ever
# loading the project config. Nothing in this grammar resolves or runs imports.
_TOKEN=re.compile(r'''\s+|//[^\r\n]*|/\*[\s\S]*?\*/|'[^'\\\r\n]*'|"[^"\\\r\n]*"|[A-Za-z_][A-Za-z0-9_]*|[{}\[\]():,;]''')
_BASE=re.compile(r"(?:\./|/(?:[A-Za-z0-9_-]+/)*)")


def _default_public_directory(data, manifest):
    if not isinstance(data,bytes) or not 0<len(data)<=48*1024:
        return False
    try:
        code=data.decode('utf-8-sig')
        tokens=[]
        pos=0
        while pos<len(code):
            m=_TOKEN.match(code,pos)
            if not m:
                return False
            text=m[0]
            if not (text.isspace() or text.startswith(('//','/*'))):
                tokens.append(text)
                if len(tokens)>100:
                    return False
            pos=m.end()
        i=0
        def peek():
            return tokens[i] if i<len(tokens) else None
        def one(expected=None):
            nonlocal i
            t=peek()
            if t is None or expected is not None and t!=expected:
                raise ValueError()
            i+=1
            return t
        def optional(t):
            if peek()==t:
                one(t)
                return True
            return False
        def string():
            t=one()
            if len(t)<2 or t[0] not in ("'",'"') or t[-1]!=t[0]:
                raise ValueError()
            return t[1:-1]
        cfg=False
        known_plugins={}
        while optional('import'):
            if optional('{'):
                one('defineConfig')
                one('}')
                one('from')
                if cfg or string()!='vite':
                    return False
                cfg=True
            else:
                local=one()
                one('from')
                path=string()
                if (not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',local) or local in known_plugins
                        or local=='defineConfig' or path not in ('@vitejs/plugin-react','@vitejs/plugin-react-swc')
                        or path in known_plugins.values()):
                    return False
                declaration=next((manifest[k][path] for k in ('dependencies','devDependencies')
                                  if isinstance(manifest.get(k),dict) and path in manifest[k]),None)
                if not isinstance(declaration,str) or not re.fullmatch(
                        r'[~^]?[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}',declaration):
                    return False
                known_plugins[local]=path
            optional(';')
        one('export')
        one('default')
        call=optional('defineConfig')
        if call:
            if not cfg:
                return False
            one('(')
        one('{')
        seen=set()
        while peek()!='}':
            prop=one()
            if prop and prop[0] in ("'",'"'):
                prop=prop[1:-1]
            if prop not in ('base','plugins','publicDir') or prop in seen:
                return False
            seen.add(prop)
            one(':')
            if prop=='publicDir':
                if string()!='public':
                    return False
            elif prop=='base':
                if not _BASE.fullmatch(string()):
                    return False
            else:
                one('[')
                used=set()
                while peek()!=']':
                    name=one()
                    if name not in known_plugins or name in used:
                        return False
                    used.add(name)
                    one('(')
                    one(')')
                    if not optional(','):
                        break
                one(']')
            if not optional(','):
                break
        one('}')
        if call:
            one(')')
        optional(';')
        return peek() is None
    except (ValueError,UnicodeError):
        return False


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
    if not (0<w<=512 and 0<h<=512 and data.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82")):
        return False
    try:
        from PIL import Image
        with Image.open(BytesIO(data),formats=('PNG',)) as image:
            if image.size!=(w,h) or getattr(image,'n_frames',1)!=1:
                return False
            image.verify()
        with Image.open(BytesIO(data),formats=('PNG',)) as image:
            image.load()
    except (ImportError,OSError,ValueError,SyntaxError):
        return False
    return True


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
            if not _default_public_directory(data,meta):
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
        assets[name]={'archiveMember':member,'sha256':hashlib.sha256(image).hexdigest(),
                      'bytes':len(image),'scope':'frozen-source-image-bytes-only'}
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
