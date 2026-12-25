"""Mount only exact committed static icon links for the standard Vite public directory."""
from __future__ import annotations

import hashlib
from io import BytesIO
from html.parser import HTMLParser
import json
import re
from xml.etree import ElementTree

LEAF=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,59}\.(?:png|svg)")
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
        if not isinstance(ref,str) or not ref.startswith('/'):
            return
        name=ref[1:]
        media={'png':'image/png','svg':'image/svg+xml'}.get(name.rpartition('.')[2])
        if LEAF.fullmatch(name) and '..' not in name and info.get('type') in (None,media):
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


def _static_icon(data,name):
    if name.endswith('.png'):return _png(data)
    if (not name.endswith('.svg') or not isinstance(data,bytes) or not 25<=len(data)<=16*1024 or
            any(q in data for q in (b'<!',b'<?',b'&',bytes([0])))):
        return False
    try: root=ElementTree.fromstring(data)
    except (ElementTree.ParseError,ValueError):return False
    prefix='{http://www.w3.org/2000/svg}'
    if root.tag!=prefix+'svg' or any(not re.fullmatch(r'[1-9][0-9]{0,2}',root.get(k,'')) or int(root.get(k))>512 for k in ('width','height')):
        return False
    allowed=set('svg defs path g mask ellipse rect circle line polyline polygon filter feBlend feGaussianBlur feFlood'.split())
    facts=set('id x y width height fill fill-opacity viewBox d style mask maskUnits maskContentUnits filter filterUnits color-interpolation-filters in in2 result stdDeviation flood-opacity flood-color rx ry r cx cy x1 y1 x2 y2 points transform stroke stroke-width stroke-linecap stroke-linejoin opacity'.split())
    names=set();refs=set();nodes=list(root.iter())
    if not 1<=len(nodes)<=128:return False
    for item in nodes:
        if item is not root and item.tag==prefix+'svg':return False
        if not item.tag.startswith(prefix) or item.tag[len(prefix):] not in allowed or (item.text or '').strip() or (item.tail or '').strip():
            return False
        for k,v in item.attrib.items():
            if k not in facts or not v.isascii() or len(v)>2400 or any(c in v for c in '@&\\\\'):
                return False
            if k=='id':
                if not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,40}',v) or v in names:return False
                names.add(v)
            # Only a local fragment with an original ID, never external paint/CSS.
            urls=list(re.finditer(r'url\(#([A-Za-z][A-Za-z0-9_-]{0,40})\)',v))
            refs.update(m[1] for m in urls)
            residue=re.sub(r'url\(#[A-Za-z][A-Za-z0-9_-]{0,40}\)','',v)
            if k=='style':
                for rule in residue.split(';'):
                    if not rule:continue
                    field,colon,value=rule.partition(':')
                    if not colon or field not in ('fill','fill-opacity','mask-type','flood-color','flood-opacity','stroke','stroke-width','opacity') or not re.fullmatch(r'[-#A-Za-z0-9. %,()]{1,170}',value):
                        return False
            if 'url' in residue.lower() or ':' in residue and k!='style' or any(t in residue.lower() for t in ('expression','javascript','data:','http:','https:')):
                return False
    return refs<=names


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
        if not _static_icon(image,name):continue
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
    if _static_icon(data,route) and len(data)==record.get('bytes') and hashlib.sha256(data).hexdigest()==record.get('sha256'):
        return member
    return None
