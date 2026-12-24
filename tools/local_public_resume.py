"""Admit one local continuation at the exact public GitHub commit, never a ref lookup."""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from backend.github_reference import Selection, parse


ROOT=Path(__file__).resolve().parents[1]
TASK=re.compile(r"diag-[a-f0-9]{18}")
DIGEST=re.compile(r"[a-f0-9]{64}")
COMMIT=re.compile(r"[a-f0-9]{40}")
RECEIPT_LIMIT=500_000
ARCHIVE_LIMIT=12*1024*1024
SOURCE_RETRY={"snapshot_download_timed_out","snapshot_transient_retry_exhausted","disk_reserve_for_snapshot_and_browser","github_unreachable_or_timed_out"}
CAPTURE_STAGES={"capture","result","action","startup"}
FINISH_STAGES={"director","edit","screening","delivery"}
RECHECK_STAGES=CAPTURE_STAGES|{"build"}
UNSAFE=re.compile(r"unsafe|unauthor|denied|credential|secret|outside_origin|private|sensitive|navigation|sandbox|isolation|archiv.*(?:digest|identity|path)|release",re.I)


class Rejected(ValueError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)


@dataclass(frozen=True,slots=True)
class Plan:
    diagnosis: str
    source: Selection
    archive: str | None
    digest: str
    mode: str


def _matches(p,v):
    return isinstance(v,str) and bool(p.fullmatch(v))


def _strict(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("duplicate")
        result[k]=v
    return result


def _read(path,root,limit):
    if not isinstance(path,Path) or not path.is_relative_to(root) or path.resolve()!=path or root.resolve()!=root:
        raise Rejected("local_resume_receipt_unverified")
    for node in (*tuple(reversed(path.parents)),path):
        if not node.is_relative_to(root):continue
        info=node.lstat()
        if (getattr(info,"st_file_attributes",0)&0x400 or
            not (stat.S_ISREG(info.st_mode) if node==path else stat.S_ISDIR(info.st_mode))):
            raise Rejected("local_resume_receipt_unverified")
    if not 0<info.st_size<=limit or info.st_nlink!=1:
        raise Rejected("local_resume_receipt_unverified")
    with path.open("rb") as f:
        live=os.fstat(f.fileno())
        if (live.st_ino,live.st_dev,live.st_mtime_ns,live.st_size)!=(info.st_ino,info.st_dev,info.st_mtime_ns,info.st_size):
            raise Rejected("local_resume_receipt_unverified")
        packet=f.read(limit+1)
    if len(packet)!=info.st_size or path.stat().st_mtime_ns!=info.st_mtime_ns or path.resolve()!=path:
        raise Rejected("local_resume_receipt_unverified")
    return packet


def classify(doc,did,runner_hash,*,digest):
    if (not isinstance(doc,dict) or doc.get("schema")!="studio/public-github-diagnosis/v1" or not _matches(TASK,did)
            or doc.get("id")!=did or not _matches(COMMIT,doc.get("revision")) or doc.get("filmPass") is not False
            or not _matches(DIGEST,digest)):
        raise Rejected("local_resume_requires_fixed_public_commit")
    repo=doc.get("repo")
    if not isinstance(repo,str):raise Rejected("local_resume_requires_fixed_public_commit")
    try:source=parse("https://github.com/"+repo+"/commit/"+doc["revision"])
    except ValueError:raise Rejected("local_resume_requires_fixed_public_commit") from None
    if source.repo!=repo or source.revision!=doc["revision"] or doc.get("recoveryMode") or doc.get("authorRelease"):
        raise Rejected("local_resume_requires_fixed_public_commit")
    stage,reason,kind,actual=doc.get("stage"),doc.get("reason"),doc.get("sourceClass"),doc.get("status")
    reason=reason if isinstance(reason,str) else ""
    if not isinstance(stage,str) or actual not in ("failed","partial","staged","working"):
        raise Rejected("local_resume_no_recoverable_stage")
    interrupted=actual=="working"
    if interrupted:
        from backend.local_checkpoint import projected_status
        if projected_status(doc,{"busy":False})!="interrupted":
            raise Rejected("local_resume_checkpoint_not_yet_clear")
    if UNSAFE.search(reason):
        raise Rejected("local_resume_safety_boundary_unchanged")
    archive=doc.get("archiveSha256")
    official=f"https://codeload.github.com/{repo}/zip/{source.revision}"
    if archive is None and stage=="download" and (reason in SOURCE_RETRY or interrupted and not reason) and kind in (None,"public-github") and doc.get("officialSource") in (None,official):
        mode="same-source-download"
    elif kind=="public-github" and doc.get("officialSource")==official and _matches(DIGEST,archive):
        prior_runner=doc.get("runnerSha256")
        one=doc.get("singleActionVerified") is True
        if one and stage in FINISH_STAGES:
            mode="reuse-evidence-finish"
        elif one and stage in CAPTURE_STAGES and prior_runner==runner_hash and _matches(DIGEST,runner_hash):
            keep=doc.get("captureRetries",0)
            if type(keep) is not int or not 0<=keep<2:raise Rejected("local_resume_capture_retries_exhausted")
            mode="reuse-evidence-capture"
        elif stage in RECHECK_STAGES and _matches(DIGEST,prior_runner) and _matches(DIGEST,runner_hash) and prior_runner!=runner_hash:
            mode="same-snapshot-new-check"
        elif interrupted and stage in RECHECK_STAGES and not one:
            mode="same-snapshot-after-interruption"
        else:raise Rejected("local_resume_no_recoverable_stage")
    else:raise Rejected("local_resume_no_recoverable_stage")
    return Plan(did,source,archive,digest,mode)


def verify_available_evidence(plan,doc):
    if plan.archive is None:return
    from tools.job_storage import allowed_job,archive_path,job_dir
    name=doc.get("archiveName") or plan.archive+".zip"
    if name!=plan.archive+".zip":raise Rejected("local_resume_archive_reference_unverified")
    try:
        p=archive_path(name)
        if hashlib.sha256(_read(p,p.parent,ARCHIVE_LIMIT)).hexdigest()!=plan.archive:
            raise Rejected("local_resume_cached_snapshot_mismatch")
    except (OSError,ValueError,RuntimeError):raise Rejected("local_resume_cached_snapshot_mismatch") from None
    if plan.mode.startswith("reuse-evidence-"):
        try:job=job_dir(plan.diagnosis,new=True)
        except (OSError,ValueError):raise Rejected("local_resume_evidence_unavailable_in_copy") from None
        if not job.is_dir() or not allowed_job(job,plan.diagnosis,write=True):
            raise Rejected("local_resume_evidence_unavailable_in_copy")


def open_plan(did,*,root=ROOT,expected_digest=None,validate_media=False):
    if not _matches(TASK,did) or expected_digest is not None and not _matches(DIGEST,expected_digest):
        raise Rejected("local_resume_receipt_unverified")
    try:
        raw=_read(root/"workbench"/"diagnoses"/(did+".json"),root,RECEIPT_LIMIT)
        digest=hashlib.sha256(raw).hexdigest()
        if expected_digest is not None and expected_digest!=digest:raise Rejected("local_resume_receipt_changed")
        doc=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=_strict)
        runner=hashlib.sha256(_read(root/"tools"/"offline_trial.py",root,4_000_000)).hexdigest()
    except Rejected:raise
    except (ValueError,OSError,RecursionError,RuntimeError):raise Rejected("local_resume_receipt_unverified") from None
    plan=classify(doc,did,runner,digest=digest)
    if validate_media:verify_available_evidence(plan,doc)
    return plan,doc
