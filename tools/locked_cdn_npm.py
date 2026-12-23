"""Official npm fallback for exact digest-locked cdnjs bytes; injected I/O only."""
from __future__ import annotations

import gzip
import hashlib
import hmac
import io
import re
import tarfile
import zlib
from urllib.parse import quote

from tools import locked_cdn_assets as cdn

API="https://api.cdnjs.com"
REGISTRY="https://registry.npmjs.org"
UPSTREAM="https://raw.githubusercontent.com/cdnjs/packages/master/packages"
MAX_TAR=10*1024**2
MAX_UNPACK=24*1024**2
MAX_MEMBERS=2200
LIB=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}")
NPM=re.compile(r"(?:@[a-z0-9][a-z0-9._-]{0,65}/)?[a-z0-9][a-z0-9._-]{0,100}")
SEG=re.compile(r"[A-Za-z0-9_.@+-]{1,126}")
GLOB={"*","*.js","*.min.js","**/*","**/*.js","**/*.min.js"}


class Refuse(ValueError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)


def need(ok,code):
    if not ok:raise Refuse(code)


def _pin(token,code):
    try:return cdn._digest(token)
    except (cdn.Refuse,ValueError,TypeError):raise Refuse(code) from None


def _same(data,pin):
    alg,hex_digest=pin
    return hmac.compare_digest(hashlib.new(alg,data).hexdigest(),hex_digest)


def _parts(path,limit=180):
    need(type(path) is str and 0<len(path)<=limit,"cdn_npm_invalid_member_path")
    parts=path.split("/")
    need(len(parts)<=14 and all(SEG.fullmatch(p) and p not in (".","..") and not p.endswith(".") for p in parts),
         "cdn_npm_invalid_member_path")
    return parts


def _trusted_json(fetch,url,code):
    try:raw=fetch(url)
    except Exception as err:raise Refuse(code) from err
    need(type(raw) is dict and len(raw)<=160,"cdn_npm_metadata_invalid")
    return raw


def _row_catalogue(row,catalogue):
    need(type(row) is dict and type(catalogue) is dict, "cdn_npm_row_invalid")
    url=row.get("url")
    need(type(url) is str,"cdn_npm_row_invalid")
    try:cdn._qualified(url)
    except cdn.Refuse:raise Refuse("cdn_npm_row_invalid") from None
    lib,version,file=url.removeprefix("https://cdnjs.cloudflare.com/ajax/libs/").split("/",2)
    need(LIB.fullmatch(lib) and ".." not in lib,"cdn_npm_row_invalid")
    site=row.get("integrity")
    source_pin=_pin(site,"cdn_npm_source_sri_required")
    need((row.get("algorithm"),row.get("digestHex"))==source_pin, "cdn_npm_row_invalid")
    files,sris=catalogue.get("files"),catalogue.get("sri")
    need(catalogue.get("version")==version and catalogue.get("name",lib)==lib and type(files) is list and
         0<len(files)<=3200 and all(type(x) is str and len(x)<=250 for x in files) and
         files.count(file)==1 and type(sris) is dict and len(sris)<=3200 and file in sris,
         "cdn_npm_catalogue_identity_mismatch")
    official=sris[file]
    cdn_pin=_pin(official,"cdn_npm_catalogue_sri_required")
    need(source_pin[0]!=cdn_pin[0] or source_pin[1]==cdn_pin[1],"cdn_npm_source_catalogue_sri_conflict")
    return url,lib,version,file,site,source_pin,official,cdn_pin


def _mapping(meta,lib):
    need(meta.get("name")==lib,"cdn_npm_official_library_not_matched")
    direct=meta.get("npm")
    if direct is not None:need(isinstance(direct,str) and NPM.fullmatch(direct),"cdn_npm_upstream_mapping_invalid")
    auto=meta.get("autoupdate")
    if auto is None:
        nm=direct
        rules=None
    else:
        need(type(auto) is dict and auto.get("source")=="npm" and isinstance(auto.get("target"),str)
             and NPM.fullmatch(auto["target"]),"cdn_npm_upstream_mapping_invalid")
        need(direct is None or direct==auto["target"],"cdn_npm_upstream_mapping_conflict")
        nm=auto["target"]
        rules=auto.get("fileMap")
    need(nm is not None,"cdn_npm_no_official_npm_upstream")
    return nm,rules


def _pattern_matches(pattern,file):
    if pattern in GLOB:
        if not pattern.startswith("**/") and "/" in file:return False
        if pattern.endswith(".min.js"):return file.endswith(".min.js")
        if pattern.endswith(".js"):return file.endswith(".js")
        return True
    if any(c in pattern for c in "*?[]{}!\\%"):
        raise Refuse("cdn_npm_file_mapping_pattern_not_supported")
    _parts(pattern)
    return pattern==file


def _candidates(file,rules):
    _parts(file)
    if rules is None:
        return {"package/"+base+file for base in ("","dist/","lib/")},"same-published-file-fixed-locations"
    need(type(rules) is list and 0<len(rules)<=16,"cdn_npm_file_mapping_invalid")
    allowed=set()
    for rule in rules:
        need(type(rule) is dict and set(rule)<= {"basePath","files"} and
             type(rule.get("basePath")) is str and type(rule.get("files")) is list and
             0<len(rule["files"])<=32,"cdn_npm_file_mapping_invalid")
        base=rule["basePath"]
        if base in ("",".","./"):base=""
        else:
            base=base.removeprefix("./").removesuffix("/")
            _parts(base)
            base+="/"
        for pattern in rule["files"]:
            need(type(pattern) is str and 0<len(pattern)<=160,"cdn_npm_file_mapping_invalid")
            if _pattern_matches(pattern.removeprefix("./"),file):allowed.add("package/"+base+file)
    need(allowed,"cdn_npm_official_file_mapping_not_matched")
    return allowed,"verified-cdnjs-upstream-file-map"


def _find(tgz,selected):
    need(tgz[:2]==b"\x1f\x8b","cdn_npm_archive_budget_or_format")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(tgz)) as gz:unpacked=gz.read(MAX_UNPACK+1)
        need(0<len(unpacked)<=MAX_UNPACK,"cdn_npm_archive_expansion_budget")
        paths={};matches=[];total=0
        with tarfile.open(fileobj=io.BytesIO(unpacked),mode="r:",errorlevel=2) as tar:
            for i,member in enumerate(tar,1):
                need(i<=MAX_MEMBERS,"cdn_npm_archive_member_budget")
                name=member.name.removesuffix("/") if member.isdir() else member.name
                parts=_parts(name,228)
                need(parts[0]=="package" and (member.isdir() or len(parts)>1 and member.isfile()) and
                     (not member.isdir() or member.size==0) and 0<=member.size<=MAX_UNPACK and
                     not member.issparse(),"cdn_npm_archive_member_type")
                total+=member.size
                need(total<=MAX_UNPACK,"cdn_npm_archive_expansion_budget")
                key=name.casefold()
                need(key not in paths,"cdn_npm_archive_member_ambiguous")
                paths[key]=(name,member.isdir())
                if name not in selected:continue
                need(member.isfile() and 0<member.size<=cdn.MAX_SCRIPT,"cdn_npm_script_member_budget")
                with tar.extractfile(member) as stream:raw=stream.read(cdn.MAX_SCRIPT+1)
                need(len(raw)==member.size,"cdn_npm_archive_member_truncated")
                matches.append((name,raw))
        normalized_dirs={}
        for name,isdir in paths.values():
            parts=name.split("/")
            for i in range(1,len(parts)+(1 if isdir else 0)):
                prefix="/".join(parts[:i]);key=prefix.casefold()
                need(key not in normalized_dirs or normalized_dirs[key]==prefix,"cdn_npm_archive_member_ambiguous")
                need(key not in paths or paths[key]==(prefix,True),"cdn_npm_archive_member_ambiguous")
                normalized_dirs[key]=prefix
    except Refuse:
        raise
    except (ValueError,TypeError,OSError,EOFError,tarfile.TarError,zlib.error) as exc:
        raise Refuse("cdn_npm_archive_invalid") from exc
    need(matches,"cdn_npm_script_member_missing")
    need(len(matches)==1,"cdn_npm_script_member_ambiguous")
    return matches[0]


def fallback(row,catalogue,fetch_json,fetch_tar,*,official_packages_entry=False):
    """Return raw identical JS and custody receipt.

    fetch_json(url) supplies a bounded decoded official response to that exact
    URL. fetch_tar(url, limit) supplies bounded official bytes. If requested,
    official_packages_entry selects the trusted canonical cdnjs/packages
    repository record instead of the per-library API. No transport or execution
    performed directly by this module.
    """
    url,lib,version,file,source_sri,source_pin,official_sri,cdn_pin=_row_catalogue(row,catalogue)
    need(callable(fetch_json) and callable(fetch_tar) and type(official_packages_entry) is bool,
         "cdn_npm_transport_not_available")
    if official_packages_entry:
        mapping_url=f"{UPSTREAM}/{lib[0].lower()}/{lib}.json"
    else:
        mapping_url=f"{API}/libraries/{quote(lib,safe='')}?fields=name%2Cnpm%2Cautoupdate"
    library=_trusted_json(fetch_json,mapping_url,"cdn_npm_official_upstream_unavailable")
    npm,rules=_mapping(library,lib)
    selected,basis=_candidates(file,rules)
    version_url=f"{REGISTRY}/{quote(npm,safe='@')}/{version}"
    expected_tar=f"{REGISTRY}/{npm}/-/{npm.split('/')[-1]}-{version}.tgz"
    release=_trusted_json(fetch_json,version_url,"cdn_npm_registry_version_unavailable")
    dist=release.get("dist")
    need(release.get("name")==npm and release.get("version")==version and type(dist) is dict and
         dist.get("tarball")==expected_tar,"cdn_npm_registry_version_or_tarball_unverified")
    npm_sri=dist.get("integrity")
    tar_pin=_pin(npm_sri,"cdn_npm_registry_tarball_sri_required")
    need(tar_pin[0]=="sha512","cdn_npm_registry_tarball_sri_required")
    try:tgz=fetch_tar(expected_tar,MAX_TAR)
    except Exception as exc:raise Refuse("cdn_npm_registry_tarball_unavailable") from exc
    need(type(tgz) is bytes and 18<=len(tgz)<=MAX_TAR,"cdn_npm_archive_budget_or_format")
    need(_same(tgz,tar_pin),"cdn_npm_registry_tarball_sri_mismatch")
    match,raw=_find(tgz,selected)
    need(_same(raw,source_pin),"cdn_npm_source_sri_mismatch")
    need(_same(raw,cdn_pin),"cdn_npm_catalogue_sri_mismatch")
    need(b"\0" not in raw,"cdn_npm_script_not_utf8")
    try:raw.decode("utf-8-sig")
    except UnicodeError:raise Refuse("cdn_npm_script_not_utf8") from None
    return raw,dict(
        mode="official-npm-identical-cdnjs-bytes-v1",cdnUrl=url,cdnLibrary=lib,cdnVersion=version,
        sourceSri=source_sri,cdnCatalogueSri=official_sri,npmMetadataUrl=version_url,
        npmPackage=npm,npmVersion=version,npmTarballUrl=expected_tar,npmTarballSri=npm_sri,
        npmTarballSha256=hashlib.sha256(tgz).hexdigest(),npmTarballBytes=len(tgz),npmMemberPath=match,
        upstreamMappingUrl=mapping_url,memberSelectionBasis=basis,assetSha256=hashlib.sha256(raw).hexdigest(),
        assetBytes=len(raw),hostExecutedPackageCode=False,archiveExtractedToDisk=False,
    )
