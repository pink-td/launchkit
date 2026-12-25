"""Bounded, independent fallbacks. The primary result is never rewritten.

An exact author release is an alternative executable browser artifact only in the
already isolated static runner. An editorial candidate is a separate, silent
documentary output, never evidence of an application run or release approval.
"""
from __future__ import annotations

import re
from pathlib import Path
from subprocess import SubprocessError
from urllib.error import URLError

FAILURE_STAGES=frozenset(("build","startup","action","result","capture","director","edit","screening"))
HEX40=re.compile(r"[a-f0-9]{40}")
HEX64=re.compile(r"[a-f0-9]{64}")
DID=re.compile(r"diag-[a-f0-9]{18}")
RID=re.compile(r"[a-f0-9]{16}")
REPO=re.compile(r"[a-zA-Z0-9-]{1,100}/[a-zA-Z0-9_.-]{1,100}")
SAFE_REASON=re.compile(r"[a-z0-9_]{1,100}")


def eligible(doc):
    return (isinstance(doc,dict) and doc.get("schema")=="studio/public-github-diagnosis/v1" and
        doc.get("sourceClass")=="public-github" and doc.get("status") in ("failed","partial") and
        doc.get("stage") in FAILURE_STAGES and doc.get("filmPass") is False and
        not doc.get("nativeCandidate") and not doc.get("stagedCandidate") and not doc.get("authorRelease") and
        doc.get("recoveryMode")!="author-browser-release" and
        DID.fullmatch(str(doc.get("id",""))) and HEX40.fullmatch(str(doc.get("revision",""))) and
        HEX64.fullmatch(str(doc.get("archiveSha256",""))) and REPO.fullmatch(str(doc.get("repo",""))) and
        doc.get("officialSource")=="https://codeload.github.com/"+doc["repo"]+"/zip/"+doc["revision"])


def _reason(data,default):
    return data if isinstance(data,str) and SAFE_REASON.fullmatch(data) else default


def _identity(child, original):
    return (DID.fullmatch(str(child.get("id",""))) and child.get("id")!=original["id"] and
        child.get("parent")==original["id"] and child.get("repo")==original["repo"] and
        child.get("revision")==original["revision"] and child.get("sourceClass")=="public-github" and
        child.get("recoveryMode")=="author-browser-release" and child.get("firstPass") is False and
        child.get("filmPass") is False)


def _preserved_material(found, src, *, publisher, accepted, film_reason):
    if publisher is None:
        from backend.editorial_material import publish as publisher
    m=publisher(found,did=src["id"])
    if (not isinstance(m,dict) or m.get("schema")!="launchkit.editorial-material/v1"
        or m.get("status")!="licensed_still" or m.get("did")!=src["id"]
        or any(m.get(k)!=src[k] for k in ("repo","revision","archiveSha256"))
        or any(m.get(k) is not False for k in ("filmPass","nativeProof","releaseApproved","commerciallyApproved"))
        or m.get("publicationReviewRequired") is not True or
        not HEX64.fullmatch(str(m.get("posterSha256","")))):
        raise ValueError("editorial_material_receipt_invalid")
    return {"status":"material","diagnosis":src["id"],"posterSha256":m["posterSha256"],
            "acceptedCount":accepted,"format":"licensed_documentation_still","reason":film_reason,
            "nativeResultVerified":False,"publicationReviewRequired":True}


def _retain_source_summary(result, doc, archive=None):
    """Document-only terminal output, after every usable visual path is exhausted."""
    if (result.get("editorial",{}).get("status") not in ("no-material","unavailable") or
        any(result.get(k,{}).get("status")=="candidate" for k in ("authorPreview","partialAction"))):
        return False
    try:
        from backend.source_recovery_brief import build
        summary=build(doc,archive)
    except (AttributeError,ImportError,KeyError,OSError,ValueError,TypeError):
        return False
    if not summary:return False
    result["sourceBrief"]=summary
    return True


def run_source_only(doc, *, report):
    """An official pinned source can be named even when its ZIP never arrived."""
    if not isinstance(doc,dict) or doc.get("stage")!="download" or doc.get("archiveSha256") is not None:
        return None
    result=dict(schema="studio/automatic-recovery/v1",primaryStage="download",
                primaryReason=_reason(doc.get("reason"),"see_original_receipt"),
                authorPreview={"status":"not-eligible"},partialAction={"status":"not-eligible"},
                editorial={"status":"unavailable","reason":"source_archive_unavailable_for_materials"},
                sameSnapshotRequired=True,substitutesNativeEvidence=False,releaseApproved=False)
    if not _retain_source_summary(result,doc):return None
    report(dict(result))
    return result


def run(doc, archive: Path, *, report, author=None, discover=None, renderer=None, partial_renderer=None,
        material_publisher=None):
    """Receive an unchanged terminal diagnosis; publish bounded progress snapshots.

    Adapters are trusted components, not language/model plans from ZIP data.
    Explicitly named author artifacts may get a genuine native candidate in a
    distinct job. If that fails, editorial discovery uses the original ZIP.
    """
    if not eligible(doc): return None
    src={k:doc[k] for k in ("id","repo","revision","archiveSha256")}
    result=dict(schema="studio/automatic-recovery/v1", primaryStage=doc["stage"],
                primaryReason=_reason(doc.get("reason"),"see_original_receipt"),
                authorPreview={"status":"not-eligible"}, partialAction={"status":"not-eligible"},
                editorial={"status":"not-started"},
                sameSnapshotRequired=True, substitutesNativeEvidence=False, releaseApproved=False)
    # Reporters serialize synchronously and may put a snapshot into HTTP status.
    def tell(): report({**result, **{k:dict(result[k]) for k in ('authorPreview','partialAction','editorial')}})
    if author and doc["stage"] in ("build","startup") and not doc.get("singleActionVerified"):
        result["authorPreview"]={"status":"checking","reason":"looking_for_immutable_same_commit_author_release"}
        tell()
        try:
            child=author()
            if not isinstance(child,dict) or not _identity(child,src):
                preview={"status":"unavailable","reason":"invalid_author_preview_lineage"}
            elif child.get("status")=="author_candidate" and RID.fullmatch(str(child.get("nativeCandidate",""))) and HEX64.fullmatch(str(child.get("filmSha256",""))):
                preview={"status":"candidate","diagnosis":child["id"],"nativeCandidate":child["nativeCandidate"],
                         "filmSha256":child["filmSha256"],"sourceBuildReproduced":False}
            else:
                preview={"status":"unavailable","diagnosis":child["id"],"stage":_reason(child.get("stage"),"release"),
                         "reason":_reason(child.get("reason"),"author_product_result_unverified")}
        except (OSError,ValueError,SubprocessError,URLError):
            preview={"status":"unavailable","reason":"author_release_probe_failed"}
        result["authorPreview"]=preview
        if preview["status"]=="candidate":
            result["editorial"]={"status":"not-needed"};tell();return result
    if doc.get("singleActionVerified") is True and doc["stage"] in ("result","capture","director","edit","screening"):
        result["partialAction"]={"status":"checking","reason":"checking_saved_independently_verified_native_action"}
        tell()
        try:
            if partial_renderer is None:
                from backend.partial_native_preview import render as partial_renderer
            clip=partial_renderer(src["id"])
            if (not isinstance(clip,dict) or clip.get("schema")!="launchkit.partial-native-preview.v1" or
                clip.get("status")!="partial_action_stills" or clip.get("did")!=src["id"] or
                any(clip.get(k)!=src[k] for k in ("repo","revision","archiveSha256")) or
                clip.get("receiptSha256")!=doc.get("receiptSha256") or clip.get("nativeActionExcerptVerified") is not True or
                any(clip.get(k) is not False for k in ("motionVerified","fullWorkflowVerified","filmPass","releaseApproved")) or
                not HEX64.fullmatch(str(clip.get("filmSha256","")))):
                raise ValueError("partial_action_receipt_invalid")
            result["partialAction"]={"status":"candidate","diagnosis":src["id"],"filmSha256":clip["filmSha256"],
                                      "duration":clip["duration"],"format":"before_after_stills",
                                      "fullWorkflowVerified":False}
            result["editorial"]={"status":"not-needed"}
            tell();return result
        except (AttributeError,ImportError,KeyError,OSError,ValueError,SubprocessError,TypeError) as exc:
            result["partialAction"]={"status":"unavailable","reason":_reason(getattr(exc,"code",None),"partial_action_unavailable")}
    result["editorial"]={"status":"checking","reason":"checking_fixed_snapshot_for_licensed_project_images"}
    tell()
    try:
        if discover is None:
            from backend.fallback_assets import discover
        found=discover(archive,repo=src["repo"],revision=src["revision"],archive_sha256=src["archiveSha256"])
        receipt=found.receipt
        # Source hash is verified by the asset reader. Avoid passing injected
        # arbitrary reasons, paths or credits into the primary diagnosis.
        accepted=len(found.assets)
        if not accepted:
            missing=receipt.get("potentialRasterWithoutScopedDeclaration")
            result["editorial"]={"status":"no-material","acceptedCount":0,
                                  "withheldUnclearScope":missing if type(missing) is int and 0<=missing<=20000 else None,
                                  "reason":_reason(receipt.get("reason"),"no_licensed_project_images")}
            _retain_source_summary(result,doc,archive)
            tell();return result
        if accepted==1:
            result["editorial"]={"status":"preserving-material","acceptedCount":accepted}
            tell()
            result["editorial"]=_preserved_material(found,src,publisher=material_publisher,accepted=accepted,
                                                   film_reason="fewer_than_two_licensed_project_images")
            tell();return result
        if renderer is None:
            from backend.editorial_render import render as renderer
        from backend.editorial_render import EditorialBlocked
        result["editorial"]={"status":"rendering","acceptedCount":accepted}
        tell()
        try:
            art=renderer(found,did=src["id"])
        except EditorialBlocked as exc:
            # Don't discard independently cleared material when there isn't
            # a second distinct view or when only the local encoder is missing.
            if exc.code not in ("editorial_needs_two_distinct_licensed_views","editorial_local_encoder_missing"):
                raise
            result["editorial"]={"status":"preserving-material","acceptedCount":accepted}
            tell()
            result["editorial"]=_preserved_material(found,src,publisher=material_publisher,accepted=accepted,film_reason=exc.code)
            tell();return result
        if (not isinstance(art,dict) or art.get("schema")!="launchkit.editorial-fallback.v1" or
            art.get("status")!="documentary_candidate" or art.get("did")!=src["id"] or
            any(art.get(k)!=src[k] for k in ("repo","revision","archiveSha256")) or
            art.get("filmPass") is not False or art.get("releaseApproved") is not False or
            not HEX64.fullmatch(str(art.get("filmSha256","")))):
            raise ValueError("documentary_receipt_invalid")
        result["editorial"]={"status":"candidate","diagnosis":src["id"],"filmSha256":art["filmSha256"],
                             "acceptedCount":len(found.assets),"duration":art["duration"],
                             "audio":"silent","nativeResultVerified":False}
    except (AttributeError,ImportError,KeyError,OSError,ValueError,SubprocessError,TypeError) as exc:
        result["editorial"]={"status":"unavailable","reason":_reason(getattr(exc,"code",None),"editorial_pipeline_unavailable")}
    _retain_source_summary(result,doc,archive)
    tell()
    return result

def run_selected(doc, *, report):
    """Bounded evidence-only fallback; the full archive remains unavailable."""
    from backend import selective_documentary as TS
    if not TS.eligible(doc):
        return None
    import os
    import json
    import re
    import subprocess
    import sys
    from backend.core import ROOT
    from tools.process_temp import process_temp
    result=dict(schema="studio/automatic-recovery/v1",primaryStage=doc["stage"],
                primaryReason=_reason(doc.get("reason"),"see_original_receipt"),
                fullArchiveReason="archive_exceeds_12_mib_budget",
                authorPreview={"status":"not-eligible"},partialAction={"status":"not-eligible"},
                editorial={"status":"checking","sourceCoverage":TS.COVERAGE,
                           "reason":"checking_exact_official_tree_documentary_material"},
                sameSnapshotRequired=True,substitutesNativeEvidence=False,releaseApproved=False)
    report(dict(result))
    try:
        temp=str(process_temp())
        env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR")}
        env.update({k:temp for k in ("TEMP","TMP","TMPDIR")})
        from tools.source_preview_dependencies import dependency_root
        env.update(PYTHONPATH=str(dependency_root(ROOT)/".runtime"),PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1",
                   OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
        proc=subprocess.run([sys.executable,"-B","-S","-m","backend.selective_documentary",doc["id"]],
                            cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL,timeout=105,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if len(proc.stdout)>5000:raise ValueError("invalid_worker")
        info=json.loads(proc.stdout)
        if not isinstance(info,dict):raise ValueError("invalid_worker")
        if (proc.returncode==0 and info.get("status")=="candidate" and info.get("diagnosis")==doc["id"]
                and info.get("sourceCoverage")==TS.COVERAGE and info.get("sourceArchiveAcquired") is False
                and info.get("nativeResultVerified") is False and info.get("publicationReviewRequired") is True
                and info.get("acceptedCount")==2 and info.get("audio")=="silent"
                and HEX64.fullmatch(str(info.get("materialBundleSha256","")))
                and HEX64.fullmatch(str(info.get("filmSha256","")))
                and HEX40.fullmatch(str(info.get("officialTree","")))
                and (not doc.get("sourceCoverage") or info["officialTree"]==doc["compactTree"]["verifiedGitTree"])
                and type(info.get("duration")) in (int,float) and info["duration"]==10.0):
            result["editorial"]={k:info[k] for k in ("status","diagnosis","materialBundleSha256","officialTree",
                "filmSha256","acceptedCount","duration","audio","nativeResultVerified","publicationReviewRequired",
                "sourceCoverage","sourceArchiveAcquired")}
        elif proc.returncode==0 and info.get("status")=="no-material":
            result["editorial"]={"status":"no-material","acceptedCount":0,
                                 "reason":_reason(info.get("reason"),"tracked_material_no_licensed_pair"),
                                 "sourceCoverage":TS.COVERAGE,"sourceArchiveAcquired":False}
        else:
            result["editorial"]={"status":"unavailable","reason":_reason(info.get("reason"),"tracked_material_worker_unavailable"),
                                 "sourceCoverage":TS.COVERAGE,"sourceArchiveAcquired":False}
    except (ValueError,OSError,SubprocessError,TypeError):
        result["editorial"]={"status":"unavailable","reason":"tracked_material_worker_unavailable",
                             "sourceCoverage":TS.COVERAGE,"sourceArchiveAcquired":False}
    _retain_source_summary(result,doc)
    report(dict(result))
    return result
