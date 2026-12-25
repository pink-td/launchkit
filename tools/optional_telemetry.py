"""Omit one precisely declared, independent telemetry or advertising script offline.

No script is fetched, identified or executed here. All other admitted source
bytes are preserved. The caller still owns pinned archive assets and routing.
"""
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import urlsplit
import re

_MAX_HTML=256*1024
_MAX_JS=256*1024
_MAX_TOTAL=1024*1024
_MAX_ASSETS=12
_PATH=re.compile(r'[A-Za-z0-9_@+.-]+(?:/[A-Za-z0-9_@+.-]+){0,15}\Z')
_LABEL=r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
_TELEMETRY=re.compile(r'https://(analytics\.(?:'+_LABEL+r'\.)+[a-z]{2,24})/script\.js\Z')
_UUID=re.compile(r'[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}\Z')
_AD_SOURCE=re.compile(r'https://pagead2\.googlesyndication\.com/pagead/js/adsbygoogle\.js\?client=(ca-pub-[0-9]{16})\Z')
_AD_REF=re.compile(r'\b(?:adsbygoogle|adsense|adblock|google_ad_client)\b|googlesyndication\.com',re.I)
_FONT_IMPORT=re.compile(r"""(?im)^\s*@import\s+url\((['"])https://fonts\.googleapis\.com/css2\?[A-Za-z0-9_+&;:=,@.-]{1,320}\1\)\s*;""")
_ATTR=re.compile(r"""\s+(?:(defer|async)(?=\s|>)|(src|data-website-id|crossorigin)\s*=\s*(['"])(.*?)\3)""",re.S)
_CLOSE=re.compile(r'</script\s*>')
_TRANSPORT=re.compile(r'^(?:[a-z][a-z0-9+.-]*:|//|[\\]|/\\)',re.I)
_REF=re.compile(r'\b(?:umami|gaq|gtag|matomo|plausible|posthog|mixpanel|fathom|heap\s*\.\s*track)\b|'
                r'data-website-id|\b(?:window|globalThis|self)\s*(?:\.\s*analytics\b|\[\s*[\'"]analytics[\'"]\s*\])',
                re.I)
_REMOTE=re.compile(r'(?:https?\s*:\s*[/\\]{2}|(?:src|href)\s*=\s*[\'"]\s*//|'
                   r'url\s*\(\s*[\'"]?\s*//|@import\b|\b(?:sendBeacon|XMLHttpRequest|WebSocket|EventSource|'
                   r'importScripts|SharedWorker)\s*\(|\bnew\s+Worker\s*\(|\bfetch\s*\()',re.I)
_MODULE=re.compile(r'\b(?:import\s*(?:[({*\'"]|[A-Za-z_$][\w$]*\s+from)|'
                   r'export\s*(?:\*|\{[^}\r\n]{0,400}\})\s*from\s*[\'"]|require\s*\()',re.I)
_NET_ATTR={'src','href','srcset','imagesrcset','data','action','formaction','poster','manifest','background','ping','srcdoc'}
_IN_HEAD_VOID={'meta','link'}
_ALLOWED_TYPES={'','text/javascript','application/javascript'}


class _Refusal(ValueError):
    pass


def _need(test):
    if not test:raise _Refusal


def _path(x):
    return (isinstance(x,str) and 0<len(x)<=160 and _PATH.fullmatch(x)
            and all(part not in ('.','..') and not part.startswith('.') and not part.endswith('.') for part in x.split('/')))


def _telemetry(value):
    m=_TELEMETRY.fullmatch(value or '')
    if not m:return None
    h=m[1]
    if len(h)>253 or any(x.startswith('xn--') for x in h.split('.')) or h.rsplit('.',1)[1] in {
            'local','localhost','test','invalid','example','internal','onion','lan','home','corp','arpa'}:
        return None
    return h


def _raw_tag(raw,attrs,expected):
    if not raw.startswith('<script') or not raw.endswith('>'):return False
    pos=len('<script');found={}
    while raw[pos:-1].strip():
        match=_ATTR.match(raw,pos)
        if not match:return False
        if match[1]:
            k,v=match[1],None
        else:
            k,v=match[2],match[4]
        if k in found:return False
        found[k]=v
        pos=match.end()
    return found==attrs==expected


def _safe_adornment(tag,k,value,attributes):
    # These are not downloaded by this projection. Keep original decoration
    # and normal outbound links for an application that already chose both
    # native fallback fonts and visible on-page controls.
    if tag=='a' and k=='href' and attributes.get('target','')=='_blank' and 'noopener' in (attributes.get('rel') or '').lower().split():
        try:
            u=urlsplit(value)
            return (u.scheme=='https' and bool(u.hostname) and u.netloc==u.hostname and
                    not (u.username or u.password) and re.fullmatch(r'[\x21-\x7e]{12,300}',value) is not None and '\\' not in value)
        except ValueError:return False
    if tag=='link' and k=='href' and (attributes.get('rel') or '').lower()=='icon':
        start='data:image/svg+xml,'
        return (value.startswith(start) and len(value)<=1250 and
                re.fullmatch(r'<svg\b.*</svg>',value[len(start):],re.S) is not None and
                not re.search(r'<(?:script|foreignObject|image|use)\b|\b(?:href|src|on[a-z]+)\s*=|url\(',value,re.I))
    return False


class _Scanner(HTMLParser):
    def __init__(self,text,ad_mode=False):
        super().__init__(convert_charrefs=False)
        self.text=text
        self.starts=[0]+[m.end() for m in re.finditer('\n',text)]
        self.head=False
        self.head_seen=False
        self.body=False
        self.ad_mode=ad_mode
        self.ad_account=None
        self.head_sub=None
        self.nesting=[]
        self.open_script=None
        self.one=None
        self.js=[]
        self.inline=[]

    def source_offset(self):
        line,col=self.getpos()
        return self.starts[line-1]+col

    def handle_starttag(self,tag,attrs):
        attr=dict(attrs)
        _need(len(attr)==len(attrs) and tag not in {'base','iframe','embed','object','frame','frameset'})
        _need(not any(k.startswith('on') for k in attr))
        for k,v in attrs:
            if k in _NET_ATTR and v and not(tag=='script' and k=='src'):
                rel=set((attr.get('rel') or '').lower().split())
                style_link=(tag=='link' and k=='href' and (rel=={'stylesheet'} or
                            rel=={'preload'} and (attr.get('as') or '').lower() in ('font','style') or
                            rel in ({'preconnect'},{'dns-prefetch'})) and v.startswith(('https://','//')))
                _need(k!='srcdoc' and (style_link or not _TRANSPORT.search(v.strip()) or
                                      self.ad_mode and _safe_adornment(tag,k,v,attr)))
                if k in ('srcset','imagesrcset','ping'):
                    _need(not re.search(r'(?:[a-z][a-z0-9+.-]*:|//|\\)',v,re.I))
            if k=='style' and v:_need(not _REMOTE.search(v))
        if tag=='meta':
            _need((attr.get('http-equiv') or '').strip().lower()!='refresh')
            if self.ad_mode and attr.get('name')=='google-adsense-account':
                value=attr.get('content')
                _need(self.head and self.ad_account is None and set(attr)=={'name','content'} and
                      isinstance(value,str) and re.fullmatch(r'ca-pub-[0-9]{16}',value))
                raw=self.get_starttag_text()
                at=self.source_offset()
                self.ad_account=(value,at,at+len(raw))
        if tag=='head':
            _need(not self.head_seen and not self.body and not self.nesting)
            self.head=self.head_seen=True
        elif tag=='body':
            _need(not self.head and not self.body and not self.nesting)
            self.body=True
        if tag in ('template','noscript'):self.nesting.append(tag)

        if tag=='script':
            _need(not self.nesting and not self.open_script and (not self.head or self.head_sub is None))
            raw=self.get_starttag_text()
            at=self.source_offset()
            source=attr.get('src')
            host=_telemetry(source) if not self.ad_mode and isinstance(source,str) else None
            ad=_AD_SOURCE.fullmatch(source) if self.ad_mode and isinstance(source,str) else None
            if ad:
                _need(self.head and self.one is None and self.ad_account and self.ad_account[0]==ad[1] and
                      _raw_tag(raw,attr,{'src':source,'async':None,'crossorigin':'anonymous'}))
                kind='omit'
                value=('pagead2.googlesyndication.com',source,ad[1])
            elif host:
                uuid=attr.get('data-website-id')
                _need(self.head and self.one is None and isinstance(uuid,str) and _UUID.fullmatch(uuid)
                      and _raw_tag(raw,attr,{'src':source,'defer':None,'data-website-id':uuid}))
                kind='omit'
                value=(host,source,uuid)
            else:
                t=(attr.get('type') or '').strip().lower()
                if not source:
                    _need('src' not in attr and t in _ALLOWED_TYPES|{'application/json','application/ld+json'}
                          and set(attr)<={'type','id'})
                    kind='inert' if t in ('application/json','application/ld+json') else 'inline'
                    value=None
                else:
                    _need(set(attr)<={'src','type','defer'} and (attr.get('defer') in (None,'','defer'))
                          and t in _ALLOWED_TYPES)
                    rel=source[2:] if source.startswith('./') else source
                    _need(_path(rel) and PurePosixPath(rel).suffix.lower()=='.js' and len(self.js)<_MAX_ASSETS)
                    _need(rel not in self.js)
                    self.js.append(rel)
                    kind='local';value=None
            self.open_script=(at,at+len(raw),kind,value)
            return

        if self.head and tag not in ('head',*tuple(_IN_HEAD_VOID)):
            if not self.nesting:
                _need(self.head_sub is None and tag in ('title','style'))
                self.head_sub=tag

    def handle_startendtag(self,tag,attrs):
        _need(tag not in ('script','head','body','template','noscript','title','style'))
        self.handle_starttag(tag,attrs)

    def handle_endtag(self,tag):
        if tag in ('template','noscript'):
            _need(self.nesting and self.nesting[-1]==tag)
            self.nesting.pop()
        if tag=='head':
            _need(self.head and not self.nesting and not self.open_script and self.head_sub is None)
            self.head=False
        elif tag=='script':
            _need(self.open_script is not None)
            at,data,kind,value=self.open_script
            here=self.source_offset()
            e=_CLOSE.match(self.text,here)
            _need(e is not None and here>=data)
            inside=self.text[data:here]
            if kind=='omit':
                _need(inside=='')
                self.one=(at,e.end(),value)
            elif kind=='local':
                _need(not inside.strip())
            elif kind=='inline':
                _need(inside.strip() and len(self.inline)<_MAX_ASSETS)
                self.inline.append(inside)
            self.open_script=None
        elif self.head and tag in ('title','style'):
            _need(self.head_sub==tag)
            self.head_sub=None


def _digest(x):
    return sha256(x).hexdigest()


def project(entry,html,read_local):
    """Return the same source minus one approved tag, or None for any ambiguity."""
    try:
        _need(_path(entry) and PurePosixPath(entry).suffix.lower() in ('.html','.htm') and callable(read_local))
        _need(type(html) is bytes and 0<len(html)<=_MAX_HTML and b'\0' not in html)
        raw=html.decode('utf-8')
        ad_mode='https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?' in raw
        scanner=_Scanner(raw,ad_mode)
        scanner.feed(raw)
        scanner.close()
        _need(scanner.one and (scanner.js or scanner.inline) and len(scanner.js)+len(scanner.inline)<=_MAX_ASSETS and scanner.head_seen and not scanner.head
              and not scanner.nesting and not scanner.head_sub and not scanner.open_script)
        at,end,(host,url,identifier)=scanner.one
        preserved=raw[:at]+raw[end:]
        def independent(text):
            lowered=text.casefold()
            return (host not in lowered and url not in lowered and identifier not in lowered
                    and not _REF.search(text) and not (ad_mode and _AD_REF.search(text)))
        read_only=preserved
        if ad_mode:
            _,m,n=scanner.ad_account
            _need(n<=at)
            read_only=_FONT_IMPORT.sub('',preserved[:m]+preserved[n:])
        _need(independent(read_only) and not re.search(r'\b(?:url\s*\(\s*[\'"]?\s*https?:|@import\s+[\'"]https?:)',read_only,re.I))

        def local_code(js):
            # An XML namespace appearing as part of an SVG string is an
            # identifier, not a fetch. Do not erase similar bare URLs or
            # calls to any network function from the dependency check.
            scan_code=re.sub(r'''<svg\s+xmlns=(["'])http://www\.w3\.org/2000/svg\1''','<svg',js) if ad_mode else js
            return independent(js) and not _REMOTE.search(scan_code) and not _MODULE.search(js)
        for js in scanner.inline:
            _need(len(js.encode('utf-8'))<=_MAX_JS and local_code(js))
        sources=[];total=len(html)
        for rel in scanner.js:
            p=(PurePosixPath(entry).parent/rel).as_posix()
            _need(_path(p))
            data=read_local(p)
            _need(type(data) is bytes and 0<len(data)<=_MAX_JS and b'\0' not in data)
            total+=len(data)
            _need(total<=_MAX_TOTAL)
            text=data.decode('utf-8')
            _need(local_code(text))
            sources.append(dict(path=p,sha256=_digest(data)))
        result=preserved.encode('utf-8')
        return dict(html=result,receipt=dict(
            mode='omits-independent-advertising' if ad_mode else 'omits-declared-telemetry',
            version=1,entry=entry,sourceSha256=_digest(html),
            outputSha256=_digest(result),projectionCount=1,retainedLocalScripts=sources,
            retainedInlineScripts=[_digest(js.encode('utf-8')) for js in scanner.inline],
            outgoingRequestMade=False,hostCodeExecuted=False,removedScriptFetched=False,
            remoteScriptIdentityVerified=False,wholeAppBehaviorVerified=False))
    except (ValueError,TypeError,KeyError,OSError,IndexError,AssertionError):
        return None
