"""Run the same GitHub product pipeline without creating a listening service."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import errno
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
from urllib import error, request

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from backend.launch_profile import port_for
PORT=port_for(ROOT)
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
    return True


def _legacy_owner_may_be_active(dir):
    """Check older CLI markers without removing one or signalling a process."""
    from backend.evidence_reel import secure
    p=secure(dir,".launchkit-run-public.lock")
    try:
        entry=p.lstat()
    except FileNotFoundError:
        return False
    if (not stat.S_ISREG(entry.st_mode) or getattr(entry,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT
        or not 26<=entry.st_size<=36):
        return True
    with p.open("rb") as f:
        live=os.fstat(f.fileno())
        if (live.st_dev,live.st_ino,live.st_size)!=(entry.st_dev,entry.st_ino,entry.st_size):return True
        match=re.fullmatch(rb"([0-9]{1,10}) [a-f0-9]{24}",f.read(37))
    if not match or not 0<int(match[1])<=0xFFFFFFFF:return True
    from ctypes import WinDLL, get_last_error, wintypes
    kernel=WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes=(wintypes.HANDLE,wintypes.DWORD)
    kernel.WaitForSingleObject.restype=wintypes.DWORD
    kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
    kernel.CloseHandle.restype=wintypes.BOOL
    handle=kernel.OpenProcess(0x00100000,False,int(match[1]))  # Windows SYNCHRONIZE only.
    if not handle:
        return get_last_error()!=87  # ERROR_INVALID_PARAMETER: no such process ID.
    try:
        return kernel.WaitForSingleObject(handle,0)!=0  # WAIT_OBJECT_0 means already exited.
    finally:
        kernel.CloseHandle(handle)


def _valid_marker(path, fd):
    info=path.lstat()
    body=os.fstat(fd)
    return (path.resolve()==path and stat.S_ISREG(info.st_mode) and stat.S_ISREG(body.st_mode)
        and not (getattr(info,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)
        and info.st_nlink==body.st_nlink==1 and info.st_size==body.st_size==0
        and (info.st_dev,info.st_ino)==(body.st_dev,body.st_ino) and info.st_ino!=0)


@contextmanager
def _lock(dir):
    # The inode is a permanent, empty marker. The Windows kernel releases the
    # byte-range lock when the descriptor or owning process exits, even if
    # Python teardown never runs. Do not delete/recreate it to "free" the slot.
    if os.name!="nt":raise CLIError("the_copy_local_browser_requires_windows")
    import msvcrt
    from backend.evidence_reel import secure
    try:
        p=secure(dir,".launchkit-run-public.lease")
        fd=os.open(p,os.O_CREAT|os.O_RDWR|os.O_BINARY|os.O_NOINHERIT,0o600)
    except (OSError,ValueError):
        raise CLIError("local_diagnosis_lease_unavailable") from None
    locked=False
    try:
        if not _valid_marker(p,fd):
            raise CLIError("local_diagnosis_lease_identity_not_verified")
        try:
            msvcrt.locking(fd,msvcrt.LK_NBLCK,1)
            locked=True
        except OSError as exc:
            if exc.errno in (errno.EACCES,errno.EAGAIN,errno.EDEADLK):
                raise CLIError("another_command_owns_the_local_diagnosis_lock") from None
            raise CLIError("local_diagnosis_lease_unavailable") from None
        if not _valid_marker(p,fd):
            raise CLIError("local_diagnosis_lease_identity_not_verified")
        if _legacy_owner_may_be_active(dir):
            raise CLIError("older_local_diagnosis_may_still_be_running")
        yield
    finally:
        if locked:
            try:
                os.lseek(fd,0,os.SEEK_SET)
                msvcrt.locking(fd,msvcrt.LK_UNLCK,1)
            except OSError:
                pass  # close still releases a descriptor-owned lock.
        os.close(fd)


def _key(data,key,regex):
    v=data.get(key)
    return v if isinstance(v,str) and regex.fullmatch(v) else None


def outcome(d):
    did=_key(d,"id",TASK)
    if not did:raise CLIError("invalid_workbench_diagnosis_identity")
    result={k:d.get(k) for k in ("id","repo","revision","sourceBranch","pinTransport","status","stage","reason",
                                "duration","nativeDecodedCount","firstPass","archiveSha256","filmPass","singleActionVerified","capturedSteps","previewHealth","observedPreviews")}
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


def resume_saved(did,expected,progress):
    temp=_environment()
    from backend.core import BRANCH_ID
    from backend.github_trial import resume
    from tools.local_public_resume import Rejected,open_plan
    try:
        initial,_=open_plan(did,expected_digest=expected,validate_media=True)
    except Rejected as exc:raise CLIError(exc.code) from None
    if initial.mode=="reuse-evidence-finish":
        assert_workbench_idle(BRANCH_ID)
        from tools.private_evidence_finish import run as finish_only
        try:return finish_only(initial,progress)
        except Rejected as exc:raise CLIError(exc.code) from None
    with _lock(temp):
        online=assert_workbench_idle(BRANCH_ID)
        try:plan,_=open_plan(did,expected_digest=expected,validate_media=True)
        except Rejected as exc:raise CLIError(exc.code) from None
        if online and plan.mode.startswith("reuse-evidence-"):
            raise CLIError("local_resume_use_running_workbench")
        doc=resume(did,progress,expected_local_receipt=plan.digest)
        lineage_ok=(doc.get('id')==did if plan.mode.startswith('reuse-evidence-') else doc.get('parent')==did and doc.get('id')!=did)
        if (not lineage_ok or doc.get('repo')!=plan.source.repo or doc.get('revision')!=plan.source.revision or doc.get('firstPass') is not False or
                plan.archive is not None and doc.get('archiveSha256')!=plan.archive):
            raise CLIError('local_resume_result_identity_mismatch')
        return dict(outcome(doc),resumedFrom=did,continuationMode=plan.mode)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    operation=parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("url",nargs="?",help="Canonical public GitHub repository or 40-digit commit link")
    operation.add_argument("--resume",metavar="DIAGNOSIS",help="Reopen an eligible local failure receipt at its exact public GitHub commit")
    operation.add_argument("--prepare-isolated-runtime",metavar="DIAGNOSIS",
                           help="Print a verified public-source handoff; does not start any runner")
    parser.add_argument("--expect-receipt-sha",help="Exact SHA-256 of the preserved local diagnosis receipt")
    parser.add_argument("--branch",default="",help="Optional exact branch on a repository root link")
    a=parser.parse_args(argv)
    saved=a.resume or a.prepare_isolated_runtime
    if saved and (a.branch or not TASK.fullmatch(saved) or not a.expect_receipt_sha or not DIGEST.fullmatch(a.expect_receipt_sha)) or not saved and a.expect_receipt_sha:
        parser.error('saved operations require a diagnosis ID and receipt SHA, without a branch or URL')
    if a.prepare_isolated_runtime:
        sys.path.insert(0,str(ROOT))
        from tools.isolated_runtime_handoff import Rejected, prepare
        try: handoff=prepare(a.prepare_isolated_runtime,a.expect_receipt_sha)
        except Rejected as exc:
            print(json.dumps({'status':'not-started','reason':exc.code}),file=sys.stderr,flush=True)
            return 2
        print(json.dumps(handoff,ensure_ascii=True),flush=True)
        return 0  # descriptor exported; no execution, health check, or film
    previous=None
    def progress(doc):
        nonlocal previous
        view={k:doc.get(k) for k in ("id","stage","status","reason")}
        if view!=previous:
            previous=view
            print(json.dumps(view,ensure_ascii=True),file=sys.stderr,flush=True)
    try:final=resume_saved(a.resume,a.expect_receipt_sha,progress) if a.resume else start(a.url,a.branch,progress)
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
