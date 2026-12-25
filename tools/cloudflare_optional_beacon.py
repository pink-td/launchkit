"""Identify one original Cloudflare analytics declaration that stays blocked offline.

This is an admission qualifier, not a router or HTML rewrite. The caller must
keep its block for all external requests and still prove the original UI.
"""
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import PurePosixPath
import re
from urllib.parse import urlsplit

URL='https://static.cloudflareinsights.com/beacon.min.js'
PROFILE='original-cloudflare-optional-beacon/v1'
_MAX_DOC=256*1024
_MAX_FILE=2*1024*1024
_MAX_SUM=8*1024*1024
_MAX_SCRIPTS=100
_EXECUTABLE={'.js','.mjs','.cjs','.ts','.tsx','.jsx'}
_PATH=re.compile(r'[A-Za-z0-9_.@+-]+(?:/[A-Za-z0-9_.@+-]+){0,12}\Z')
_REFERENCE=re.compile(r'cloudflareinsights|cloudflare-insights|data[-_]?cf[-_]?beacon|\b(?:__)?cf[-_]?beacon\b|'
                      r'\bCloudflareAnalytics\b|\bcloudflareBeacon\b|\bbeacon[.]min[.]js\b|'
                      r'(?:\\x63|\\u0063)fBeacon|(?:\\x64|\\u0064)ata-cf-beacon',re.I)
_TAG=re.compile(r"<script\s+(?P<attrs>.*?)>",re.S)
_ATTR=re.compile(r"""(type|src|data-cf-beacon)\s*=\s*(['"])(.*?)\2(?:\s+|\Z)""",re.S)
_CLOSE=re.compile(r'</script\s*>')


class _Reject(ValueError):pass


def _need(q):
    if not q:raise _Reject()


def _pairs(items):
    result={}
    for k,v in items:
        _need(k not in result)
        result[k]=v
    return result


def _path(path):
    return (isinstance(path,str) and 0<len(path)<=160 and _PATH.fullmatch(path)
            and all(not x.startswith('.') and not x.endswith('.') for x in path.split('/')))


def _canonical_tag(tag,attrs):
    m=_TAG.fullmatch(tag)
    _need(m is not None)
    data=m['attrs'];raw={};i=0
    while i<len(data):
        if not data[i:].strip():break
        match=_ATTR.match(data,i)
        _need(match and match[1] not in raw)
        raw[match[1]]=match[3];i=match.end()
    _need(raw==attrs and set(raw)=={'type','src','data-cf-beacon'} and raw['type']=='module' and raw['src']==URL)
    # Validate only in memory. No token, digest of the token or parser error
    # escapes this function; do not add it to diagnostic or returned fields.
    value=raw['data-cf-beacon']
    _need(len(value)<=100)
    config=json.loads(value,object_pairs_hook=_pairs)
    _need(isinstance(config,dict) and set(config)=={'token'} and isinstance(config['token'],str)
          and re.fullmatch('[a-f0-9]{32}',config['token']) is not None)


class _Page(HTMLParser):
    def __init__(self,text,entry):
        super().__init__(convert_charrefs=False)
        self.text=text;self.points=[0]+[m.end() for m in re.finditer('\n',text)]
        self.folder=PurePosixPath(entry).parent
        self.head=False;self.head_seen=False;self.inert=0
        self.tag=None;self.one=None;self.required=set()

    def pos(self):
        line,col=self.getpos()
        return self.points[line-1]+col

    def handle_starttag(self,tag,attrs):
        attr=_pairs(attrs)
        _need(tag not in ('base','iframe','object','embed','frame'))
        if tag in ('template','noscript'):self.inert+=1
        if tag=='head':
            _need(not self.head_seen and not self.inert)
            self.head=self.head_seen=True
        if tag=='meta':
            _need((attr.get('http-equiv') or '').strip().lower()!='refresh')
        if tag=='link' and {'modulepreload','preload','prefetch','preconnect','dns-prefetch'} & set((attr.get('rel') or '').lower().split()):
            target=attr.get('href') or ''
            u=urlsplit(target)
            _need(not u.scheme and not u.netloc)
        if tag!='script':return
        _need(self.tag is None and not self.inert)
        data=self.get_starttag_text();at=self.pos()
        source=attr.get('src')
        if source==URL:
            _need(self.head and self.one is None)
            _canonical_tag(data,attr)
            mode='beacon'
        else:
            mode='local' if source else 'inline'
            _need('data-cf-beacon' not in attr and ('src' not in attr or bool(source)))
            if source:
                u=urlsplit(source)
                _need(not u.scheme and not u.netloc and not u.fragment and '\\' not in source and
                      (not u.query or re.fullmatch('[a-zA-Z0-9_=-]{1,30}',u.query)))
                prefix=u.path.startswith('/')
                rel=u.path[1:] if prefix else u.path.removeprefix('./')
                _need(_path(rel) and PurePosixPath(rel).suffix.lower() in _EXECUTABLE)
                self.required.add(rel if prefix else (self.folder/rel).as_posix())
        self.tag=(at,at+len(data),mode)

    def handle_startendtag(self,tag,attrs):
        _need(tag not in ('script','head','template','noscript'))
        self.handle_starttag(tag,attrs)

    def handle_endtag(self,tag):
        if tag in ('template','noscript'):
            _need(self.inert>0);self.inert-=1
        if tag=='head':
            _need(self.head and self.tag is None);self.head=False
        if tag=='script':
            _need(self.tag is not None)
            start,begin,mode=self.tag
            pos=self.pos();close=_CLOSE.match(self.text,pos)
            _need(close is not None and begin<=pos)
            if mode in ('beacon','local'):_need(not self.text[begin:pos].strip())
            if mode=='beacon':self.one=(start,close.end())
            self.tag=None


def qualify(entry,html,local_script_paths,read_local):
    """Return token-free metadata, or None if the complete source cannot qualify.

    Pass all executable sources in the checked document's independently
    established runtime graph, including dynamically loaded local scripts.
    This does not discover that graph or admit an unrelated remote dependency.
    """
    try:
        _need(_path(entry) and PurePosixPath(entry).suffix.lower() in ('.html','.htm') and
              type(html) is bytes and 0<len(html)<=_MAX_DOC and b'\0' not in html and callable(read_local))
        text=html.decode('utf8'); p=_Page(text,entry);p.feed(text);p.close()
        _need(p.one and p.head_seen and not (p.head or p.inert or p.tag) and p.required)
        a,b=p.one; _need(not _REFERENCE.search(text[:a]+text[b:]))
        scripts=[]
        for path in local_script_paths:
            _need(len(scripts)<_MAX_SCRIPTS and _path(path) and PurePosixPath(path).suffix.lower() in _EXECUTABLE)
            scripts.append(path)
        _need(len(scripts)==len(set(scripts)) and p.required<=set(scripts))
        total=0
        for path in scripts:
            raw=read_local(path)
            _need(type(raw) is bytes and len(raw)<=_MAX_FILE and b'\0' not in raw)
            total+=len(raw);_need(total<=_MAX_SUM and not _REFERENCE.search(raw.decode('utf8')))
        return dict(profile=PROFILE,entry=entry,originalHtmlSha256=sha256(html).hexdigest(),
                    approvedOptionalExternalScript=URL,externalScriptMustRemainBlocked=True,
                    originalBytesPreserved=True,numberOfLocalScriptsChecked=len(scripts))
    except (ValueError,TypeError,UnicodeError,OSError,KeyError,IndexError):
        return None
