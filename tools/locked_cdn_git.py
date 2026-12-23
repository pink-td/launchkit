"""Prove identical cdnjs bytes from its official designated GitHub upstream.

Injected, official only JSON callbacks. No source build, arbitrary URL following,
mutable-ref download, script execution, or write occurs in this module.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
from urllib.parse import quote

from tools import locked_cdn_assets as cdn
from tools import locked_cdn_npm as common

MAP_ROOT="https://raw.githubusercontent.com/cdnjs/packages/master/packages"
API="https://api.github.com/repos/"
GITHUB=re.compile(r"(?:git|https)://github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,100})")
SHA=re.compile(r"[0-9a-f]{40}")
EXCLUSION="**/!(*.cjs|*.es)*"
BASIC_GLOBS={"*","*.js","*.min.js","**/*","**/*.js","**/*.min.js"}


class Refuse(ValueError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)


def need(ok,code):
    if not ok:raise Refuse(code)


def _json(cb,url,code):
    try:r=cb(url)
    except Exception as err:raise Refuse(code) from err
    need(type(r) is dict and len(r)<=160,"cdn_git_metadata_invalid")
    return r


def _filepath(path):
    try:return common._parts(path)
    except common.Refuse:raise Refuse("cdn_git_invalid_distribution_path") from None


def _repo(url):
    m=GITHUB.fullmatch(url) if type(url) is str else None
    need(m,"cdn_git_upstream_not_canonical")
    owner,project=m.groups()
    project=project.removesuffix(".git")
    need(project and project not in (".","..") and not project.startswith(".") and
         not project.endswith(".") and ".." not in project,
         "cdn_git_upstream_not_canonical")
    return owner,project


def _matched(pattern,file):
    if pattern==EXCLUSION:
        # Deliberate conservative subset of this known negative extglob;
        # ordinary .js paths only, neither exclusion suffix family.
        name=file.rsplit("/",1)[-1]
        return name.endswith(".js") and not re.search(r"\.(?:cjs|es)(?:[.-]|$)", name.lower())
    if pattern in BASIC_GLOBS:
        if not pattern.startswith("**/") and "/" in file:return False
        if pattern.endswith(".min.js"):return file.endswith(".min.js")
        if pattern.endswith(".js"):return file.endswith(".js")
        return True
    need(not any(c in pattern for c in "*?[]{}!\\%"),"cdn_git_file_mapping_pattern_not_supported")
    _filepath(pattern)
    return pattern==file


def _select(meta,lib,file):
    need(meta.get("name")==lib,"cdn_git_official_library_not_matched")
    repo,auto=meta.get("repository"),meta.get("autoupdate")
    need(type(repo) is dict and repo.get("type")=="git" and type(auto) is dict and auto.get("source")=="git",
         "cdn_git_no_official_git_upstream")
    owned=_repo(repo.get("url"))
    target=_repo(auto.get("target"))
    need(tuple(x.casefold() for x in owned)==tuple(x.casefold() for x in target),"cdn_git_upstream_conflict")
    rules=auto.get("fileMap")
    need(type(rules) is list and 0<len(rules)<=16,"cdn_git_file_mapping_invalid")
    choices=set()
    for group in rules:
        need(type(group) is dict and set(group)<={"basePath","files"} and
             type(group.get("files")) is list and 0<len(group["files"])<=32 and
             type(group.get("basePath")) is str,"cdn_git_file_mapping_invalid")
        raw=group["basePath"]
        if raw in ("",".","./"):prefix=""
        else:
            prefix=raw.removeprefix("./").removesuffix("/")
            _filepath(prefix)
            prefix+="/"
        for pattern in group["files"]:
            need(type(pattern) is str and 0<len(pattern)<=160,"cdn_git_file_mapping_invalid")
            if _matched(pattern.removeprefix("./"),file):
                path=prefix+file
                _filepath(path)
                choices.add(path)
    need(choices,"cdn_git_official_file_mapping_not_matched")
    need(len(choices)==1,"cdn_git_official_file_mapping_ambiguous")
    return owned,choices.pop()


def _commit(base,version,get):
    ref_url=base+"/git/ref/tags/"+quote(version,safe="")
    ref=_json(get,ref_url,"cdn_git_exact_version_ref_unavailable")
    need(ref.get("ref")=="refs/tags/"+version,"cdn_git_exact_version_ref_unverified")
    obj=ref.get("object")
    visited=set();tag_chain=[]
    for _ in range(5):
        need(type(obj) is dict and type(obj.get("sha")) is str and SHA.fullmatch(obj["sha"])
             and obj["sha"] not in visited,"cdn_git_tag_object_unverified")
        kind,sha=obj.get("type"),obj["sha"]
        if kind=="commit":return sha,ref_url,tag_chain
        need(kind=="tag","cdn_git_unsupported_tag_target")
        visited.add(sha)
        expanded=_json(get,base+"/git/tags/"+sha,"cdn_git_tag_object_unavailable")
        need(expanded.get("sha")==sha and (tag_chain or expanded.get("tag")==version),
             "cdn_git_tag_object_unverified")
        tag_chain.append(sha);obj=expanded.get("object")
    raise Refuse("cdn_git_tag_chain_budget")


def _blob(meta,path,base):
    member,enc,size=meta.get("sha"),meta.get("content"),meta.get("size")
    need(meta.get("path")==path and meta.get("name")==path.rsplit("/",1)[-1] and meta.get("type")=="file" and
         meta.get("encoding")=="base64" and type(size) is int and 0<size<=cdn.MAX_SCRIPT and
         type(member) is str and SHA.fullmatch(member) and
         meta.get("git_url",base+"/git/blobs/"+member)==base+"/git/blobs/"+member and
         type(enc) is str and len(enc)<=((cdn.MAX_SCRIPT+2)//3)*4+100000,
         "cdn_git_fixed_blob_metadata_mismatch")
    compact=enc.replace("\r","").replace("\n","")
    try:raw=base64.b64decode(compact,validate=True)
    except (ValueError,binascii.Error):raise Refuse("cdn_git_fixed_blob_base64_invalid") from None
    need(len(raw)==size and base64.b64encode(raw).decode("ascii")==compact,
         "cdn_git_fixed_blob_base64_invalid")
    # Verify GitHub gave the exact content addressed blob. Admission still
    # requires both independent SRI (which may use stronger algorithms).
    expected=hashlib.sha1(b"blob "+str(size).encode("ascii")+b"\0"+raw,usedforsecurity=False).hexdigest()
    need(hmac.compare_digest(expected,member),"cdn_git_fixed_blob_identity_mismatch")
    return member,raw


def fallback(row,catalogue,fetch_json):
    """Return identical UTF-8 JS and its official mapping/byte custody receipt."""
    try:data=common._row_catalogue(row,catalogue)
    except common.Refuse as err:raise Refuse(err.code.replace("cdn_npm_","cdn_git_",1)) from None
    url,lib,version,file,source_sri,source_pin,official_sri,official_pin=data
    need(callable(fetch_json),"cdn_git_transport_not_available")
    map_url=f"{MAP_ROOT}/{lib[0].lower()}/{quote(lib,safe='')}.json"
    mapping=_json(fetch_json,map_url,"cdn_git_official_upstream_unavailable")
    (owner,repo),path=_select(mapping,lib,file)
    base=API+owner+"/"+repo
    public=_json(fetch_json,base,"cdn_git_public_repository_unavailable")
    principal=public.get("owner")
    need(public.get("private") is False and public.get("visibility","public")=="public" and
         isinstance(public.get("full_name"),str) and public["full_name"].casefold()==(owner+"/"+repo).casefold()
         and type(principal) is dict and isinstance(principal.get("login"),str) and
         principal["login"].casefold()==owner.casefold(),
         "cdn_git_public_repository_unverified")
    commit,ref_url,tag_chain=_commit(base,version,fetch_json)
    fixed_url=base+"/contents/"+quote(path,safe="/")+"?ref="+commit
    member,raw=_blob(_json(fetch_json,fixed_url,"cdn_git_fixed_blob_unavailable"),path,base)
    need(common._same(raw,source_pin),"cdn_git_source_sri_mismatch")
    need(common._same(raw,official_pin),"cdn_git_catalogue_sri_mismatch")
    need(b"\0" not in raw,"cdn_git_script_not_utf8")
    try:raw.decode("utf-8-sig")
    except UnicodeError:raise Refuse("cdn_git_script_not_utf8") from None
    return raw,dict(mode="official-github-identical-cdnjs-bytes-v1",cdnUrl=url,cdnLibrary=lib,
        cdnVersion=version,sourceSri=source_sri,cdnCatalogueSri=official_sri,upstreamMappingUrl=map_url,
        githubRepo=owner+"/"+repo,githubExactTag=version,githubRefUrl=ref_url,githubTagObjects=tag_chain,
        githubCommit=commit,githubPath=path,githubBlobSha=member,githubFixedContentsUrl=fixed_url,
        assetSha256=hashlib.sha256(raw).hexdigest(),assetBytes=len(raw),sourceBuildReproduced=False,
        hostExecutedPackageCode=False)
