"""Fetch one immutable same-commit public browser release, as a distinct input.

No repository execution, credentials, system/browser settings, or redirects to
arbitrary hosts. The signed CDN address never enters receipts.
"""
from __future__ import annotations

import hashlib,json,os,re,secrets,time
from urllib import error,request
from urllib.parse import urlsplit

from backend.core import ROOT,DATA
from backend.evidence_reel import secure,sha,read
from tools import pinned_browser_release as P
from tools.job_storage import archive_dir,archive_path
from tools.media_workspace import enough_for,media_headroom

API="https://api.github.com"
CDN="release-assets.githubusercontent.com"
META_LIMIT=1536*1024

class NoHop(request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def location(raw):
    if (not isinstance(raw,str) or not 25<len(raw)<=4096 or
        not re.fullmatch(r"[!-~]+",raw) or "\\" in raw):
        raise P.Refuse("invalid_official_release_archive_location")
    u=urlsplit(raw)
    if (u.scheme!="https" or u.netloc!=CDN or u.username or u.password or u.fragment
        or not re.fullmatch(r"/github-production-release-asset(?:-[A-Za-z0-9_-]+)?/[0-9]+/[0-9a-fA-F-]{36}",u.path)
        or not u.query):
        raise P.Refuse("invalid_official_release_archive_location")
    return raw


def _read(response,limit,deadline,exact=None):
    if getattr(response,"status",200)!=200:
        raise P.Refuse("official_release_unavailable")
    enc=response.headers.get("Content-Encoding","identity").strip().lower()
    if enc not in ("","identity"):
        raise P.Refuse("unexpected_official_release_content_encoding")
    length=response.headers.get("Content-Length")
    if length and (not length.isdigit() or int(length)>limit or (exact is not None and int(length)!=exact)):
        raise P.Refuse("official_release_size_mismatch")
    parts=[];size=0
    while True:
        if time.monotonic()>deadline:raise P.Refuse("official_release_connection_timed_out")
        chunk=response.read(min(65536,limit+1-size))
        if not chunk:break
        size+=len(chunk)
        if size>limit:raise P.Refuse("official_release_size_mismatch")
        parts.append(chunk)
    if exact is not None and size!=exact:raise P.Refuse("official_release_size_mismatch")
    return b"".join(parts)


def _store(data,h):
    try:enough_for(ROOT,media_headroom()+len(data)+65536)
    except (OSError,ValueError):raise P.Refuse("copy_disk_headroom_for_official_release") from None
    into=archive_dir(new=True)
    if not into.is_relative_to(ROOT):raise P.Refuse("release_cache_must_be_inside_copy")
    into.mkdir(exist_ok=True,parents=True)
    path=archive_path(h+".zip",new=True)
    if path.is_file():
        if sha(path)!=h:raise P.Refuse("existing_normalized_release_digest_mismatch")
        return path
    if not path.is_relative_to(ROOT):raise P.Refuse("release_cache_must_be_inside_copy")
    staging=secure(into,"incoming-"+secrets.token_hex(12)+".part")
    try:
        with staging.open("xb") as out:
            if out.write(data)!=len(data):raise P.Refuse("partial_normalized_release_write")
        if sha(staging)!=h:raise P.Refuse("normalized_release_write_digest_mismatch")
        try:os.link(staging,path)
        except FileExistsError:pass
        if sha(path)!=h:raise P.Refuse("existing_normalized_release_digest_mismatch")
    finally:
        if staging.is_file():staging.unlink()
    return path


def acquire(repo,revision,*,_open=None,_save=_store):
    """Return (derived ZIP path, derived SHA, non-navigable immutable lineage)."""
    P.identity(repo,revision)
    deadline=time.monotonic()+36
    opener=_open or request.build_opener(request.ProxyHandler({}),NoHop()).open
    base="/repos/"+repo
    def send(url,accept,*,api):
        remaining=deadline-time.monotonic()
        if remaining<.10:raise P.Refuse("official_release_connection_timed_out")
        headers={"User-Agent":"StudioDot-ScopedBrowserRelease/1.0","Accept":accept,"Accept-Encoding":"identity"}
        if api:headers["X-GitHub-Api-Version"]="2022-11-28"
        return opener(request.Request(url,headers=headers),timeout=min(7,remaining))
    def get_json(path):
        tail=path[len(base):]
        if not path.startswith(base+"/") or not re.fullmatch(
              r"(?:/releases[?]per_page=30&page=[1-3]|/git/ref/tags/(?:[A-Za-z0-9_.+-]|%2F){1,480}|/git/tags/[0-9a-f]{40})",tail):
            raise P.Refuse("unexpected_official_release_api_endpoint")
        with send(API+path,"application/vnd.github+json",api=True) as f:
            return json.loads(_read(f,META_LIMIT,deadline))
    q=P.candidate(repo,revision,get_json)
    path=base+"/releases/assets/"+str(q["assetId"])
    if q.get("downloadPath")!=path:raise P.Refuse("unexpected_official_release_api_endpoint")
    try:
        response=send(API+path,"application/octet-stream",api=True)
    except error.HTTPError as e:
        try:
            if e.code!=302:raise P.Refuse("official_release_download_unavailable") from None
            next_url=location(e.headers.get("Location"))
        finally:e.close()
        try:response=send(next_url,"application/octet-stream",api=False)
        except (error.URLError,TimeoutError,OSError):raise P.Refuse("official_release_download_unavailable") from None
    except (error.URLError,TimeoutError,OSError):raise P.Refuse("official_release_download_unavailable") from None
    with response:
        asset=_read(response,q["size"],deadline,exact=q["size"])
    form=q["sourceFormat"]
    if form=="single-html":
        normalized,details=P.normalize_html(asset,repo,revision,q["digest"],q["name"])
    else:
        normalized,details=P.normalize(asset,repo,revision,q["digest"])
    h=hashlib.sha256(normalized).hexdigest()
    if h!=details.get("derivedSha256"):raise P.Refuse("normalized_release_digest_mismatch")
    out=_save(normalized,h)
    lineage={"schema":"studio/author-browser-release/v1","repository":repo,"revision":revision,
             "assetId":q["assetId"],"releaseId":q["releaseId"],"assetName":q["name"],
             "assetBytes":q["size"],"tag":q["tag"],"immutableRelease":True,"sourceFormat":form,
             "sourceDigest":q["digest"],"derivedSha256":h,"sourceEntry":details["sourceEntry"],
             "sourceBuildReproduced":False,"hostExecutedProjectCode":False}
    return out,h,lineage

def verify_lineage(doc,repo,revision,derived):
    """Independently bind parent source and derivative before author-release export."""
    if not isinstance(doc,dict) or doc.get("recoveryMode")!="author-browser-release":return False
    d=doc.get("authorRelease")
    original=doc.get("sourceArchiveSha256")
    if not (isinstance(d,dict) and d.get("schema")=="studio/author-browser-release/v1" and
            isinstance(original,str) and re.fullmatch("[0-9a-f]{64}",original) and original!=derived and
            re.fullmatch("diag-[0-9a-f]{18}",str(doc.get("parent",""))) and doc.get("firstPass") is False and
            doc.get("repo")==d.get("repository")==repo and doc.get("revision")==d.get("revision")==revision and
            doc.get("archiveSha256")==d.get("derivedSha256")==derived and d.get("immutableRelease") is True and
            P.DIGEST.fullmatch(str(d.get("sourceDigest",""))) and P.obj_id(d.get("assetId")) and
            P.obj_id(d.get("releaseId")) and d.get("sourceBuildReproduced") is False and
            d.get("hostExecutedProjectCode") is False):
        return False
    form=d.get("sourceFormat","browser-zip")  # Earlier receipts were ZIP only.
    if (form not in ("browser-zip","single-html") or P.artifact_format(d.get("assetName"))!=form or
        form=="single-html" and d.get("sourceEntry")!=d["assetName"]):
        return False
    try:
        parent=read(secure(DATA,"diagnoses",doc["parent"]+".json"),500000)
        if (parent.get("id")!=doc["parent"] or parent.get("sourceClass")!="public-github" or
            parent.get("repo")!=repo or parent.get("revision")!=revision or parent.get("archiveSha256")!=original or
            parent.get("officialSource")!="https://codeload.github.com/"+repo+"/zip/"+revision):
            return False
        a=archive_path(parent.get("archiveName") or original+".zip")
        return a.is_file() and sha(a)==original
    except (OSError,ValueError):return False
