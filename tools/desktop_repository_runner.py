"""A bounded desktop adapter for the existing no-listener repository CLI."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from queue import Empty, Full, Queue
import re
import stat
import subprocess
import sys
from threading import Event, Thread
import time
from urllib.parse import quote, urlsplit

from backend.github_reference import Refused as _BadReference, parse as _parse, valid_branch
from tools.process_temp import process_temp
from tools.local_public_resume import Plan as ResumePlan, Rejected as ResumeRejected, open_plan


ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = ROOT / "tools" / "run_public_repository.py"
_DID = re.compile(r"diag-[0-9a-f]{18}")
_FILM = re.compile(r"[0-9a-f]{16}")
_PRIVATE_FINISH = re.compile(r"finish-[0-9a-f]{18}")
_REV = re.compile(r"[0-9a-f]{40}")
_HASH = re.compile(r"[0-9a-f]{64}")
_CODE = re.compile(r"[a-z][a-z0-9]{0,30}(?:_[a-z0-9]{1,25}){1,13}")
_MEMBER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,238}")
_MAX_STDOUT = 192 * 1024
_MAX_STDERR = 192 * 1024
_MAX_LINE = 4096
_CHUNK = 4096
_STAGES = frozenset({"pin","download","research","build","startup","action","result","capture","director",
                      "edit","screening","delivery","release","input","source","qualification"})
_STATUS = frozenset({"registered","working","failed","partial","candidate","author_candidate","staged",
                     "fixture_candidate","not-started","interrupted"})
_TERMINAL = frozenset({"failed","partial","candidate","author_candidate","staged","interrupted"})
_KIND = {
    "native-candidate": "reels",
    "author-artifact-candidate": "reels",
    "partial-native-stills": "partial-native-preview",
    "documentary-candidate": "editorial-fallback",
    "licensed-documentation-still": "editorial-material",
    "no-film": None,
}
_FILM_FOLDERS = r"(?:reels/[0-9a-f]{16}|private-finish/finish-[0-9a-f]{18}/[0-9a-f]{16}|(?:partial-native-preview|editorial-fallback)/diag-[0-9a-f]{18})"
_OUTPUTS = {
    "receipt": re.compile(r"workbench/diagnoses/diag-[0-9a-f]{18}\.json"),
    "video": re.compile(r"workbench/" + _FILM_FOLDERS + r"/film\.mp4"),
    "movieReceipt": re.compile(r"workbench/" + _FILM_FOLDERS + r"/review\.json"),
    "still": re.compile(r"workbench/editorial-material/diag-[0-9a-f]{18}/poster\.jpg"),
    "materialReceipt": re.compile(r"workbench/editorial-material/diag-[0-9a-f]{18}/review\.json"),
    "privateReceipt": re.compile(r"workbench/private-finish/finish-[0-9a-f]{18}/finish\.json"),
}
_WIN_ENV = frozenset({"SYSTEMROOT","WINDIR","SYSTEMDRIVE","PROGRAMFILES","PROGRAMFILES(X86)","PROGRAMW6432"})
_WIN_VALUE = re.compile(r"[A-Za-z]:(?:\\[A-Za-z0-9 _().-]+)*\\?")
_MEDIA_FLAGS = ("createdListeningService", "commercialApproved")


class RunnerRejected(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _matches(regex, value):
    return isinstance(value, str) and bool(regex.fullmatch(value))


def _code(v):
    if not _matches(_CODE, v) or len(v) > 118 or re.match(r"(?:gh[opsru]|sk|ak)[_-]", v):
        return None
    return v


def _enum(value, choices):
    return value if isinstance(value, str) and value in choices else None


def validated_inputs(url, branch):
    """Only explicit official HTTPS references; the CLI parser is authoritative."""
    if (not isinstance(url, str) or not 3 <= len(url) <= 232 or
            any(ord(c) < 32 or ord(c) > 126 for c in url)):
        raise RunnerRejected("expected_public_github_repository")
    url = url.strip(" ")
    if not url.startswith("https://github.com/") or any(c in url for c in ("%","\\","?","#","@")):
        raise RunnerRejected("expected_canonical_public_github_url")
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc != "github.com" or u.query or u.fragment or u.username is not None:
        raise RunnerRejected("only_github_com_is_accepted")
    if branch is None:
        branch = ""
    if (not isinstance(branch, str) or len(branch) > 120 or
            any(ord(c) < 32 or ord(c) > 126 for c in branch)):
        raise RunnerRejected("invalid_public_branch_name")
    branch = branch.strip(" ")
    try:
        _parse(url, branch)
    except _BadReference as exc:
        raise RunnerRejected(_code(str(exc)) or "invalid_repository_reference") from None
    return url, branch or None


def _plain_local(path, *, directory=False):
    if not isinstance(path, Path) or not path.is_absolute() or not path.is_relative_to(ROOT):
        return False
    try:
        node = ROOT
        chain = (ROOT,) + tuple(path.parents)
        for p in chain:
            if not p.is_relative_to(ROOT):
                break
            info = p.lstat()
            if (not stat.S_ISDIR(info.st_mode) or p.resolve(strict=True) != p or
                    getattr(info, "st_file_attributes", 0) & 0x400):
                return False
        for part in path.relative_to(ROOT).parts:
            if part in (".", ".."):
                return False
            node = node / part
        info = node.lstat()
        return (node.resolve(strict=True) == node and not getattr(info,"st_file_attributes",0) & 0x400 and
                (stat.S_ISDIR(info.st_mode) if directory else
                 stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size > 0))
    except (OSError, ValueError, RuntimeError):
        return False


def output_path(value, kind):
    """Resolve just the CLI's canonical copy-local receipt/media patterns."""
    regex = _OUTPUTS.get(kind) if isinstance(kind, str) else None
    if regex is None or not _matches(regex, value):
        return None
    path = ROOT.joinpath(*value.split("/"))
    return path if _plain_local(path) else None


def _environment(source, tmp):
    target = str(tmp)
    forward = {}
    for name, value in source.items():
        top = name.upper()
        if (top in _WIN_ENV and _matches(_WIN_VALUE, value) and
            ".." not in value and len(value) <= 160):
            forward[top] = value
    forward.update({k: target for k in ("TEMP","TMP","TMPDIR")})
    for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        forward[key] = "1"
    return forward


def _strict(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON field")
        out[key] = value
    return out


def _json(body):
    try:
        value = json.loads(body.decode("utf-8"), object_pairs_hook=_strict)
    except (UnicodeError, ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def _change(body):
    j = _json(body)
    if not j:
        return None
    status = _enum(j.get("status"), _STATUS)
    if status == "not-started":
        # No arbitrary process error strings are passed to the desktop.
        return {"status":status,"stage":None,"reason":_code(j.get("reason")) or "local_diagnosis_not_started",
                "diagnosis":None}
    if status == "interrupted":
        last = j.get("last")
        return {"status":status,"stage":_enum(last.get("stage"),_STAGES) if isinstance(last,dict) else None,
                "reason":"local_diagnosis_interrupted",
                "diagnosis":last["id"] if isinstance(last,dict) and _matches(_DID,last.get("id")) else None}
    stage, did = _enum(j.get("stage"), _STAGES), j.get("id")
    if stage and status and _matches(_DID, did):
        return {"status":status,"stage":stage,"reason":_code(j.get("reason")),"diagnosis":did}
    return None


def _number(v, cap, *, integer=False):
    allowed = (int,) if integer else (int,float)
    return v if type(v) in allowed and 0 <= v <= cap and math.isfinite(v) else None


def _safe_member(v):
    return _matches(_MEMBER,v) and all(n not in ("",".","..") and not n.endswith(".") for n in v.split("/"))


def _observed(j, digest):
    if (not isinstance(j,dict) or j.get("schema")!="studio/observed-preview/v1" or
          not _matches(_HASH,digest) or j.get("archiveSha256")!=digest or j.get("backendVerified") is not False):
        return None
    src=j.get("entries")
    if not isinstance(src,list) or not 1<=len(src)<=6:
        return None
    out=[]
    for row in src:
        if (not isinstance(row,dict) or not _safe_member(row.get("entry")) or
            not row["entry"].lower().endswith((".html",".htm")) or
            any(item["entry"].casefold()==row["entry"].casefold() for item in out)):
            return None
        out.append({"entry":row["entry"],"visibleNodes":_number(row.get("visibleNodes"),5000,integer=True),
                    "eligiblePlans":_number(row.get("eligiblePlans"),200,integer=True)})
    return {"schema":j["schema"],"archiveSha256":digest,"backendVerified":False,"entries":out}


def _source_brief(source, row):
    if (not isinstance(source,dict) or source.get("schema")!="studio/source-recovery-brief/v1" or
            not _matches(_REV,row["revision"]) or
            source.get("diagnosis")!=row["id"] or any(source.get(k)!=row[k] for k in ("repo","revision","stage","reason")) or
            any(source.get(k) is not False for k in ("nativeResultVerified","filmPass","releaseApproved")) or
            type(source.get("previewOpened")) is not bool):
        return None
    base=f"https://github.com/{row['repo']}"
    if source.get("sourceUrl")!=base+"/tree/"+row["revision"]:
        return None
    cov=_enum(source.get("archiveCoverage"),{"pinned-source-only","archive-unverified","verified-archive"})
    if cov=="verified-archive":
        if not _matches(_HASH,row["archiveSha256"]) or source.get("archiveSha256")!=row["archiveSha256"]:
            return None
    elif not cov or source.get("archiveSha256") is not None or source.get("sources")!=[] or source.get("previewOpened"):
        return None
    items=source.get("sources")
    if not isinstance(items,list) or len(items)>12:
        return None
    out=[]
    for item in items:
        if (not isinstance(item,dict) or not _safe_member(item.get("member")) or
            not _enum(item.get("kind"),{"documentation","build-declaration","page-candidate","license"}) or
            item.get("url")!=base+"/blob/"+row["revision"]+"/"+quote(item["member"],safe="/") or
            not _matches(_HASH,item.get("sha256")) or
            any(prev["member"].casefold()==item["member"].casefold() for prev in out)):
            return None
        out.append({k:item[k] for k in ("kind","member","url","sha256")})
    return {
        "schema":source["schema"],"diagnosis":row["id"],"repo":row["repo"],"revision":row["revision"],
        "sourceUrl":source["sourceUrl"],"sourceBranch":source.get("sourceBranch") if valid_branch(source.get("sourceBranch")) else None,
        "stage":row["stage"],"reason":row["reason"],"archiveSha256":source.get("archiveSha256"),"archiveCoverage":cov,
        "sources":out,"previewOpened":bool(source["previewOpened"] and row.get("observedPreviews")),
        "nativeResultVerified":False,"filmPass":False,"releaseApproved":False,
    }


def _recovery(value, row):
    if not isinstance(value,dict) or value.get("schema")!="studio/automatic-recovery/v1":
        return None
    stages={}
    for name in ("authorPreview","partialAction","editorial"):
        child=value.get(name)
        if not isinstance(child,dict):
            continue
        status=_enum(child.get("status"),{"candidate","material","no-material","unavailable","not-needed",
                                        "not-eligible","not-started","skipped","failed"})
        if status:
            stages[name]={"status":status,"reason":_code(child.get("reason")),
                          "acceptedCount":_number(child.get("acceptedCount"),20,integer=True),
                          "withheldUnclearScope":_number(child.get("withheldUnclearScope"),20000,integer=True)}
    brief=_source_brief(value.get("sourceBrief"), row)
    if brief:
        stages["sourceBrief"]=brief
    if not stages:
        return None
    return {"schema":value["schema"], **stages}


def _final(body, code, selected, latest):
    j=_json(body)
    if not j or any(j.get(k) is not False for k in _MEDIA_FLAGS):
        return None
    kind,stage,status = _enum(j.get("kind"),_KIND),_enum(j.get("stage"),_STAGES),_enum(j.get("status"),_TERMINAL)
    did,repo,rev = j.get("id"),j.get("repo"),j.get("revision")
    if (not _matches(_DID,did) or latest and latest.get("diagnosis") not in (None,did) or not kind or not stage or not status or
        not isinstance(repo,str) or repo.casefold()!=selected.repo.casefold() or
        rev is not None and not _matches(_REV,rev) or
        selected.revision and rev not in (None,selected.revision) or
        j.get("receipt")!=f"workbench/diagnoses/{did}.json" or
        code!=(0 if kind=="native-candidate" else 2)):
        return None
    sha=j.get("archiveSha256")
    if sha is not None and not _matches(_HASH,sha):
        return None
    branch=j.get("sourceBranch")
    if branch not in (None,"") and (not valid_branch(branch) or selected.branch and branch!=selected.branch):
        return None
    if ("filmPass" in j and (type(j["filmPass"]) is not bool or
                             j["filmPass"]!=(kind=="native-candidate"))):
        return None
    result={"id":did,"repo":repo,"revision":rev,"sourceBranch":branch or None,"status":status,"stage":stage,"kind":kind,
            "reason":_code(j.get("reason")) or ("native_candidate_available" if kind=="native-candidate" else "see_diagnosis_receipt"),
            "archiveSha256":sha,"filmPass":kind=="native-candidate","commercialApproved":False,
            "createdListeningService":False,"receipt":j["receipt"],
            "duration":_number(j.get("duration"),3600),"nativeDecodedCount":_number(j.get("nativeDecodedCount"),10000,integer=True),
            "capturedSteps":_number(j.get("capturedSteps"),100,integer=True),
            "singleActionVerified":j.get("singleActionVerified") if type(j.get("singleActionVerified")) is bool else None,
            "firstPass":j.get("firstPass") if type(j.get("firstPass")) is bool else None}
    observed=_observed(j.get("observedPreviews"),sha)
    if observed:
        result["observedPreviews"]=observed
    folder=_KIND[kind]
    if kind=="native-candidate" and (status!="candidate" or not rev):
        return None
    if kind not in ("native-candidate","no-film") and (status not in ("failed","partial") or not rev):
        return None
    if folder=="editorial-material":
        base=f"workbench/editorial-material/{did}/"
        if j.get("still")!=base+"poster.jpg" or j.get("materialReceipt")!=base+"review.json":
            return None
        result.update(still=j["still"],materialReceipt=j["materialReceipt"])
    elif folder:
        video, receipt=j.get("video"),j.get("movieReceipt")
        if not (_matches(_OUTPUTS["video"],video) and _matches(_OUTPUTS["movieReceipt"],receipt) and
                video.rsplit("/",1)[0]==receipt.rsplit("/",1)[0]):
            return None
        if folder=="reels":
            rid=video.split("/")[-2]
            if not _matches(_FILM,rid):return None
            if j.get("continuationMode")=="private-evidence-finish":
                hold=j.get("privateRun")
                if (kind!="native-candidate" or not _matches(_PRIVATE_FINISH,hold) or j.get("resumedFrom")!=did or
                        result["firstPass"] is not False or not _matches(_HASH,j.get("originalDiagnosisSha256"))):return None
                prefix=f"workbench/private-finish/{hold}/"
                if (video!=prefix+rid+"/film.mp4" or j.get("privateReceipt")!=prefix+"finish.json"):return None
                result.update(privateReceipt=j["privateReceipt"],privateRun=hold,originalDiagnosisSha256=j["originalDiagnosisSha256"])
            elif not video.startswith("workbench/reels/"):
                return None
        elif video!=f"workbench/{folder}/{did}/film.mp4":
            return None
        result.update(video=video,movieReceipt=receipt)
    add=_recovery(j.get("automaticRecovery"),result)
    if add:
        result["automaticRecovery"]=add
    return result


def _private_receipt_matches(row,plan):
    # The old workbench cannot publish or resolve this private file by URL.
    try:
        p=output_path(row.get("privateReceipt"),"privateReceipt")
        if p is None or p.stat().st_size>32768:return False
        saved=_json(p.read_bytes()) or {}
        return (saved.get("schema")=="studio/private-evidence-finish/v1" and saved.get("id")==row.get("privateRun") and
                saved.get("originalDiagnosis")==plan.diagnosis and saved.get("originalDiagnosisSha256")==plan.digest and
                saved.get("repo")==plan.source.repo and saved.get("revision")==plan.source.revision and saved.get("archiveSha256")==plan.archive and
                saved.get("filmId")==row["video"].split("/")[-2] and saved.get("commercialApproved") is False and
                saved.get("reopenedRepository") is False and saved.get("createdListeningService") is False and
                saved.get("recordedAnyNewFrames") is False and saved.get("videoOnly") is True and
                output_path(row.get("video"),"video") is not None and output_path(row.get("movieReceipt"),"movieReceipt") is not None)
    except (OSError,ValueError,TypeError,AttributeError,KeyError):
        return False


def _drain(pipe, ready, *, line_handler=None, stdout=None):
    size = 0
    line = bytearray()
    drop_line = False
    limit = _MAX_STDOUT if stdout is not None else _MAX_STDERR
    try:
        while True:
            chunk=pipe.read(_CHUNK)
            if not chunk:
                break
            size+=len(chunk)
            if stdout is not None:
                if size<=limit:
                    stdout.extend(chunk)
                elif len(stdout)<=limit:
                    # Record overflow without keeping the actual oversize bytes.
                    stdout.extend(b" "*(limit+1-len(stdout)))
                continue
            if size>limit:
                continue
            lines=chunk.split(b"\n")
            for i,part in enumerate(lines):
                if not drop_line and len(line)+len(part)<=_MAX_LINE:
                    line.extend(part)
                else:
                    drop_line=True
                if i<len(lines)-1:
                    if not drop_line:
                        event=_change(bytes(line))
                        if event:line_handler(event)
                    line.clear()
                    drop_line=False
        if line and not drop_line and size<=limit and line_handler is not None:
            event=_change(bytes(line))
            if event:line_handler(event)
    except (OSError, ValueError):
        pass
    finally:
        try:pipe.close()
        except OSError:pass
        ready.set()


def inspect_resume(did):
    """Read the saved receipt without starting, retrying, or updating a job."""
    try:plan,raw=open_plan(did,validate_media=True)
    except ResumeRejected as exc:raise RunnerRejected(exc.code) from None
    from tools.run_public_repository import CLIError,assert_workbench_idle,outcome
    if plan.mode=="reuse-evidence-capture":
        # A missing shot would mutate the capture; the private finish never opens a repository.
        try:online=assert_workbench_idle(hashlib.sha256(("dot-studio-v1:"+str(ROOT)).encode()).hexdigest()[:24])
        except CLIError as exc:raise RunnerRejected(str(exc)) from None
        if online:raise RunnerRejected("local_resume_use_running_workbench")
    view=outcome(raw)
    if raw.get("status")=="working":view.update(status="interrupted",reason="local_prior_checkpoint_interrupted")
    row=_final(json.dumps(view,ensure_ascii=True).encode('ascii'),2,plan.source,None)
    if not row or row['id']!=did or row['repo']!=plan.source.repo or row['revision']!=plan.source.revision:
        raise RunnerRejected('local_resume_receipt_unverified')
    return plan,row


def resume_run(plan,progress):
    if not isinstance(plan,ResumePlan) or not _matches(_DID,plan.diagnosis) or not _matches(_HASH,plan.digest):
        raise RunnerRejected('local_resume_receipt_unverified')
    return _run(plan.source,['--resume',plan.diagnosis,'--expect-receipt-sha',plan.digest],progress,resume=plan)


def run(url,branch,progress):
    """Run in a GUI worker thread. The child handles the sole lease and idle checks."""
    url,branch=validated_inputs(url,branch)
    return _run(_parse(url,branch or ''),[url]+(['--branch',branch] if branch is not None else []),progress)


def _run(selected,args,progress,*,resume=None):
    if not callable(progress):
        raise RunnerRejected("invalid_progress_callback")
    try:
        if not _plain_local(_SCRIPT):
            raise RunnerRejected("copy_repository_cli_not_verified")
        tmp=process_temp()
        if tmp!=ROOT/"workbench"/"tmp" or not _plain_local(tmp,directory=True):
            raise RunnerRejected("copy_temp_not_verified")
        args=[sys.executable,"-ISB",str(_SCRIPT),*args]
        proc=subprocess.Popen(args,cwd=ROOT,env=_environment(os.environ,tmp),shell=False,bufsize=0,
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),close_fds=True)
    except RunnerRejected:
        raise
    except (OSError,ValueError,RuntimeError):
        raise RunnerRejected("local_repository_process_not_started") from None
    if proc.stdout is None or proc.stderr is None:
        raise RunnerRejected("local_repository_output_unavailable")
    stdout=bytearray()
    ended_out,ended_err=Event(),Event()
    events=Queue(maxsize=64)

    def post(item):
        try:
            events.put_nowait(item)
        except Full:
            try:events.get_nowait()
            except Empty:pass
            try:events.put_nowait(item)
            except Full:pass

    Thread(target=_drain,args=(proc.stdout,ended_out),kwargs={"stdout":stdout},daemon=True).start()
    Thread(target=_drain,args=(proc.stderr,ended_err),kwargs={"line_handler":post},daemon=True).start()
    latest=None
    seen_id=None
    exited=None
    identity_error=False
    while True:
        try:item=events.get(timeout=.1)
        except Empty:item=None
        if item is not None and item!=latest:
            event_id=item.get("diagnosis")
            if seen_id and event_id not in (seen_id,None):
                identity_error=True
            elif not identity_error:
                seen_id=seen_id or event_id
                latest=item
                try:progress(dict(item))
                except Exception:pass  # A view failure cannot end the runner or release its lease.
        code=proc.poll()
        if code is not None:
            if exited is None:exited=time.monotonic()
            if ended_out.is_set() and ended_err.is_set() and events.empty():break
            if time.monotonic()-exited>1.75:
                raise RunnerRejected("local_repository_output_incomplete")
    if identity_error:
        raise RunnerRejected('local_repository_progress_identity_mismatch')
    row=_final(bytes(stdout),code,selected,latest) if len(stdout)<=_MAX_STDOUT else None
    if row is not None:
        if row.get("privateRun") and not resume:
            raise RunnerRejected("local_finish_result_not_bound")
        if resume:
            raw=_json(bytes(stdout)) or {}
            mode=raw.get("continuationMode")
            private=(mode=="private-evidence-finish" and resume.mode=="reuse-evidence-finish")
            lineage_ok=(row['id']==resume.diagnosis) if resume.mode.startswith('reuse-evidence-') else (row['id']!=resume.diagnosis)
            if (not lineage_ok or raw.get('resumedFrom')!=resume.diagnosis or not (mode==resume.mode or private) or
                row['firstPass'] is not False or row['revision']!=resume.source.revision or
                resume.archive is not None and row['archiveSha256']!=resume.archive or
                private and (row.get("originalDiagnosisSha256")!=resume.digest or not _private_receipt_matches(row,resume))):
                raise RunnerRejected('local_resume_result_identity_mismatch')
            row.update(resumedFrom=resume.diagnosis,continuationMode=mode)
        return row
    if latest and latest["status"]=="not-started":
        raise RunnerRejected(latest["reason"])
    if latest and latest["status"]=="interrupted" and code==130:
        raise RunnerRejected("local_diagnosis_interrupted")
    raise RunnerRejected("local_repository_result_unverified")
