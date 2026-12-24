"""Run the same GitHub product pipeline without creating a listening service."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import sys
from urllib import error, request

ROOT=Path(__file__).resolve().parents[1]
PORT=44328
TASK=re.compile(r"diag-[a-f0-9]{18}")
FILM=re.compile(r"[a-f0-9]{16}")
DIGEST=re.compile(r"[a-f0-9]{64}")
MAX_STATUS=2*1024*1024


class CLIError(ValueError):
    pass


class LocalOnlyRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def _get(open_url,path):
    with open_url(f"http://127.0.0.1:{PORT}"+path,timeout=4) as response:
        b=response.read(MAX_STATUS+1)
    if len(b)>MAX_STATUS:raise CLIError("local_service_status_over_budget")
    try:d=json.loads(b)
    except (UnicodeError,ValueError):raise CLIError("local_service_status_unrecognized") from None
    if not isinstance(d,dict):raise CLIError("local_service_status_unrecognized")
    return d


def assert_workbench_idle(branch_id,*,open_url=None):
    open_url=open_url or request.build_opener(request.ProxyHandler({}),LocalOnlyRedirect()).open
    try:s=_get(open_url,"/api/status")
    except error.HTTPError:raise CLIError("local_service_identity_not_verified") from None
    except error.URLError as exc:
        if isinstance(exc.reason,ConnectionRefusedError):return
        raise CLIError("local_service_identity_not_verified") from None
    if s.get("instance")!=branch_id:raise CLIError("port_is_not_verified_as_this_workbench")
    try:states=[_get(open_url,p).get("task") for p in ("/api/diagnosis/status","/api/reel/status")]
    except (error.URLError,TimeoutError):raise CLIError("local_service_status_unrecognized") from None
    if not all(isinstance(s,dict) and type(s.get("busy")) is bool for s in states):
        raise CLIError("local_service_status_unrecognized")
    if any(s["busy"] for s in states):raise CLIError("local_workbench_is_busy")


@contextmanager
def _lock(dir):
    from backend.evidence_reel import secure
    p=secure(dir,".launchkit-run-public.lock")
    credential=(str(os.getpid())+" "+secrets.token_hex(12)).encode("ascii")
    try:f=p.open("xb")
    except FileExistsError:raise CLIError("another_command_owns_the_local_diagnosis_lock") from None
    try:
        with f:
            if f.write(credential)!=len(credential):raise CLIError("local_diagnosis_lock_not_written")
        yield
    finally:
        if p.is_file() and p.resolve()==p and p.stat().st_size==len(credential) and p.read_bytes()==credential:
            p.unlink()


def _key(data,key,regex):
    v=data.get(key)
    return v if isinstance(v,str) and regex.fullmatch(v) else None


def outcome(d):
    did=_key(d,"id",TASK)
    if not did:raise CLIError("invalid_workbench_diagnosis_identity")
    result={k:d.get(k) for k in ("id","repo","revision","sourceBranch","pinTransport","status","stage","reason",
                                "duration","nativeDecodedCount","firstPass","previewHealth","observedPreviews")}
    result.update(receipt="workbench/diagnoses/"+did+".json",createdListeningService=False,
                  commercialApproved=False)
    rid=_key(d,"nativeCandidate",FILM)
    if rid and d.get("status")=="candidate" and d.get("filmPass") is True:
        result.update(kind="native-candidate",video="workbench/reels/"+rid+"/film.mp4",
                      movieReceipt="workbench/reels/"+rid+"/review.json")
        return result
    auto=d.get("automaticRecovery")
    if isinstance(auto,dict):
        for k,kind,folder in (("authorPreview","author-artifact-candidate","reels"),
                              ("partialAction","partial-native-stills","partial-native-preview"),
                              ("editorial","documentary-candidate","editorial-fallback")):
            p=auto.get(k)
            if not isinstance(p,dict) or p.get("status")!="candidate":continue
            key=_key(p,"nativeCandidate",FILM) if k=="authorPreview" else did if p.get("diagnosis")==did else None
            if key:
                prefix=f"workbench/{folder}/{key}/"
                result.update(kind=kind,video=prefix+"film.mp4",movieReceipt=prefix+"review.json")
                return result
        result["automaticRecovery"]=auto
        still=auto.get("editorial")
        if (isinstance(still,dict) and d.get("status") in ("failed","partial") and d.get("filmPass") is False
            and still.get("status")=="material" and still.get("diagnosis")==did
            and still.get("nativeResultVerified") is False and still.get("publicationReviewRequired") is True
            and _key(still,"posterSha256",DIGEST)):
            prefix=f"workbench/editorial-material/{did}/"
            result.update(kind="licensed-documentation-still",still=prefix+"poster.jpg",
                          materialReceipt=prefix+"review.json")
            return result
    result["kind"]="no-film"
    return result


def _environment():
    if os.name!="nt":raise CLIError("the_copy_local_browser_requires_windows")
    runtime=ROOT/".runtime"
    if runtime.resolve()!=runtime or not (runtime/"fastapi"/"__init__.py").is_file() or not (runtime/"dotenv"/"__init__.py").is_file():
        raise CLIError("restore_the_approved_copy_local_runtime")
    sys.path[:0]=[str(ROOT),str(runtime)]
    os.environ["PYTHONPATH"]=str(runtime)
    os.environ["PYTHONDONTWRITEBYTECODE"]="1"
    for k in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):os.environ[k]="1"
    from tools.process_temp import process_temp
    temp=process_temp()
    for k in ("TEMP","TMP","TMPDIR"):os.environ[k]=str(temp)
    return temp


def start(url,branch,progress):
    temp=_environment()
    from backend.core import BRANCH_ID
    from backend.github_trial import diagnose,parse_source
    parse_source(url,branch)
    with _lock(temp):
        assert_workbench_idle(BRANCH_ID)
        task="diag-"+secrets.token_hex(9)
        progress(dict(id=task,stage="pin",status="registered"))
        return outcome(diagnose(url,task,progress,branch=branch))


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url",help="Canonical public GitHub repository or 40-digit commit link")
    parser.add_argument("--branch",default="",help="Optional exact branch on a repository root link")
    a=parser.parse_args(argv)
    previous=None
    def progress(doc):
        nonlocal previous
        view={k:doc.get(k) for k in ("id","stage","status","reason")}
        if view!=previous:
            previous=view
            print(json.dumps(view,ensure_ascii=True),file=sys.stderr,flush=True)
    try:final=start(a.url,a.branch,progress)
    except KeyboardInterrupt:
        print(json.dumps({"status":"interrupted","last":previous}),file=sys.stderr)
        return 130
    except (OSError,ValueError,TimeoutError) as exc:
        # Never serialize arbitrary filesystem or subprocess exception text.
        why=getattr(exc,"reason",None) or (str(exc) if isinstance(exc,CLIError) else type(exc).__name__)
        print(json.dumps({"status":"not-started","reason":why}),file=sys.stderr)
        return 2
    print(json.dumps(final,ensure_ascii=True),flush=True)
    return 0 if final["kind"]=="native-candidate" else 2


if __name__=="__main__":
    # All descendants import from the verified copy runtime, not ambient user
    # site packages. The documented launcher also sets -B.
    sys.dont_write_bytecode=True
    sys.exit(main())
