"""Offline, auditable projection of two reviewed Bootstrap 5.3.7 release files.

No JS, installer, npm resolver, or project configuration is executed. Acquisition
requires the exact official immutable archive and separately served official CDN
bytes. Chromium sees only the existing reserved same-origin generated namespace.
"""
from __future__ import annotations

import base64,hashlib,hmac,io,json,os,re,secrets,tarfile,time
from html.parser import HTMLParser
from urllib import request

from tools import locked_cdn_assets as C

VERSION="5.3.7"
JSDELIVR="https://cdn.jsdelivr.net/npm/bootstrap@"+VERSION+"/"
PACKAGE_URL="https://registry.npmjs.org/bootstrap/-/bootstrap-"+VERSION+".tgz"
PUBLISHER_COMMIT="e0032ae6a5a628a51a8552091816cec09b6434df"
PUBLISHER="https://raw.githubusercontent.com/twbs/bootstrap/"+PUBLISHER_COMMIT+"/"
TAR_BYTES=1680092
TAR_SHA256="b4dbef1ed7465702272fee8280e4cd57dac51075b21edb60634f6ae5fddb7b55"
TAR_SRI="sha512-7KgiD8UHjfcPBHEpDNg+zGz8L3LqR3GVwqZiBRFX04a1BCArZOz1r2kjly2HQ0WokqTO0v1nF+QAt8dsW4lKlw=="
LICENSE_SHA="4620c84ad5ce8602ff65640ed6b7c8b78ebb9e036584f0ebc1ccc88206a4bb51"
CSS="dist/css/bootstrap.min.css"
JS="dist/js/bootstrap.bundle.min.js"
_FILES={
    CSS:(232018,"cd1826581e4f2b80af4f1e05897b316c7698441063cffaefbbdeec382ee4cd72",
         "sha384-LN+7fdVzj6u52u30Kp6M/trliBMCMKTyK833zpbD+pXdCLuTusPj697FH4R/5mcr","text/css","link","href"),
    JS:(80821,"35f4547d9364111aca4850347356bc5660a994f0d8b694d88f995098a7b547fa",
        "sha384-ndDqU0Gzau9qJ1lfW4pNLlhNTkCfHzAVBReH9diLvGRem5+R9g2FzA8ZGN954O5Q","text/javascript","script","src"),
}
PROFILE="reviewed-bootstrap-5-3-7-v1"
MAX_CACHE=460000
_MIT="MIT"
_HTTPS="https://cdn.jsdelivr.net/npm/bootstrap"
_QUALIFIED={JSDELIVR+k:k for k in _FILES}
_DOC=(
    "https://registry.npmjs.org/bootstrap/"+VERSION,
    PUBLISHER+"config.yml",
    PUBLISHER+"LICENSE",
)


def _need(check,suffix):
    C.need(check,"cdn_reviewed_bootstrap_"+suffix)


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _sri(raw,alg):
    return alg+"-"+base64.b64encode(hashlib.new(alg,raw).digest()).decode("ascii")


def _pin(path,raw):
    size,sha,sri,*_=_FILES[path]
    return (type(raw) is bytes and len(raw)==size and hmac.compare_digest(_digest(raw),sha)
            and hmac.compare_digest(_sri(raw,"sha384"),sri))


def _package(tgz):
    _need(type(tgz) is bytes and len(tgz)==TAR_BYTES and hmac.compare_digest(_digest(tgz),TAR_SHA256)
          and hmac.compare_digest(_sri(tgz,"sha512"),TAR_SRI),"published_tar_digest_mismatch")
    expected={*map(lambda x:"package/"+x,_FILES),"package/LICENSE","package/package.json"}
    rows={}; members=total=0
    try:
        with tarfile.open(fileobj=io.BytesIO(tgz),mode="r|gz") as f:
            for m in f:
                members+=1
                total+=m.size
                _need(members<=320 and 0<=total<=15_000_000 and m.name.startswith("package/")
                      and not any(x in ("",".","..") for x in m.name.strip("/").split("/"))
                      and (m.isfile() or m.isdir()),"published_tar_layout_invalid")
                if m.name not in expected:continue
                _need(m.name not in rows and m.isfile() and 0<m.size<=330000,"published_tar_member_invalid")
                body=f.extractfile(m)
                _need(body is not None,"published_tar_member_invalid")
                v=body.read(m.size+1)
                _need(len(v)==m.size,"published_tar_member_invalid")
                rows[m.name]=v
    except (OSError,tarfile.TarError) as exc:
        raise C.Refuse("cdn_reviewed_bootstrap_published_tar_invalid") from exc
    _need(set(rows)==expected,"published_tar_files_missing")
    from tools.locked_cdn_fetch import _no_dup
    try:record=json.loads(rows["package/package.json"],object_pairs_hook=_no_dup)
    except (UnicodeError,ValueError):raise C.Refuse("cdn_reviewed_bootstrap_package_metadata_invalid") from None
    _need(type(record) is dict and (record.get("name"),record.get("version"),record.get("license"))==("bootstrap",VERSION,_MIT)
          and hmac.compare_digest(_digest(rows["package/LICENSE"]),LICENSE_SHA),"package_identity_or_license_mismatch")
    assets={p:rows["package/"+p] for p in _FILES}
    _need(all(_pin(p,b) for p,b in assets.items()),"published_file_digest_mismatch")
    return assets


def _attrs(raw,tag):
    """Get byte offsets without accepting general malformed tag syntax.

    HTML accepts a missing space after a quoted attribute. Only the reviewed
    stylesheet's adjacent rel="stylesheet"integrity="…" pattern is admitted.
    This does not change or drop the source's integrity attribute.
    """
    num=1+len(tag)
    _need(raw[:num].lower()=="<"+tag,"tag_not_canonical")
    found={}; prior=None; i=num
    while i<len(raw):
        j=i
        while i<len(raw) and raw[i] in C.WS:i+=1
        if raw[i:]==">":return found
        m=C.ATTR.match(raw,i)
        _need(m is not None,"tag_not_canonical")
        key=m[1].lower()
        val_group=next((k for k in (2,3,4) if m[k] is not None),None)
        quoted=val_group in (2,3)
        value=m[val_group] if val_group else None
        known_rel_join=(tag,key,prior)==("link","integrity","rel") and found["rel"][:2]==("stylesheet",True)
        _need((i>j or known_rel_join and quoted) and key not in found,"tag_not_canonical")
        if val_group==4:
            _need(not any(x in value for x in ('"', "'", "=", chr(96))),"tag_not_canonical")
        found[key]=(value,quoted,m.start(val_group) if val_group else 0,m.end(val_group) if val_group else 0)
        prior=key
        i=m.end() if val_group else m.end(1)
    raise C.Refuse("cdn_reviewed_bootstrap_tag_not_canonical")


class _Parser(HTMLParser):
    def __init__(self,html):
        super().__init__(convert_charrefs=False)
        self.html=html; self.lines=[0,*[m.end() for m in re.finditer("\n",html)]]
        self.rows=[]; self.scope=[]; self.inert=[]; self.foreign=False; self.blocks=False; self.open_script=False

    def handle_starttag(self,tag,attrs):
        if tag in C.RISK:self.inert.append(tag)
        if tag in ("head","body"):self.scope.append(tag)
        if tag=="base" or tag=="meta" and any(k=="http-equiv" and (v or "").lower().strip()=="refresh" for k,v in attrs):
            self.blocks=True
        source="src" if tag=="script" else "href" if tag=="link" else None
        if not source:return
        refs=[v for k,v in attrs if k==source and isinstance(v,str) and C._remoteish(v)]
        if not refs:return
        remote=refs[0]; path=_QUALIFIED.get(remote)
        if path is None and not remote.casefold().startswith(_HTTPS):
            self.foreign=True
            return
        _need(len(refs)==1 and path and bool(self.scope) and not self.inert,"version_path_origin_or_context_refused")
        _,_,known_sri,_,kind,attr=_FILES[path]
        _need((tag,source)==(kind,attr) and all(row["path"]!=path for row in self.rows),"asset_tag_or_duplicate_refused")
        raw=self.get_starttag_text(); a=_attrs(raw,tag)
        val,quoted,start,end=a.get(source,(None,False,0,0))
        _need(val==remote and quoted and dict(attrs).get(source)==remote,"asset_url_not_literal")
        origin=a.get("crossorigin",("anonymous",True))
        _need(origin[:2]==("anonymous",True),"crossorigin_not_anonymous")
        if "integrity" in a:
            _need(a["integrity"][:2]==(known_sri,True),"author_integrity_mismatch")
        if tag=="script":
            allowed={"src","integrity","crossorigin","type","async","defer"}
            _need(set(a)<=allowed and a.get("type",("",True))[0] in C.CLASSIC and
                  all(a[k][0] in (None,"",k) for k in ("async","defer") if k in a),"asset_script_attributes_refused")
            self.open_script=True
        else:
            allowed={"href","rel","integrity","crossorigin"}
            _need(set(a)<=allowed and a.get("rel",(None,False))[:2]==("stylesheet",True),"asset_stylesheet_attributes_refused")
        line,col=self.getpos()
        begin=self.lines[line-1]+col
        virtual="./"+C.PREFIX+"/reviewed-"+_FILES[path][1][:32]+("."+path.rsplit(".",1)[-1])
        self.rows.append(dict(path=path,url=remote,virtualPath=virtual,start=begin+start,end=begin+end,
                              insertAt=None if "integrity" in a else begin+len(raw)-1,sourceSRI="integrity" in a))

    def handle_startendtag(self,tag,attrs):
        if tag=="script" and any(k=="src" for k,_ in attrs):
            if any(isinstance(v,str) and v.startswith(_HTTPS) for k,v in attrs if k=="src"):
                raise C.Refuse("cdn_reviewed_bootstrap_self_closed_script")
        self.handle_starttag(tag,attrs)

    def handle_data(self,data):
        if self.open_script:_need(not data.strip(),"external_script_inline_content_refused")

    def handle_endtag(self,tag):
        if tag in C.RISK and self.inert and self.inert[-1]==tag:self.inert.pop()
        if tag in ("head","body") and self.scope and self.scope[-1]==tag:self.scope.pop()
        if tag=="script":self.open_script=False


def possible(html):
    """Cheap suggestion to run only the existing official preflight stage."""
    return type(html) is bytes and any(url.encode("ascii") in html for url in _QUALIFIED)


def plan(html):
    if type(html) is not bytes or b"cdn.jsdelivr.net/npm/bootstrap" not in html.lower():return []
    _need(0<len(html)<=C.MAX_HTML and b"\0" not in html and C.PREFIX.encode() not in html.lower(),"html_not_admitted")
    try:doc=html.decode("utf8")
    except UnicodeError:raise C.Refuse("cdn_reviewed_bootstrap_html_not_utf8") from None
    h=_Parser(doc);h.feed(doc);h.close()
    if h.rows:_need(not h.blocks and not h.foreign and not h.open_script,"other_external_dependency_or_document_redirect")
    return h.rows


def rewrite(html,rows,assets):
    _need(rows and rows==plan(html) and type(assets) is dict and set(assets)==set(_FILES)
          and all(_pin(p,b) for p,b in assets.items()),"rewrite_without_audited_bytes")
    effective=html.decode("utf8")
    edits=[]
    for item in rows:
        a,b=item["start"],item["end"]
        _need(effective[a:b]==item["url"],"rewritten_span_refused")
        edits.append((a,b,item["virtualPath"]))
        if (offset:=item["insertAt"]) is not None:
            edits.append((offset,offset,' integrity="'+_FILES[item["path"]][2]+'"'))
    for a,b,new in sorted(edits,reverse=True):
        effective=effective[:a]+new+effective[b:]
    by_path={r["virtualPath"][2:]:assets[r["path"]] for r in rows}
    receipt=dict(
        mode="reviewed-bootstrap-release-offline", profile=PROFILE, version=VERSION,
        publisherCommit=PUBLISHER_COMMIT,publisherConfiguration=_DOC[1],licenseSPDX=_MIT,licenseSHA256=LICENSE_SHA,
        npmVersionMetadata=_DOC[0], npmReleaseArchive=PACKAGE_URL,npmArchiveSHA256=TAR_SHA256,npmArchiveIntegrity=TAR_SRI,
        independentlyCrossCheckedCDNBytes=True,noProjectScripts=True,runtimeNetworkAccessed=False,
        sourceHtmlSHA256=_digest(html),projectedHtmlSHA256=_digest(effective.encode("utf8")),
        assets=[dict(source=r["url"],publisherFile=PUBLISHER+r["path"],sha256=_FILES[r["path"]][1],
                     sri=_FILES[r["path"]][2],explicitSourceSRI=r["sourceSRI"],virtualPath=r["virtualPath"]) for r in rows])
    return effective.encode("utf8"),by_path,receipt


def _cache():
    from tools import locked_cdn_fetch as F
    return F._inside(F.CACHE/(PROFILE+".json"))


def _read():
    from tools.locked_cdn_fetch import _no_dup
    path=_cache()
    if not path.exists():return None
    _need(path.is_file() and 0<path.stat().st_size<=MAX_CACHE,"cache_layout_invalid")
    try:
        with path.open("rb") as f:raw=f.read(MAX_CACHE+1)
        got=json.loads(raw,object_pairs_hook=_no_dup)
        _need(type(got) is dict and set(got)=={"profile","files"} and got["profile"]==PROFILE and
              set(got["files"])==set(_FILES),"cache_identity_mismatch")
        assets={p:base64.b64decode(v,validate=True) for p,v in got["files"].items()}
    except (TypeError,ValueError,AttributeError,UnicodeError,OSError) as exc:
        if isinstance(exc,C.Refuse):raise
        raise C.Refuse("cdn_reviewed_bootstrap_cache_invalid") from None
    _need(all(_pin(p,b) for p,b in assets.items()),"cache_file_digest_mismatch")
    return assets


def _bounded_same(opener,url,limit,mimes,deadline):
    from tools.locked_cdn_fetch import _bounded
    try:return _bounded(opener,url,limit,mimes,deadline)
    except C.Refuse as exc:
        if exc.code!="official_cdnjs_transport_unavailable":raise
        return _bounded(opener,url,limit,mimes,deadline)


def _fetch(opener,deadline):
    from tools import locked_cdn_fetch as F
    if opener is None:opener=request.build_opener(request.ProxyHandler({}),F.NoHop()).open
    assets=_package(_bounded_same(opener,PACKAGE_URL,TAR_BYTES,F.NPM_TGZ_MIME,deadline))
    for path,body in assets.items():
        mimes={"text/css"} if path==CSS else F.JS_MIME
        raw=_bounded_same(opener,JSDELIVR+path,_FILES[path][0],mimes,deadline)
        _need(_pin(path,raw) and hmac.compare_digest(raw,body),"npm_and_official_cdn_bytes_differ")
    return assets


def _publish(assets):
    from tools import locked_cdn_fetch as F
    from tools.media_workspace import enough_for,media_headroom
    p=_cache()
    raw=json.dumps({"profile":PROFILE,"files":{k:base64.b64encode(v).decode("ascii") for k,v in assets.items()}},
                   separators=(",",":"),sort_keys=True).encode("ascii")
    _need(len(raw)<=MAX_CACHE,"cache_size_invalid")
    enough_for(F.ROOT,media_headroom()+len(raw))
    p.parent.mkdir(exist_ok=True)
    temp=F._inside(p.parent/(secrets.token_hex(18)+".part"))
    try:
        with temp.open("xb") as f:_need(f.write(raw)==len(raw),"cache_write_incomplete")
        try:os.link(temp,p)
        except FileExistsError:pass
    finally:
        if temp.is_file():temp.unlink()
    _need(_read()==assets,"cache_existing_bytes_differ")


def prepare(html,*,fetch=False,opener=None):
    rows=plan(html)
    if not rows:return None
    assets=_read()
    missing=assets is None
    if missing:
        _need(fetch,"fixed_release_not_preflighted")
        assets=_fetch(opener,time.monotonic()+28)
    result=rewrite(html,rows,assets)
    if missing:_publish(assets)
    return result
