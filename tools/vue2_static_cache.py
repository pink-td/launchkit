"""Official locked Vue 2 compiler/runtime byte cache; registry preflight only writes."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
from urllib import request

from tools import locked_cdn_fetch as F
from tools import vue2_static_precompile as V
from tools.locked_cdn_assets import Refuse
from tools.media_workspace import enough_for,media_headroom

MAX_RECORD=512*1024
MAX_METADATA=1024*1024
JSON_MIME={"application/json","application/vnd.npm.install-v1+json"}


def _cache():
    # Same trusted root, no redirected paths, links or junctions.
    return F._inside(F.CACHE/(V.PROFILE+".json"))


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _need(value,code):
    if not value:raise V.Rejected(code)


def _validate_assets(assets):
    _need(isinstance(assets,dict) and set(assets)==set(V.PACKAGES),"vue_cache_identity_mismatch")
    for name,raw in assets.items():
        _need(isinstance(raw,bytes) and 0<len(raw)<=280000 and _sha(raw)==V.PACKAGES[name][-1],
              "vue_cached_member_digest_mismatch")
    return assets


def cached():
    """Browser workers may call this read-only; there is no I/O fallback."""
    p=_cache()
    if not p.exists():return None
    _need(p.is_file() and 0<p.stat().st_size<=MAX_RECORD,"vue_cache_layout_invalid")
    try:
        with p.open("rb") as fd:raw=fd.read(MAX_RECORD+1)
        _need(len(raw)<=MAX_RECORD,"vue_cache_layout_invalid")
        record=json.loads(raw,object_pairs_hook=F._no_dup)
        _need(isinstance(record,dict) and set(record)=={"profile","files"} and
              record["profile"]==V.PROFILE and isinstance(record["files"],dict),
              "vue_cache_identity_mismatch")
        out={name:base64.b64decode(value,validate=True) for name,value in record["files"].items()}
    except (TypeError,ValueError,UnicodeError,AttributeError,OSError) as e:
        if isinstance(e,V.Rejected):raise
        raise V.Rejected("vue_cache_record_invalid") from None
    return _validate_assets(out)


def _download(deadline):
    # Fixed official HTTPS requests, no redirects, no configured proxy,
    # credentials, user options or repository URLs are carried on these calls.
    opener=request.build_opener(request.ProxyHandler({}),F.NoHop()).open
    requests=V.registry_requests()
    def exact(url,limit,mime):
        try:return F._bounded(opener,url,limit,mime,deadline)
        except Refuse as e:
            if e.code!="official_cdnjs_transport_unavailable":raise
            return F._bounded(opener,url,limit,mime,deadline)
    members={}
    for name,r in requests.items():
        meta=json.loads(exact(r["metadata"],MAX_METADATA,JSON_MIME),object_pairs_hook=F._no_dup)
        body=exact(r["archive"],r["maxBytes"],F.NPM_TGZ_MIME)
        members[name]=V.verified_member(name,meta,body)
    # The declared CDN runtime is matched to the exact npm member (same bytes),
    # never substituted with a newer version or a different browser build.
    runtime=exact(V.DECLARED,100000,F.JS_MIME)
    _need(runtime==members["vue"],"vue_declared_runtime_bytes_mismatch")
    return _validate_assets(members)


def _publish(assets):
    _validate_assets(assets)
    p=_cache()
    raw=json.dumps({"profile":V.PROFILE,"files":{name:base64.b64encode(body).decode("ascii")
                   for name,body in assets.items()}},separators=(",",":"),sort_keys=True).encode("ascii")
    _need(0<len(raw)<=MAX_RECORD,"vue_cache_publish_budget")
    enough_for(F.ROOT,media_headroom()+len(raw))
    p.parent.mkdir(exist_ok=True)
    temporary=F._inside(p.parent/(secrets.token_hex(18)+".part"))
    owned=False
    try:
        with temporary.open("xb") as fd:
            owned=True
            _need(fd.write(raw)==len(raw),"vue_cache_publish_incomplete")
        try:os.link(temporary,p)
        except FileExistsError:pass
    finally:
        if owned:temporary.unlink()
    _need(cached()==assets,"vue_cache_existing_bytes_differ")


def prepare_original(raw,*,deadline):
    """Validate HTML privately before prefetch; no compile or startup here."""
    if not V.possible(raw):return None
    p=V.plan(raw,source_sha256=_sha(raw))
    assets=cached()
    hit=assets is not None
    if not hit:
        _need(time.monotonic()+.15<deadline,"vue_registry_preflight_deadline")
        assets=_download(deadline)
        _publish(assets)
    return dict(schema=V.PROFILE,state="official-dependencies-ready-for-isolated-compile",
                originalSha256=p.source_sha256,templateSha256=_sha(p.template.encode()),
                root=p.root,version=V.VERSION,releaseCommit=V.RELEASE_COMMIT,
                releaseLockSha256=V.RELEASE_LOCK_SHA256,cacheHit=hit,
                lockedMembers={k:v[-1] for k,v in V.PACKAGES.items()},
                installedPackages=False,ranRepositoryCode=False,compiled=False,openedApplication=False)
