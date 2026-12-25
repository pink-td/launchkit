"""Recover only licensed documentary material when the complete ZIP is over budget."""
from __future__ import annotations

from collections import Counter
import hashlib
from io import BytesIO
import json
import re
import sys
from zipfile import ZipFile, ZIP_STORED

COVERAGE="selected-official-tree-materials-only"
DID=re.compile(r"diag-[a-f0-9]{18}")
HEX40=re.compile(r"[a-f0-9]{40}")
HEX64=re.compile(r"[a-f0-9]{64}")
REPO=re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
SAFE_PATH=re.compile(r"[A-Za-z0-9_. -]+(?:/[A-Za-z0-9_. -]+){0,8}")


def _valid(pattern,value):
    return isinstance(value,str) and pattern.fullmatch(value) is not None


def eligible(doc):
    if not (isinstance(doc,dict) and doc.get("schema")=="studio/public-github-diagnosis/v1"
            and doc.get("sourceClass")=="public-github" and doc.get("status") in ("failed","partial")
            and doc.get("filmPass") is False and not doc.get("nativeCandidate") and not doc.get("stagedCandidate")
            and not doc.get("authorRelease") and doc.get("recoveryMode") is None
            and _valid(DID,doc.get("id")) and _valid(REPO,doc.get("repo")) and _valid(HEX40,doc.get("revision"))
            and isinstance(doc.get("snapshotAcquisition"),dict)
            and doc["snapshotAcquisition"].get("terminal")=="archive_exceeds_12_mib_budget"):
        return False
    if (doc.get("sourceCoverage") is None and doc.get("status")=="failed" and doc.get("stage")=="download" and
        doc.get("reason")=="archive_exceeds_12_mib_budget" and doc.get("archiveSha256") is None):
        return doc.get("officialSource")=="https://codeload.github.com/"+doc["repo"]+"/zip/"+doc["revision"]
    if doc.get("stage") not in ("research","build","startup","action","result","capture","director","edit","screening"):
        return False
    # The native attempt may have used a verified subset; the independent
    # material worker must still fetch and license its own official assets.
    from tools import compact_github_browser_source as compact
    try:
        compact.for_task(doc)
    except compact.Refused:
        return False
    return True


def content_digest(repo,revision,tree,witnesses):
    payload=json.dumps([COVERAGE,repo,revision,tree,witnesses],ensure_ascii=True,separators=(",",":"),sort_keys=True)
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def scope(data):
    """Manifest identity. A selected material plan is always *not* a source ZIP."""
    if not isinstance(data,dict):
        return None
    if (data.get("sourceCoverage") is None and _valid(HEX64,data.get("archiveSha256"))
            and data.get("sourceArchiveAcquired") in (None,True) and data.get("materialBundleSha256") is None):
        return {"archiveSha256":data["archiveSha256"]}
    listing=data.get("materialWitnesses")
    from backend.screenshot_table import _ALLOWED_TABLES
    if not (data.get("sourceCoverage")==COVERAGE and data.get("archiveSha256") is None
            and data.get("sourceArchiveAcquired") is False and _valid(HEX40,data.get("officialTree"))
            and _valid(REPO,data.get("repo")) and _valid(HEX40,data.get("revision"))
            and _valid(HEX64,data.get("materialBundleSha256"))
            and isinstance(listing,list) and len(listing)==5):
        return None
    seen=set()
    total=0
    for row in listing:
        if not (isinstance(row,dict) and set(row)=={"path","gitBlob","sha256","bytes"}
                and _valid(SAFE_PATH,row["path"]) and all(p not in (".","..") for p in row["path"].split("/"))
                and row["path"].casefold() not in seen and _valid(HEX40,row["gitBlob"])
                and _valid(HEX64,row["sha256"]) and type(row["bytes"]) is int and 0<row["bytes"]<=1_200_000):
            return None
        seen.add(row["path"].casefold())
        total+=row["bytes"]
    table=seen & {p.casefold() for p in _ALLOWED_TABLES}
    if len(table)!=1 or not {"readme.md","content-license.md"}<=seen or total>3_000_000:
        return None
    folder=next(iter(table)).rpartition("/")[0]
    rasters=seen-{"readme.md","content-license.md"}-table
    if not all(p.rpartition("/")[0]==folder and p.endswith((".png",".jpg",".jpeg",".webp")) for p in rasters):
        return None
    if content_digest(data["repo"],data["revision"],data["officialTree"],listing)!=data["materialBundleSha256"]:
        return None
    return {k:data.get(k) for k in ("archiveSha256","sourceCoverage","sourceArchiveAcquired","officialTree",
                                     "materialWitnesses","materialBundleSha256")}


def selected_discovery(repo,revision,bound):
    """Reuse all normal fail-closed licensing/clean-pixel checks without a raw file on disk."""
    from backend import fallback_assets as F
    witness=sorted(bound.witnesses,key=lambda x:x["path"])
    binding={"repo":repo,"revision":revision,"archiveSha256":None,"sourceCoverage":COVERAGE,
             "sourceArchiveAcquired":False,"officialTree":bound.tree,"materialWitnesses":witness,
             "materialBundleSha256":content_digest(repo,revision,bound.tree,witness)}
    observed=scope(binding)
    if not observed or set(bound.files)!={w["path"] for w in witness}:
        raise ValueError("invalid_tracked_material_identity")
    pending=[]
    rejected=Counter()
    package=BytesIO()
    with ZipFile(package,"w",compression=ZIP_STORED) as z:
        for row in witness:
            data=bound.files[row["path"]]
            if not isinstance(data,bytes) or len(data)!=row["bytes"] or hashlib.sha256(data).hexdigest()!=row["sha256"]:
                raise ValueError("tracked_material_file_identity_mismatch")
            z.writestr(repo.split("/",1)[1]+"-"+revision+"/"+row["path"],data)
    package.seek(0)
    def report(reason,missing=None):
        r=dict(schema="launchkit-documentary-assets/v1",source="tracked_project_raster",
               nativeProof=False,publicationReviewRequired=True,rejections=dict(rejected),**binding)
        return F.Discovery(tuple(pending),{**r,"status":"materials_found" if pending else "no_material",
                                           "reason":reason,"assets":[a.evidence() for a in pending]})
    with ZipFile(package) as z:
        return F._discover(z,repo,revision,pending,report,lambda reason: rejected.update((reason,)))


def matches(parent,child,manifest):
    if not eligible(parent) or not scope(manifest) or manifest.get("sourceCoverage")!=COVERAGE:
        return False
    return (child.get("sourceCoverage")==COVERAGE and child.get("sourceArchiveAcquired") is False
            and child.get("publicationReviewRequired") is True and child.get("nativeResultVerified") is False
            and child.get("materialBundleSha256")==manifest["materialBundleSha256"]
            and child.get("officialTree")==manifest["officialTree"]
            and parent.get("id")==manifest.get("did")
            and all(parent.get(k)==manifest.get(k) for k in ("repo","revision")))


def worker(did):
    from backend.core import DATA
    from backend.evidence_reel import secure, read
    from backend.editorial_render import render
    from tools.tracked_material_fetch import fetch
    if not _valid(DID,did):
        raise ValueError("invalid_diagnosis_id")
    doc=read(secure(DATA,"diagnoses",did+".json"),250000)
    if not eligible(doc) or doc["id"]!=did:
        raise ValueError("tracked_material_recovery_not_eligible")
    files=fetch(doc["repo"],doc["revision"])
    if doc.get("sourceCoverage") and files.tree!=doc["compactTree"]["verifiedGitTree"]:
        raise ValueError("tracked_material_tree_does_not_match_browser_tree")
    result=selected_discovery(doc["repo"],doc["revision"],files)
    if len(result.assets)!=2:
        return {"status":"no-material","reason":result.receipt["reason"]}
    saved=render(result,did=did)
    if not scope(saved) or saved.get("sourceCoverage")!=COVERAGE or saved.get("did")!=did:
        raise ValueError("unbound_tracked_output")
    return {**{k:saved[k] for k in ("materialBundleSha256","officialTree","filmSha256","duration")},
            "status":"candidate","diagnosis":did,"acceptedCount":2,"audio":"silent",
            "nativeResultVerified":False,"publicationReviewRequired":True,
            "sourceCoverage":COVERAGE,"sourceArchiveAcquired":False}


def main():
    try:
        if len(sys.argv)!=2:
            raise ValueError("invalid_tracked_worker_invocation")
        result=worker(sys.argv[1])
        print(json.dumps(result,ensure_ascii=True))
        return 0
    except Exception as exc:
        code=getattr(exc,"code",None)
        reason=code if isinstance(code,str) and re.fullmatch(r"[a-z0-9_]{3,100}",code) else "tracked_material_worker_failed"
        print(json.dumps(dict(status="unavailable",reason=reason)))
        return 2


if __name__=="__main__":
    raise SystemExit(main())
