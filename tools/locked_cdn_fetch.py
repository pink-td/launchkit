"""Bounded cdnjs catalogue + asset acquisition. Browser workers only read pinned cache."""
from __future__ import annotations

import base64,errno,hashlib,hmac,json,os,re,secrets,ssl,time
from pathlib import Path
from urllib import error,request
from urllib.parse import urlsplit
from tools import locked_cdn_npm as N
from tools import locked_cdn_git as G

from tools import locked_cdn_assets as C

ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/"workbench"/"pinned-cdnjs-v1"
CATALOG="https://api.cdnjs.com/libraries/"
ASSETS="https://cdnjs.cloudflare.com/ajax/libs/"
MAX_CATALOG=512*1024
MAX_CACHE=(C.MAX_SCRIPT*4//3)+128*1024
JS_MIME={"application/javascript","text/javascript","application/x-javascript",
         "text/ecmascript","application/ecmascript"}
LIB=re.compile(r"[a-z0-9][a-z0-9_.-]{0,80}")
NPM_CATALOG=N.API+"/libraries/"
NPM_REGISTRY=N.REGISTRY+"/"
NPM_TGZ_MIME={"application/octet-stream","application/gzip","application/x-gzip","application/x-tar"}
TRANSIENT=getattr(errno,"WSAECONNRESET",10054),errno.ECONNRESET,errno.ETIMEDOUT,errno.ECONNABORTED


class NoHop(request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def _inside(p):
    p=Path(p)
    C.need(p.is_absolute() and p.is_relative_to(CACHE) and p.resolve()==p and ROOT.resolve()==ROOT,
           "cdnjs_cache_outside_the_copy")
    for q in (p,*p.parents):
        if q==ROOT:break
        C.need(not q.is_symlink() and not getattr(q,"is_junction",lambda:False)(),"cdnjs_cache_path_is_reparsed")
    return p


def _ids(row):
    C.need(type(row) is dict,"cdnjs_invalid_acquisition_plan")
    url=row.get("url")
    C._qualified(url)
    name,version,asset=url.removeprefix(ASSETS).split("/",2)
    C.need(bool(LIB.fullmatch(name)),"cdnjs_library_name_not_qualified")
    _alg,_digest=C._digest(row.get("integrity"))
    C.need((_alg,_digest)==(row.get("algorithm"),row.get("digestHex")),"cdnjs_invalid_acquisition_plan")
    return name,version,asset


def _sri_check(raw,integrity):
    alg,digest=C._digest(integrity)
    return hmac.compare_digest(hashlib.new(alg,raw).hexdigest(),digest)


def _no_dup(items):
    row={}
    for k,v in items:
        if k in row:raise ValueError("duplicate key")
        row[k]=v
    return row


def _file(row):
    key=hashlib.sha256((row["url"]+"\0"+row["integrity"]).encode("ascii")).hexdigest()
    return _inside(CACHE/(key+".json"))


def _read_cache(row):
    name,version,asset=_ids(row)
    p=_file(row)
    if not p.is_file():return None
    if not 0<p.stat().st_size<=MAX_CACHE:raise C.Refuse("cdnjs_cached_bytes_over_budget")
    try:
        with p.open("rb") as fp:
            payload=json.loads(fp.read(MAX_CACHE+1),object_pairs_hook=_no_dup)
        info=payload.get("catalogue")
        keys={"name","version","file","url","assetIntegrity","catalogueSha256"}
        valid=(type(info) is dict and set(info) in (keys,keys|{"alternateByteSource"}) and
              info["name"]==name and info["version"]==version and info["file"]==asset and
              info["url"]==CATALOG+name+"/"+version and re.fullmatch("[0-9a-f]{64}",info["catalogueSha256"]))
        C.need(valid and payload.get("assetUrl")==row["url"] and payload.get("sourceIntegrity")==row["integrity"],
               "cdnjs_cache_identity_mismatch")
        raw=base64.b64decode(payload["body"],validate=True)
        C.need(len(raw)==payload.get("bytes") and 0<len(raw)<=C.MAX_SCRIPT and
               _sri_check(raw,row["integrity"]) and _sri_check(raw,info["assetIntegrity"]),
               "cdnjs_cache_digest_mismatch")
        if "alternateByteSource" in info:
            _check_alternate(row,info,raw)
        return raw,info
    except (TypeError,AttributeError,KeyError,UnicodeError,ValueError,OSError) as e:
        if isinstance(e,C.Refuse):raise
        raise C.Refuse("cdnjs_cache_record_invalid") from None


def _bounded(opener,url,limit,mimes,deadline):
    left=deadline-time.monotonic()
    if left<.15:raise C.Refuse("cdnjs_preflight_deadline")
    try:
        req=request.Request(url,headers={"Accept":", ".join(sorted(mimes)),
             "Accept-Encoding":"identity","User-Agent":"StudioDot-PinnedOfflineAsset/1.0"})
        with opener(req,timeout=min(7,left)) as response:
            C.need(response.geturl()==url and response.status==200,"cdnjs_redirect_or_non200")
            C.need(response.headers.get("Content-Type","").split(";",1)[0].strip().lower() in mimes and
                   response.headers.get("Content-Encoding","identity").strip().lower() in ("","identity"),
                   "cdnjs_content_type_invalid")
            size=response.headers.get("Content-Length")
            C.need(not size or size.isdigit() and 0<int(size)<=limit,"cdnjs_declared_size_over_budget")
            out=bytearray()
            while True:
                C.need(time.monotonic()<deadline,"cdnjs_preflight_deadline")
                b=response.read(min(65536,limit+1-len(out)))
                if not b:break
                out.extend(b)
                C.need(len(out)<=limit,"cdnjs_streamed_size_over_budget")
            C.need(out and (not size or len(out)==int(size)),"cdnjs_incomplete_response")
            return bytes(out)
    except error.HTTPError:
        raise C.Refuse("cdnjs_http_status_or_redirect_refused") from None
    except (error.URLError,OSError) as exc:
        problem=exc.reason if isinstance(exc,error.URLError) else exc
        if (not isinstance(problem,ssl.SSLError) and
                (isinstance(problem,(TimeoutError,ConnectionResetError,ConnectionAbortedError)) or
                 getattr(problem,"errno",None) in TRANSIENT)):
            raise C.Refuse("official_cdnjs_transport_unavailable") from None
        raise C.Refuse("cdnjs_uncertified_transport_failure") from None


def _check_alternate(row,info,raw):
    a=info.get("alternateByteSource")
    C.need(type(a) is dict and a.get("cdnUrl")==row["url"] and
           a.get("sourceSri")==row["integrity"] and a.get("cdnCatalogueSri")==info["assetIntegrity"] and
           a.get("cdnLibrary")==info["name"] and a.get("cdnVersion")==info["version"] and
           a.get("assetBytes")==len(raw) and a.get("assetSha256")==hashlib.sha256(raw).hexdigest() and
           a.get("hostExecutedPackageCode") is False,
           "cdnjs_alternate_byte_source_identity_mismatch")
    if a.get("mode")=="official-npm-identical-cdnjs-bytes-v1":
        C.need(a.get("npmVersion")==info["version"] and re.fullmatch(r"[0-9a-f]{64}",a.get("npmTarballSha256","")) and
               isinstance(a.get("npmMemberPath"),str) and a["npmMemberPath"].startswith("package/") and
               type(a.get("npmTarballBytes")) is int and 18<=a["npmTarballBytes"]<=N.MAX_TAR and
               C._digest(a.get("npmTarballSri"))[0]=="sha512","cdnjs_alternate_byte_source_identity_mismatch")
    elif a.get("mode")=="official-github-identical-cdnjs-bytes-v1":
        repo,path,commit,name=(a.get("githubRepo"),a.get("githubPath"),a.get("githubCommit"),info["name"])
        C.need(type(repo) is str and type(path) is str and type(commit) is str and
               G.SHA.fullmatch(commit) and G.SHA.fullmatch(a.get("githubBlobSha","")) and
               a.get("githubExactTag")==info["version"] and a.get("sourceBuildReproduced") is False,
               "cdnjs_alternate_byte_source_identity_mismatch")
        G._repo("https://github.com/"+repo)
        C.need(G._filepath(path) and a.get("upstreamMappingUrl")==G.MAP_ROOT+"/"+name[0]+"/"+name+".json" and
               a.get("githubFixedContentsUrl")==G.API+repo+"/contents/"+path+"?ref="+commit,
               "cdnjs_alternate_byte_source_identity_mismatch")
    else:raise C.Refuse("cdnjs_alternate_byte_source_identity_mismatch")


def _official_npm(opener,deadline,row,listing,proven_library):
    def fetch_json(url):
        u=urlsplit(url)
        C.need(u.scheme=="https" and not u.fragment and
               ((u.netloc=="api.cdnjs.com" and url.startswith(NPM_CATALOG) and
                 bool(re.fullmatch(r"/libraries/[a-z0-9][a-z0-9_.-]{0,80}",u.path)) and
                 u.query=="fields=name%2Cnpm%2Cautoupdate") or
                (u.netloc=="registry.npmjs.org" and url.startswith(NPM_REGISTRY) and
                 not u.query and bool(re.fullmatch(r"/(?:@[a-z0-9][a-z0-9._-]{0,65}%2F)?[a-z0-9][a-z0-9._-]{0,100}/[0-9A-Za-z.-]{5,64}",u.path)))),
               "cdnjs_npm_json_url_not_admitted")
        if u.netloc=="api.cdnjs.com":return proven_library
        return json.loads(_bounded(opener,url,MAX_CATALOG,{"application/json"},deadline),object_pairs_hook=_no_dup)
    def fetch_tar(url,limit):
        u=urlsplit(url)
        C.need(u.scheme=="https" and u.netloc=="registry.npmjs.org" and url.startswith(NPM_REGISTRY) and
               not u.fragment and not u.query and
               bool(re.fullmatch(r"/(?:@[a-z0-9][a-z0-9._-]{0,65}/)?[a-z0-9][a-z0-9._-]{0,100}/-/[a-z0-9][a-z0-9._-]{0,100}-[0-9A-Za-z.-]{5,64}\.tgz",u.path)) and
               type(limit) is int and 18<=limit<=N.MAX_TAR,"cdnjs_npm_archive_url_not_admitted")
        return _bounded(opener,url,limit,NPM_TGZ_MIME,deadline)
    try:
        return N.fallback(row,listing,fetch_json,fetch_tar)
    except N.Refuse as exc:raise C.Refuse(exc.code) from None


def _official_git(opener,deadline,row,listing):
    name,version,asset=_ids(row)
    mapping_url=G.MAP_ROOT+"/"+name[0]+"/"+name+".json"
    target_base=None
    def fetch_json(url):
        nonlocal target_base
        if url==mapping_url:
            raw=_bounded(opener,url,64*1024,{"application/json","text/plain"},deadline)
            record=json.loads(raw,object_pairs_hook=_no_dup)
            (owner,repo),path=G._select(record,name,asset)
            target_base=(G.API+owner+"/"+repo,path)
            return record
        C.need(target_base and url.startswith(target_base[0]),"cdnjs_github_metadata_url_not_admitted")
        target,path=target_base;suffix=url[len(target):];u=urlsplit(url)
        C.need(u.scheme=="https" and u.netloc=="api.github.com" and not u.fragment and
               (suffix in ("","/git/ref/tags/"+version) or
                re.fullmatch(r"/git/tags/[0-9a-f]{40}",suffix) or
                suffix.removeprefix("/contents/"+path+"?ref=")!=suffix and
                G.SHA.fullmatch(suffix.removeprefix("/contents/"+path+"?ref="))),
               "cdnjs_github_metadata_url_not_admitted")
        limit=MAX_CACHE if suffix.startswith("/contents/") else MAX_CATALOG
        return json.loads(_bounded(opener,url,limit,{"application/json"},deadline),object_pairs_hook=_no_dup)
    try:
        return G.fallback(row,listing,fetch_json)
    except G.Refuse as exc:raise C.Refuse(exc.code) from None


def _alternate(opener,deadline,row,listing):
    name,_,_=_ids(row)
    url=NPM_CATALOG+name+"?fields=name%2Cnpm%2Cautoupdate"
    try:
        info=json.loads(_bounded(opener,url,128*1024,{"application/json"},deadline),object_pairs_hook=_no_dup)
    except ValueError as exc:
        if isinstance(exc,C.Refuse):raise
        raise C.Refuse("cdnjs_official_upstream_record_invalid") from None
    C.need(type(info) is dict and info.get("name")==name,"cdnjs_official_upstream_record_invalid")
    auto=info.get("autoupdate")
    if type(auto) is dict and auto.get("source")=="git":
        C.need(info.get("npm") is None,"cdnjs_conflicting_official_sources")
        return _official_git(opener,deadline,row,listing)
    return _official_npm(opener,deadline,row,listing,info)


def _fresh(row,opener,deadline,catalogues):
    name,v,asset=_ids(row)
    place=CATALOG+name+"/"+v
    if place not in catalogues:
        body=_bounded(opener,place,MAX_CATALOG,{"application/json"},deadline)
        try:listing=json.loads(body,object_pairs_hook=_no_dup)
        except ValueError:raise C.Refuse("cdnjs_catalogue_invalid") from None
        catalogues[place]=(listing,hashlib.sha256(body).hexdigest())
    listing,proof=catalogues[place]
    C.need(type(listing) is dict and listing.get("name")==name and listing.get("version")==v and
           isinstance(listing.get("files"),list) and len(listing["files"])<=8000 and asset in listing["files"] and
           isinstance(listing.get("sri"),dict) and asset in listing["sri"],"cdnjs_version_or_asset_not_currently_catalogued")
    expected=listing["sri"][asset]
    C._digest(expected)
    info=dict(name=name,version=v,file=asset,url=place,assetIntegrity=expected,catalogueSha256=proof)
    try:raw=_bounded(opener,row["url"],C.MAX_SCRIPT,JS_MIME,deadline)
    except C.Refuse as exc:
        if exc.code!="official_cdnjs_transport_unavailable":raise
        raw,via=_alternate(opener,deadline,row,listing)
        info["alternateByteSource"]=via
        _check_alternate(row,info,raw)
    C.need(_sri_check(raw,expected) and _sri_check(raw,row["integrity"]),"cdnjs_publisher_or_source_digest_mismatch")
    return raw,info


def _publish(row,raw,proof):
    from tools.media_workspace import enough_for,media_headroom
    expected=_file(row)
    body=json.dumps(dict(assetUrl=row["url"],sourceIntegrity=row["integrity"],catalogue=proof,
                         bytes=len(raw),body=base64.b64encode(raw).decode("ascii")),sort_keys=True,separators=(",",":")).encode("ascii")
    C.need(len(body)<=MAX_CACHE,"cdnjs_cache_bytes_over_budget")
    enough_for(ROOT,media_headroom()+len(body))
    _inside(CACHE).mkdir(exist_ok=True)
    s=_inside(CACHE/(secrets.token_hex(18)+".part"))
    try:
        with s.open("xb") as f:
            if f.write(body)!=len(body):raise C.Refuse("cdnjs_partial_cache_write")
        try:os.link(s,expected)
        except FileExistsError:pass
    finally:
        if s.is_file():s.unlink()
    got=_read_cache(row)
    C.need(got and got[0]==raw and got[1]==proof,"cdnjs_existing_cache_lineage_mismatch")


def prepare(html,*,fetch=False,_open=None):
    """(rewritten_html, same-origin bytes, receipts) or None for no CDN scripts.

    Only registry-preflight callers request fetch; ordinary browser workers
    receive the bytes out of the copy-owned cache and have no network.
    """
    rows=C.plan(html)
    if not rows:return None
    ready={};sources={};missing=[];catalogues={}
    deadline=time.monotonic()+32
    opener=_open
    if fetch and opener is None:opener=request.build_opener(request.ProxyHandler({}),NoHop()).open
    for row in rows:
        hit=_read_cache(row)
        if hit is None:
            if not fetch:raise C.Refuse("locked_cdnjs_catalogue_and_bytes_not_preflighted")
            hit=_fresh(row,opener,deadline,catalogues)
            missing.append((row,*hit))
        ready[row["url"]],sources[row["url"]]=hit
        if sum(len(b) for b in ready.values())>C.MAX_TOTAL:raise C.Refuse("cdn_assets_over_budget")
    rewritten,mapped,receipt=C.rewrite(html,rows,ready)
    # No partial candidate is usable until every catalogue and source digest,
    # byte-span rewrite and aggregate budget have been verified.
    for row,raw,proof in missing:_publish(row,raw,proof)
    for asset in receipt["assets"]:asset["officialCatalogue"]=sources[asset["url"]]
    receipt.update(registryPreflight=bool(fetch),runtimeNetworkAccessed=False,
                   byteChecks="source SRI plus separate official exact-version catalogue SRI",
                   hostExecutedProjectCode=False)
    return rewritten,mapped,receipt
