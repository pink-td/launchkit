"""Plan and rewrite digest-locked classic cdnjs scripts. Never downloads or runs code."""
import base64,binascii,hashlib,hmac,re
from html.parser import HTMLParser
from urllib.parse import urlsplit

MAX_HTML=512*1024
MAX_SCRIPT=2*1024*1024
MAX_TOTAL=8*1024*1024
MAX_SCRIPTS=12
PREFIX="__studio_cdn__"
VER=re.compile(r"(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+){0,5})?")
SEG=re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@+-]{0,100}")
SRI=re.compile(r"(sha256|sha384|sha512)-([0-9A-Za-z+/]+={0,2})")
ATTR=re.compile(r"""([A-Za-z_:][-A-Za-z0-9_.:]*)[ \t\r\n\f]*(?:=[ \t\r\n\f]*(?:"([^"]*)"|'([^']*)'|([^ \t\r\n\f<>]+)))?""")
WS=" \t\r\n\f"
RISK={"svg","math","template","noscript","iframe","object","textarea","title","xmp","noembed","noframes","plaintext"}
CLASSIC={"","text/javascript","application/javascript","text/ecmascript","application/ecmascript"}

class Refuse(ValueError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)

def need(ok,reason):
    if not ok:raise Refuse(reason)

def _qualified(url):
    need(30<len(url)<=300 and re.fullmatch(r"[\x21-\x7e]+",url),"cdn_script_not_canonical")
    try:u=urlsplit(url)
    except ValueError:raise Refuse("cdn_script_not_canonical") from None
    pre="https://cdnjs.cloudflare.com/ajax/libs/"
    need(url.startswith(pre) and url=="https://cdnjs.cloudflare.com"+u.path and not any(c in url for c in "?#%\\")
         and not u.query and not u.fragment and u.netloc=="cdnjs.cloudflare.com","cdn_script_not_canonical")
    p=url[len(pre):].split("/")
    need(3<=len(p)<=8 and len(p[1])<=64 and VER.fullmatch(p[1]) and p[-1].endswith(".js")
         and all(SEG.fullmatch(x) and ".." not in x and not x.endswith(".") for x in [p[0],*p[2:]]),
         "cdn_script_not_canonical")

def _digest(text):
    m=SRI.fullmatch(text) if isinstance(text,str) else None
    need(m,"cdn_script_requires_one_sri")
    alg,b64=m.groups()
    try:v=base64.b64decode(b64,validate=True)
    except (ValueError,binascii.Error):raise Refuse("cdn_script_requires_one_sri") from None
    need(len(v)=={"sha256":32,"sha384":48,"sha512":64}[alg] and base64.b64encode(v).decode("ascii")==b64,
         "cdn_script_requires_one_sri")
    return alg,v.hex()

def _raw_attrs(text):
    need(text[:7].lower()=="<script","cdn_script_raw_tag_invalid")
    i=7;found={}
    while i<len(text):
        j=i
        while i<len(text) and text[i] in WS:i+=1
        if text[i:]==">":return found
        need(i>j,"cdn_script_raw_tag_invalid")
        m=ATTR.match(text,i)
        need(m,"cdn_script_raw_tag_invalid")
        key=m.group(1).lower()
        need(key not in found,"cdn_script_duplicate_attr")
        which=next((n for n in (2,3,4) if m.group(n) is not None),None)
        if which is None:
            found[key]=(None,None,None,False)
            i=m.end(1)
        else:
            val=m.group(which)
            if which==4:need(not any(c in val for c in ('"', "'", "=", chr(96))),"cdn_script_raw_tag_invalid")
            found[key]=(val,m.start(which),m.end(which),which in (2,3))
            i=m.end()
    raise Refuse("cdn_script_raw_tag_invalid")

def _remoteish(src):
    src="".join(c for c in src.strip() if c not in "\r\n\t")
    return src.startswith(("//","\\","#")) or "\\" in src or bool(re.match(r"^[^/?#]*:",src))

class _Parser(HTMLParser):
    def __init__(self,doc):
        super().__init__(convert_charrefs=False)
        self.doc=doc
        self.lines=[0,*[m.end() for m in re.finditer("\n",doc)]]
        self.inert=[]
        self.scope=[]
        self.items=[]
        self.seen=set()
        self.has_base=False

    def handle_starttag(self,tag,attrs):
        if tag in RISK:self.inert.append(tag)
        if tag in ("head","body"):self.scope.append(tag)
        if tag=="base" and any(k=="href" for k,_ in attrs):self.has_base=True
        if tag!="script":return
        refs=[v for k,v in attrs if k=="src"]
        if not refs:return
        need(len(refs)==1,"cdn_script_duplicate_attr")
        ref=refs[0]
        if not isinstance(ref,str) or not _remoteish(ref):return
        need(not self.inert and self.scope,"cdn_script_requires_head_or_body")
        _qualified(ref)
        need(len(self.items)<MAX_SCRIPTS and ref not in self.seen,"cdn_script_limit_or_duplicate")
        a=_raw_attrs(self.get_starttag_text())
        null=(None,None,None,False)
        src=a.get("src",null); sri=a.get("integrity",null); origin=a.get("crossorigin",null)
        mode=a.get("type",("",None,None,True))
        need(src[3] and src[0]==ref and sri[3] and origin[3] and origin[0]=="anonymous" and
             isinstance(mode[0],str) and mode[0].lower() in CLASSIC and
             not {"nomodule","language","attributionsrc"}.intersection(a),"cdn_script_attrs_not_admitted")
        alg,digest=_digest(sri[0])
        lineno,col=self.getpos()
        char=self.lines[lineno-1]+col
        start=len(self.doc[:char+src[1]].encode("utf8"));end=start+len(ref)
        stub="sha-"+digest+"-"+hashlib.sha256(ref.encode("ascii")).hexdigest()[:16]+".js"
        self.items.append(dict(url=ref,integrity=sri[0],algorithm=alg,digestHex=digest,
                              virtualPath="./"+PREFIX+"/"+stub,start=start,end=end))
        self.seen.add(ref)

    def handle_startendtag(self,tag,attrs):
        if tag=="script" and any(k=="src" for k,_ in attrs):raise Refuse("cdn_script_raw_tag_invalid")

    def handle_endtag(self,tag):
        if tag in RISK and self.inert and self.inert[-1]==tag:self.inert.pop()
        if tag in ("head","body") and self.scope and self.scope[-1]==tag:self.scope.pop()

def plan(html):
    """Bounded ordered records, with exact original UTF-8 byte spans."""
    need(type(html) is bytes and 0<len(html)<=MAX_HTML and b"\0" not in html and PREFIX.encode() not in html.lower(),
         "cdn_html_not_admitted")
    try:doc=html.decode("utf8")
    except UnicodeError:raise Refuse("cdn_html_not_utf8") from None
    h=_Parser(doc)
    try:h.feed(doc);h.close()
    except AssertionError:raise Refuse("cdn_html_not_admitted") from None
    need(not h.items or not h.has_base,"cdn_script_base_url_not_allowed")
    return h.items

def rewrite(html,expected,bytes_by_url):
    """Check caller-supplied bytes and replace only the planned src value spans."""
    fresh=plan(html)
    need(type(expected) is list and expected==fresh,"cdn_plan_does_not_match_original")
    need(type(bytes_by_url) is dict and set(bytes_by_url)=={x["url"] for x in fresh},"cdn_assets_do_not_match_plan")
    mapped={};receipt=[];out=[];cursor=total=0
    for row in fresh:
        raw=bytes_by_url[row["url"]]
        need(type(raw) is bytes and 0<len(raw)<=MAX_SCRIPT and b"\0" not in raw,"cdn_asset_size_or_binary")
        total+=len(raw)
        need(total<=MAX_TOTAL,"cdn_assets_over_budget")
        actual=hashlib.new(row["algorithm"],raw).hexdigest()
        need(hmac.compare_digest(actual,row["digestHex"]),"cdn_asset_sri_mismatch")
        try:raw.decode("utf-8-sig")
        except UnicodeError:raise Refuse("cdn_script_not_utf8") from None
        a,b=row["start"],row["end"]
        need(cursor<=a<b and html[a:b]==row["url"].encode("ascii"),"cdn_script_byte_span_invalid")
        path=row["virtualPath"]
        key=path[2:]
        need(key not in mapped,"cdn_virtual_path_collision")
        out.extend((html[cursor:a],path.encode("ascii")));cursor=b
        mapped[key]=raw
        receipt.append(dict(url=row["url"],integrity=row["integrity"],virtualPath=path,bytes=len(raw),
                            localSha256=hashlib.sha256(raw).hexdigest()))
    out.append(html[cursor:])
    return b"".join(out),mapped,dict(mode="locked-classic-cdnjs-sri-v1",assets=receipt,
                                    codeExecuted=False,networkAccessed=False)
