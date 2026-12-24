"""Finish only a completely verified saved capture in a new private job."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import secrets

from tools.local_public_resume import FINISH_STAGES, Plan, Rejected, ROOT, _read, open_plan

MODE="private-evidence-finish"
_RUN=re.compile(r"finish-[0-9a-f]{18}\Z")
_HASH=re.compile(r"[a-f0-9]{64}\Z")
_FILM=re.compile(r"[a-f0-9]{16}\Z")


@dataclass(frozen=True,slots=True)
class FrozenFinish:
    path: Path
    diagnosis: str
    parent_sha: str
    archive_sha: str
    trial_sha: str
    narrative_sha: str
    clip_sha: str


def require(ok,code="local_finish_complete_source_required"):
    if not ok:raise Rejected(code)


def _seal(plan, expected=None):
    from tools.evidence_check import audit
    current, doc=open_plan(plan.diagnosis,expected_digest=plan.digest,validate_media=True)
    require(current==plan and isinstance(plan,Plan) and plan.mode=="reuse-evidence-finish")
    require(doc.get("status") in ("failed","partial") and doc.get("stage") in FINISH_STAGES and
            doc.get("filmPass") is False and doc.get("singleActionVerified") is True)
    check=audit(plan.diagnosis,expected_revision=plan.source.revision)
    source=check["source"]
    phases=check["phases"]
    require(source.get("status")=="verified" and source.get("diagnosisSha256")==plan.digest and
            source.get("archiveSha256")==plan.archive and
            all(phases.get(k,{}).get("status")=="verified" for k in ("before","action","negativeControl","independentReplay")))
    keys=source.get("trialSha256"),source.get("narrativeSha256"),phases["before"].get("sourceClipSha256")
    require(all(isinstance(n,str) and _HASH.fullmatch(n) for n in keys))
    if expected is not None:
        require(keys==(expected.trial_sha,expected.narrative_sha,expected.clip_sha),
                "local_finish_original_evidence_changed")
    return doc,keys


def renderer_context(token,did,folder,nar,gate,proof,rows):
    from backend.evidence_reel import secure,sha
    require(isinstance(token,FrozenFinish) and token.diagnosis==did and _RUN.fullmatch(token.path.name))
    home=secure(ROOT,"workbench","private-finish",token.path.name)
    require(home==token.path and home.is_dir() and not home.is_junction() and not any(home.iterdir()),
            "local_finish_private_output_not_empty")
    require(len(rows)>=1 and all(r.get("file")=="take00.clip" and r.get("hash")==token.clip_sha and
                                  _inside(r.get("resultROI")) and _inside(r.get("control")) for r in rows))
    require(gate.get("archiveSha256")==token.archive_sha and sha(secure(folder,"trial.json"))==token.trial_sha and
            sha(secure(nar,"narrative.json"))==token.narrative_sha and
            proof.get("clip",{}).get("sha256")==token.clip_sha and
            sha(secure(ROOT,"workbench","diagnoses",did+".json"))==token.parent_sha,
            "local_finish_original_evidence_changed")
    return home


def _inside(box):
    if not isinstance(box,(list,tuple)) or len(box)!=4 or not all(type(n) in (int,float) and 0<=n<=1 for n in box):
        return False
    x,y,w,h=box
    return w>=.0025 and h>=.004 and w/2<=x<=1-w/2 and h/2<=y<=1-h/2


def copy_clip(work,nar,token):
    from backend.evidence_reel import secure,sha
    from tools.media_workspace import enough_for
    require(work.is_relative_to(token.path) and work.resolve()==work and work.parent==token.path)
    original=secure(nar,"take00.clip")
    contents=_read(original,ROOT,30*1024**2)
    require(hashlib.sha256(contents).hexdigest()==token.clip_sha,"local_finish_original_evidence_changed")
    enough_for(work,len(contents))
    dest=secure(work,"sealed-source");dest.mkdir()
    copied=secure(dest,"take00.clip")
    with copied.open("xb") as f:f.write(contents)
    require(sha(copied)==token.clip_sha,"local_finish_copied_source_mismatch")
    return dest


def run(plan, progress, *, builder=None):
    from backend import product_campaign
    from backend.evidence_reel import secure,sha
    from backend.github_trial import narrative_name
    from tools.evidence_check import decode_patches, final_picture, raw_steps
    from tools.job_storage import job_dir
    did=plan.diagnosis
    parent,keys=_seal(plan)
    root=secure(ROOT,"workbench","private-finish")
    root.mkdir(exist_ok=True)
    require(root.is_dir() and not root.is_junction(),"local_finish_private_output_not_empty")
    home=secure(root,"finish-"+secrets.token_hex(9));home.mkdir()
    token=FrozenFinish(home,did,plan.digest,plan.archive,*keys)
    progress(dict(id=did,stage="edit",status="working",reason="local_finish_using_existing_native_recording"))
    try:
        report=(builder or product_campaign.build)(did,private_finish=token)
    except product_campaign.Blocked as exc:
        raise Rejected("local_finish_render_not_verified") from exc
    require(isinstance(report,dict) and _FILM.fullmatch(str(report.get("id",""))) and
            report.get("releaseApproved") is False and report.get("automaticFirstPass") is False and
            report.get("audioMode")=="video-only" and report.get("operatorSupplement") is None and
            report.get("privateFinish")==home.name and report.get("originalDiagnosisSha256")==plan.digest,
            "local_finish_result_not_bound")
    rid=report["id"]
    _seal(plan,token)
    nar=secure(job_dir(did),narrative_name(parent))
    from tools.evidence_check import record
    proof, digest=record(secure(nar,"narrative.json"))
    require(digest==token.narrative_sha,"local_finish_original_evidence_changed")
    clip, count, steps, _, _, ends=raw_steps(nar,proof)
    require(clip==token.clip_sha and all(_inside(s.get("resultROI")) for s in steps))
    verified=final_picture(home,did,rid,parent,token.trial_sha,token.narrative_sha,clip,count,steps,ends,decode_patches,ROOT)
    # Never publish a derivative when the original receipt or inputs changed.
    _seal(plan,token)
    original=secure(ROOT,"workbench","diagnoses",did+".json")
    require(sha(original)==token.parent_sha,"local_finish_original_evidence_changed")
    prefix=f"workbench/private-finish/{home.name}/"
    ledger={"schema":"studio/private-evidence-finish/v1","id":home.name,"originalDiagnosis":did,
            "originalDiagnosisSha256":plan.digest,"originalStage":parent["stage"],"originalReason":parent.get("reason"),
            "repo":plan.source.repo,"revision":plan.source.revision,"archiveSha256":token.archive_sha,
            "trialSha256":token.trial_sha,"narrativeSha256":token.narrative_sha,"sourceClipSha256":token.clip_sha,
            "reopenedRepository":False,"createdListeningService":False,"recordedAnyNewFrames":False,"commercialApproved":False,
            "videoOnly":True,"filmId":rid,"filmSha256":verified["sha256"],"reviewSha256":verified["reviewSha256"],
            "nativeDecodedCount":verified["decodedRegions"]}
    with secure(home,"finish.json").open("xb") as f:
        f.write((json.dumps(ledger,indent=2,ensure_ascii=True)+"\n").encode("utf8"))
    progress(dict(id=did,stage="delivery",status="candidate",reason="local_finish_candidate_original_receipt_unchanged"))
    return {**{k:parent.get(k) for k in ("repo","revision","sourceBranch","archiveSha256","capturedSteps","observedPreviews")},
            "id":did,"status":"candidate","stage":"delivery","kind":"native-candidate",
            "reason":"local_finish_candidate_original_receipt_unchanged","receipt":f"workbench/diagnoses/{did}.json",
            "video":prefix+rid+"/film.mp4","movieReceipt":prefix+rid+"/review.json","privateReceipt":prefix+"finish.json",
            "privateRun":home.name,"originalDiagnosisSha256":plan.digest,"firstPass":False,
            "resumedFrom":did,"continuationMode":MODE,"duration":report["duration"],"filmPass":True,
            "singleActionVerified":True,"nativeDecodedCount":verified["decodedRegions"],"commercialApproved":False,
            "createdListeningService":False}
