"""Only public GitHub -> immutable archive -> the unchanged offline evidence gate.
Network acquisition never receives cookies, credentials, redirects or private hosts.
Untrusted code is not installed, imported or executed as a host command."""
from __future__ import annotations
import hashlib, json, os, re, secrets, subprocess, sys, time
from pathlib import Path
from urllib import error, request
from urllib.parse import urlsplit
from backend.core import ROOT,DATA,save,utc
from backend import github_reference as refs
from backend.evidence_reel import secure,read,sha
from backend.github_snapshot_transfer import MAX_ZIP, TOTAL_SECONDS, Refused, exact_url

from tools.media_workspace import media_headroom,enough_for
from tools import compact_github_browser_source as compact
from tools.job_storage import archive_dir,archive_path,job_dir,is_separate
class GateError(ValueError):
    def __init__(self,stage,reason):super().__init__(reason);self.stage=stage;self.reason=reason
class StopRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):raise GateError('download','redirect_refused')
def endpoint(url,*,timeout=18):
    v=urlsplit(url)
    if v.scheme!='https' or v.netloc not in ('api.github.com','codeload.github.com') or v.username or v.password or v.fragment:raise GateError('input','unexpected_download_host')
    # No ambient proxy credentials or persistent browser state.
    opener=request.build_opener(request.ProxyHandler({}),StopRedirect())
    return opener.open(request.Request(url,headers={'User-Agent':'StudioDot-ReadOnlySnapshot/1.0','Accept':'application/vnd.github+json' if v.netloc=='api.github.com' else 'application/zip','Accept-Encoding':'identity'}),timeout=timeout)
def parse_source(raw,branch=""):
    try:return refs.parse(raw,branch)
    except refs.Refused as exc:raise GateError('input',str(exc)) from None

def parse_input(raw):
    # The preregistered blind runner accepts only old-style exact commit URLs.
    choice=parse_source(raw)
    if choice.branch:raise GateError('input','revision_must_be_full_40_hex')
    return choice.repo,choice.revision

def pin_selection(choice):
    deadline=time.monotonic()+24
    def acquire(url):
        left=deadline-time.monotonic()
        if left<=.05:raise TimeoutError('official_git_refs_deadline')
        return endpoint(url,timeout=min(10,left))

    def rest():
        return refs.resolve(choice,acquire)

    try:
        if choice.kind not in ('default','branch'):
            return rest()  # Full commits need no request; tree links keep ambiguity checks.
        from backend.git_ref_transport import probe,probe_scoped,ScopedUnavailable

        def official(query):
            try:return query(choice,deadline)
            except error.HTTPError as exc:
                if exc.code not in (401,404):raise
                exc.close()
                raise GateError('pin','public_repository_not_found_or_private') from None

        try:
            return official(probe_scoped)
        except ScopedUnavailable:
            return official(probe)
        except error.HTTPError as exc:
            if exc.code not in (405,500,501,502,503,504):raise
            exc.close()
            return official(probe)
        except (error.URLError,TimeoutError) as exc:
            if isinstance(exc,error.URLError):
                import socket,ssl
                why=exc.reason
                if isinstance(why,ssl.SSLError) or not isinstance(why,(TimeoutError,ConnectionError,socket.gaierror)):raise
            return official(probe)
    except refs.Refused as exc:
        raise GateError('pin',str(exc)) from None

def download(repo,rev,*,acquisition=None,owner=None):
    audit=acquisition if acquisition is not None else {}
    audit.update(deadlineSeconds=TOTAL_SECONDS,maxAttempts=2,partialBytesReused=False,outcomes=[])
    try:enough_for(ROOT,media_headroom()+65536)
    except (ValueError,OSError):raise GateError('download','disk_reserve_for_snapshot_and_browser') from None
    folder=archive_dir(new=True);folder.mkdir(exist_ok=True,parents=True)
    zurl='https://codeload.github.com/'+repo+'/zip/'+rev
    try:exact_url(zurl)
    except Refused as exc:raise GateError('download',str(exc)) from None
    part=secure(folder,'incoming-'+secrets.token_hex(12)+'.part')
    if part.exists():raise GateError('download','snapshot_partial_path_not_new')
    env={**os.environ,'PYTHONPATH':'','PYTHONDONTWRITEBYTECODE':'1','PYTHONUTF8':'1'}
    try:
        # The child has a single budget spanning its connections, body reads and
        # optional backoff. The wall-clock limit also stops a stuck socket/DNS.
        try:
            proc=subprocess.run([sys.executable,'-B','-S','-m','backend.github_snapshot_transfer',zurl,part.name],
                                cwd=ROOT,env=env,timeout=TOTAL_SECONDS,stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except subprocess.TimeoutExpired:
            audit.update(terminal='snapshot_download_timed_out',processDeadlineReached=True)
            raise GateError('download','snapshot_download_timed_out') from None
        try:
            if len(proc.stdout)>4096:raise ValueError()
            result=json.loads(proc.stdout)
            if not isinstance(result,dict):raise ValueError()
            outcomes=result.get('outcomes')
            if not isinstance(outcomes,list) or len(outcomes)>2 or not all(
                    isinstance(x,str) and re.fullmatch(r'[a-z0-9_]{3,90}',x) for x in outcomes):raise ValueError()
            attempts=result.get('attemptCount')
            if type(attempts) is not int or not 0<=attempts<=2 or result.get('ok') is True and attempts<1:raise ValueError()
            audit.update(outcomes=outcomes,attemptCount=attempts,retryPerformed=attempts==2)
            if proc.returncode or result.get('ok') is not True:
                why=result.get('reason')
                if not isinstance(why,str) or not re.fullmatch(r'[a-z0-9_]{3,90}',why):raise ValueError()
                audit.update(terminal=why)
                raise GateError('download',why)
            h,n=result.get('digest'),result.get('byteCount')
            if (not isinstance(h,str) or not re.fullmatch(r'[0-9a-f]{64}',h) or type(n) is not int or
                    not 4<=n<=MAX_ZIP or not part.is_file() or part.resolve()!=part or
                    part.stat().st_size!=n or sha(part)!=h):raise ValueError()
        except GateError:raise
        except (ValueError,TypeError,OSError):
            audit.update(terminal='snapshot_transfer_worker_invalid_receipt')
            raise GateError('download','snapshot_transfer_worker_invalid_receipt') from None
        if owner is not None:
            try:dest=owner.publish(part,h,n)
            except (ValueError,OSError):raise GateError('download','owned_snapshot_could_not_be_bound') from None
        else:
            dest=archive_path(h+'.zip',new=True)
            if not dest.is_file():
                if not dest.is_relative_to(ROOT):raise GateError('download','read_only_snapshot_no_longer_available')
                try:os.link(part,dest)
                except FileExistsError:pass
        if sha(dest)!=h:raise GateError('download','existing_snapshot_mismatch')
        audit.update(terminal='verified_complete_snapshot',archiveBytes=n)
        if owner is not None:audit['snapshotIsTaskOwned']=True
        return dest,h,n,zurl
    finally:
        # Only the randomly named plain partial owned by this exact call.
        if part.is_file() and not part.is_symlink() and part.resolve()==part:part.unlink()

def download_browser_subset(repo,rev,*,owner=None):
    """One secondary public acquisition, only after the whole ZIP size refusal."""
    folder=archive_dir(new=True)
    try:enough_for(ROOT,media_headroom()+compact.MAX_BYTES)
    except (OSError,ValueError):raise GateError('download','disk_reserve_for_snapshot_and_browser') from None
    folder.mkdir(exist_ok=True,parents=True)
    part=secure(folder,'incoming-'+secrets.token_hex(12)+'.part')
    if part.exists():raise GateError('download','compact_private_part_not_new')
    env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR')}
    try:
        cli=secure(ROOT,'tools','compact_github_browser_source.py')
        try:
            proc=subprocess.run([sys.executable,'-ISB',str(cli),'--repo',repo,'--revision',rev,'--part',part.name],
                cwd=ROOT,env=env,timeout=compact.MAX_SECONDS+4,stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except subprocess.TimeoutExpired:
            raise GateError('download','compact_official_read_deadline') from None
        if len(proc.stdout)>48000:raise ValueError('compact worker JSON bounds')
        received=json.loads(proc.stdout)
        if not isinstance(received,dict):raise ValueError('compact worker JSON format')
        if proc.returncode or received.get('ok') is not True:
            code=received.get('reason')
            if not isinstance(code,str) or not re.fullmatch(r'compact_[a-z0-9_]{3,80}',code):
                code='compact_worker_receipt_invalid'
            raise GateError('download',code)
        receipt,number=received.get('receipt'),received.get('archiveBytes')
        digest=receipt.get('sourceArchiveSha256') if isinstance(receipt,dict) else None
        compact.verify_zip(part,receipt,repo,rev,digest)
        if type(number) is not int or number!=part.stat().st_size:raise ValueError('compact byte count')
        if owner is not None:
            dest=owner.publish(part,digest,number)
        else:
            dest=archive_path(digest+'.zip',new=True)
            if not dest.is_relative_to(ROOT):
                raise GateError('download','compact_read_only_snapshot_unavailable')
            try:os.link(part,dest)
            except FileExistsError:pass
        compact.verify_zip(dest,receipt,repo,rev,digest)
        return dest,digest,number,receipt
    except GateError:
        raise
    except (OSError,ValueError,TypeError):
        raise GateError('download','compact_worker_receipt_invalid') from None
    finally:
        # Touch only the fresh private partial for this attempt.
        if part.is_file() and not part.is_symlink() and part.resolve()==part:part.unlink()


def reports_root():
    f=secure(DATA,'diagnoses');f.mkdir(exist_ok=True);return f
def module_status(d):
    failed=d.get('status') in ('partial','failed');st=d.get('stage');candidate=bool(d.get('nativeCandidate') and d.get('filmSha256'))
    gate=bool(d.get('singleActionVerified'));captures=int(d.get('capturedSteps') or 0)
    research=d.get('understanding') or {};observed=bool(research.get('verifiedWorkflow') and research.get('sources'))
    capture_complete=bool(d.get('narrativeSha256') and (
        captures>=2 or (captures==1 and d.get('workflowMode')=='one-complete-result')))
    stages=(('source',('pin','download'),bool(d.get('archiveSha256')),d.get('archiveSha256')),
            ('research',('research',),observed, research.get('confidence')),
            ('demo_builder',('build','startup','action','result','capture'),capture_complete,{'singleAction':gate,'connectedSteps':captures,'workflowMode':d.get('workflowMode'),'trialReceipt':d.get('receiptSha256')}),
            ('director',('director',),bool(d.get('narrativeSha256') and candidate),d.get('narrativeSha256')),
            ('edit_and_sound',('edit',),candidate,{'duration':d.get('duration'),'codecCheckInMediaReceipt':candidate}),
            ('screening_and_delivery',('screening','delivery'),candidate and int(d.get('nativeDecodedCount',0))>=4,{'decodedNativeSamples':d.get('nativeDecodedCount',0),'filmSha256':d.get('filmSha256')}))
    return [{'module':k,'state':'verified' if ok else 'blocked' if failed and st in names else 'partial' if (k=='demo_builder' and gate) or (k=='research' and bool(research)) else 'working' if not failed and st in names and not candidate else 'not_verified','evidence':e} for k,names,ok,e in stages]
def record(doc):
    doc['moduleChecks']=module_status(doc)
    save(secure(reports_root(),doc['id']+'.json'),doc)
def observed_from_saved_trial(doc):
    """Read-only display projection for older jobs without rewriting their receipts."""
    did=doc.get('id')
    archive=doc.get('archiveSha256')
    expected=doc.get('receiptSha256')
    if (doc.get('sourceClass')!='public-github' or doc.get('stage') not in ('action','result','capture')
        or not re.fullmatch(r'diag-[a-f0-9]{18}',str(did or ''))
        or not re.fullmatch(r'[a-f0-9]{64}',str(archive or ''))
        or not re.fullmatch(r'[a-f0-9]{64}',str(expected or ''))):
        return None
    try:
        path=secure(job_dir(did),'trial.json')
        with path.open('rb') as f:raw=f.read(1_000_001)
        if len(raw)>1_000_000 or hashlib.sha256(raw).hexdigest()!=expected:
            return None
        trial=json.loads(raw)
        if (not isinstance(trial,dict) or trial.get('runId')!=did or trial.get('repo')!=doc.get('repo')
            or trial.get('revision')!=doc.get('revision')):
            return None
        from tools.preview_contract import observed_previews
        return observed_previews(trial,archive)
    except (OSError,ValueError,TypeError):
        return None


def history():
    rows=[];projected=0
    for f in sorted(reports_root().glob('diag-*.json'),key=lambda p:p.stat().st_mtime_ns,reverse=True)[:220]:
        if not re.fullmatch(r'diag-[0-9a-f]{18}\.json',f.name):continue
        try:
            d=read(secure(reports_root(),f.name),100000)
            if d.get('id')==f.stem:
                overview=d.get('understanding') or {};briefCard={k:overview.get(k) for k in ('title','documentedPosition','documentedFriction','documentedAudience','mainStory','runtimeReadiness','confidence')}
                opens=d.get('observedPreviews')
                if opens is None and projected<12 and d.get('sourceClass')=='public-github' and d.get('stage') in ('action','result','capture'):
                    projected+=1
                    opens=observed_from_saved_trial(d)
                rows.append({'projectCard':briefCard,'briefAvailable':secure(reports_root(),f.stem+'-brief.json').is_file(),
                             'observedPreviews':opens,**{k:d.get(k) for k in ('id','repo','revision','sourceBranch','requestedBranch','sourceRefKind','pinTransport','created','updated','stage','status','reason','filmPass','proofCount','archiveSha256','nativeCandidate','stagedCandidate','capturedSteps','singleActionVerified','duration','recovery','sourceClass','parent','firstPass','automaticGapRetries','captureRetries','reusedInitialGate','recoveryMode','selectedEntry','sourceArchiveSha256','authorRelease','workflowMode','automaticRecovery','runtimeEvidence','previewHealth','sourceCoverage')}})
        except (ValueError,OSError):continue
    return sorted(rows,key=lambda x:str(x['created']),reverse=True)[:35]
def can_try_author_release(doc):
    return (isinstance(doc,dict) and doc.get('schema')=='studio/public-github-diagnosis/v1' and
            doc.get('status')=='failed' and doc.get('stage') in ('build','startup') and
            doc.get('sourceClass')=='public-github' and not doc.get('sourceCoverage') and not doc.get('authorRelease') and
            doc.get('recoveryMode')!='author-browser-release' and not doc.get('singleActionVerified') and
            bool(re.fullmatch(r'[0-9a-f]{64}',str(doc.get('archiveSha256') or ''))) and
            bool(re.fullmatch(r'[0-9a-f]{40}',str(doc.get('revision') or ''))))


def _remove_successful_download(doc,owner):
    # This ordinary homepage task owns a private archive. Never retire a shared
    # input, a failure awaiting retry, a staged movie, or an author's fallback.
    rid=doc.get('nativeCandidate')
    if (owner is None or doc.get('status')!='candidate' or doc.get('stage')!='delivery' or
            doc.get('filmPass') is not True or doc.get('sourceClass')!='public-github' or
            not isinstance(rid,str) or not re.fullmatch(r'[0-9a-f]{16}',rid)):
        return False
    try:
        folder=secure(DATA,'reels',rid)
        movie=secure(folder,'film.mp4')
        package=read(secure(folder,'review.json'))
        subset=compact.for_task(doc) if doc.get('sourceCoverage')==compact.COVERAGE else None
        provenance=compact.FILM_PROVENANCE if subset else 'native-github-single-session'
        if (subset and (package.get('compactTree')!=subset or package.get('sourceCoverage')!=compact.COVERAGE)) or (
                not movie.is_file() or package.get('source')!=doc.get('id') or
                package.get('archiveSha256')!=doc.get('archiveSha256') or
                package.get('sha256')!=doc.get('filmSha256') or sha(movie)!=doc.get('filmSha256') or
                package.get('provenance')!=provenance or not package.get('cut',{}).get('nativeDecodedChecks')):
            return False
        return owner.cleanup(archived=True,digest=doc.get('archiveSha256'),archive_name=doc.get('archiveName'))
    except (OSError,ValueError,TypeError,AttributeError):
        return False


def diagnose(url,id,announce,prior=None,selected_entry=None,author_release=False,branch="",film_direction=None,*,temporary_source=False):
    choice=parse_source(url,branch)
    repo,rev=choice.repo,choice.revision
    if prior and (prior.get('repo')!=repo or choice.branch):
        raise GateError('input','retry_must_keep_the_original_source')
    if prior and prior.get('revision') is None and refs.valid_branch(prior.get('requestedBranch')):
        name=prior['requestedBranch']
        kind='tree-branch' if prior.get('sourceRefKind')=='tree-branch' else 'branch'
        choice=refs.Selection(repo,branch=name,kind=kind)
    if not re.fullmatch('diag-[0-9a-f]{18}',id):raise ValueError('Invalid diagnostic ID')
    owner=None
    if temporary_source is True and prior is None and not selected_entry and not author_release and os.name=='nt':
        from tools.owned_source_zip import OwnedSourceZip
        owner=OwnedSourceZip(id)
    doc=dict(schema='studio/public-github-diagnosis/v1',id=id,repo=repo,revision=rev,created=utc(),status='working',stage='pin',filmPass=False,reason='',proofCount=0)
    doc['sourceRefKind']=choice.kind
    from backend.film_direction import validated
    try:
        direction=validated(film_direction)
        if prior is not None:
            previous_direction=validated(prior.get('filmDirection'))
            if direction is not None and direction!=previous_direction:
                raise ValueError('retry_must_keep_film_direction')
            direction=previous_direction
    except ValueError as exc:
        raise GateError('input',str(exc)) from None
    if direction is not None:doc['filmDirection']=direction
    if choice.branch:doc['requestedBranch']=choice.branch
    def update(stage,status='working',reason='',**extra):
        now=utc();past=doc.get('stageLog') or []
        if not past or (past[-1]['stage'],past[-1]['status'],past[-1]['reason'])!=(stage,status,reason):doc['stageLog']=(past+[dict(at=now,stage=stage,status=status,reason=reason)])[-45:]
        doc.update(stage=stage,status=status,reason=reason,updated=now,**extra);record(doc);announce(dict(doc))
    # A new HTTP job is not necessarily this product's first encounter with a repository.
    # Qualification is an independent frozen and preregistered ledger, never this flag.
    seen=None;checked=0
    for candidate in reports_root().glob('diag-*.json'):
        if not re.fullmatch(r'diag-[0-9a-f]{18}\.json',candidate.name):continue
        checked+=1
        if checked>600:break
        try:previous=read(secure(reports_root(),candidate.name),120000)
        except (OSError,ValueError):continue
        prior_public=(previous.get('sourceClass')=='public-github' or
                      previous.get('sourceClass') is None and previous.get('sourceRefKind') in ('default','branch','tree-branch','commit'))
        if prior_public and str(previous.get('repo','')).casefold()==repo.casefold():
            seen=previous.get('id');break
    doc.update(firstPass=not(prior or seen or checked>600),blindQualification='separate_preregistered_ledger_only',runClass='known_repository_new_execution' if seen or prior else 'new_to_local_history' if checked<=600 else 'local_history_incomplete')
    if seen:doc['priorLocalRun']=seen
    if prior:doc.update(parent=prior.get('id'),firstPass=False)
    if selected_entry:
        if not prior or prior.get('sourceClass')!='public-github' or prior.get('sourceCoverage') or prior.get('recoveryMode')=='author-browser-release' or not prior.get('archiveSha256'):raise GateError('input','entry_override_requires_fixed_public_snapshot')
        doc.update(recoveryMode='operator-selected-entry',selectedEntry=selected_entry,firstPass=False,runClass='operator-selected-entry')
    if author_release:
        if selected_entry or not can_try_author_release(prior):
            raise GateError('input','author_release_requires_an_original_fixed_startup_failure')
        doc.update(recoveryMode='author-browser-release',firstPass=False,runClass='author-browser-release')
    if author_release:doc['sourceClass']='public-github'
    def wrap():
        # A child attempt can run an explicitly published exact-commit
        # browser artifact. Edited or resumed recordings never request one.
        try_author=(not author_release and not selected_entry and can_try_author_release(doc) and
                    doc.get('reason') not in ('edge_sandbox_unavailable','offline_trial_timeout'))
        def alternative():
            child='diag-'+secrets.token_hex(9)
            return diagnose('https://github.com/'+repo+'/commit/'+rev,child,lambda _:None,
                            prior=doc,author_release=True)
        return finalize_failure(doc,None if author_release else source_archive,announce,
                                author=alternative if try_author else None)
    source_archive=None
    subset=None
    stage='pin'
    try:
        if prior and prior.get('repo')==repo and prior.get('revision') is not None:
            fixed=prior['revision']
            if not isinstance(fixed,str) or not re.fullmatch(r'[0-9a-f]{40}',fixed) or (rev is not None and rev!=fixed):
                raise GateError('input','pinned_retry_revision_is_invalid')
            rev=fixed
            doc['revision']=fixed
            if prior.get('sourceRefKind') in ('default','branch','tree-branch','commit'):
                doc['sourceRefKind']=prior['sourceRefKind']
            else:doc['sourceRefKind']='commit'
            if prior.get('pinTransport') in ('github-rest-api','github-anonymous-git-ref','github-anonymous-git-ref-v2'):doc['pinTransport']=prior['pinTransport']
            for key in ('sourceBranch','requestedBranch'):
                if refs.valid_branch(prior.get(key)):doc[key]=prior[key]
        update(stage)
        if prior and prior.get('repo')==repo and prior.get('revision') and prior.get('archiveSha256'):
            rev=prior['revision'];h=prior['archiveSha256'];zurl=prior.get('officialSource','')
            name=prior.get('archiveName') or h+'.zip'
            if not re.fullmatch(r'[a-zA-Z0-9_-]{1,90}\.zip',name):raise GateError('input','invalid_cached_source_reference')
            archive=archive_path(name)
            if not archive.is_file() or sha(archive)!=h:raise GateError('input','cached_snapshot_identity_mismatch')
            if prior.get('sourceCoverage'):
                try:subset=compact.for_task(prior,archive)
                except compact.Refused as exc:raise GateError('input',str(exc)) from None
                doc['snapshotAcquisition']=prior.get('snapshotAcquisition')
                doc['browserSubsetAcquisition']={**(prior.get('browserSubsetAcquisition') or {}),'snapshotIsTaskOwned':False}
            n=archive.stat().st_size;update('download',revision=rev,reusedSnapshotFrom=prior['id'])
        else:
            def attempt(stage,fn):
                for n in range(2):
                    try:return fn()
                    except (error.URLError,TimeoutError) as exc:
                        if isinstance(exc,error.HTTPError) and exc.code not in (500,502,503,504):raise
                        if n:raise
                        update(stage,reason='retrying_transient_official_connection',acquisitionRetries=1);time.sleep(.65)
            if not rev:
                pinned=attempt('pin',lambda:pin_selection(choice))
                rev=pinned.revision
                if pinned.branch:doc['sourceBranch']=pinned.branch
                doc['pinTransport']=pinned.reference_transport or 'github-rest-api'
            stage='download';update(stage,revision=rev,sourceClass='public-github',
                                    officialSource='https://codeload.github.com/'+repo+'/zip/'+rev)
            acquisition={}
            try:
                opts={'acquisition':acquisition}
                if owner is not None:opts['owner']=owner
                archive,h,n,zurl=download(repo,rev,**opts)
            except GateError as exc:
                if (author_release or selected_entry or exc.stage!='download' or
                    exc.reason!='archive_exceeds_12_mib_budget' or acquisition.get('terminal')!=exc.reason):
                    raise
                doc['snapshotAcquisition']=acquisition
                update(stage,reason='checking_same_version_browser_files')
                try:
                    archive,h,n,subset=download_browser_subset(repo,rev,owner=owner)
                except GateError as failed_subset:
                    doc['browserSubsetAcquisition']={'status':'unavailable','reason':failed_subset.reason}
                    raise exc from None
                zurl=subset['commitMetadata']
                doc['browserSubsetAcquisition']={'status':'verified_browser_subset',
                    'snapshotIsTaskOwned':owner is not None,'archiveBytes':n}
            finally:
                if acquisition:doc['snapshotAcquisition']=acquisition
        source_archive=archive
        lineage=None
        if author_release:
            if zurl!='https://codeload.github.com/'+repo+'/zip/'+rev:
                raise GateError('release','author_release_requires_exact_public_source')
            stage='release';update(stage,sourceClass='public-github',sourceArchiveSha256=h,officialSource=zurl,
                                   reason='checking_exact_author_release')
            from backend import release_preview
            try:archive,h,lineage=release_preview.acquire(repo,rev)
            except release_preview.P.Refuse as exc:raise GateError('release',exc.code) from None
            n=archive.stat().st_size
        coverage={'sourceCoverage':compact.COVERAGE,'compactTree':subset} if subset else {}
        stage='research';update(stage,archiveSha256=h,archiveName=archive.name,archiveBytes=n,officialSource=zurl,
            sourceClass='public-github' if subset or zurl=='https://codeload.github.com/'+repo+'/zip/'+rev else 'synthetic-local-fixture',**coverage)
        if lineage:doc['authorRelease']=lineage
        from backend.product_brief import brief
        overview=brief(source_archive,repo,rev)
        from backend.repo_shape import inspect as inspect_shape
        overview['runtimeReadiness']=inspect_shape(source_archive,repo,rev)
        if doc.get('sourceClass')=='public-github' and not (lineage or subset):
            from backend.runtime_evidence import inspect_snapshot
            doc['runtimeEvidence']=inspect_snapshot(source_archive,repo=repo,revision=rev,archive_sha256=h)
        if lineage:
            overview['runtimeReadiness'].update(runtimeArtifact='exact-commit-author-browser-release',sourceBuildReproduced=False)
        if subset:
            overview['runtimeReadiness'].update(runtimeArtifact=compact.COVERAGE,fullRepositoryArchive=False,
                                                sourceBuildReproduced=False)
        save(secure(reports_root(),id+'-brief.json'),overview)
        prep=None
        if not (lineage or subset) and doc.get("sourceClass")=="public-github" and (
            "react" in overview["runtimeReadiness"].get("declaredFrontend",[]) or overview["runtimeReadiness"].get("hasEligibleNpmLock") or
            overview["runtimeReadiness"].get("possiblePinnedClassicCdn") or
            overview["runtimeReadiness"].get("possibleReviewedBrowserVendor") or
            overview["runtimeReadiness"].get("possibleExactVue2")) and archive.suffix==".zip":
            stage='build';update(stage,reason='checking_pinned_browser_dependencies',understanding=overview)
            prep=registry_preflight(archive,repo,rev,h,selected_entry)
        stage='startup';update(stage,understanding=overview,researchScope=overview['confidence'],publicBrowserDependencyPreflight=prep)
        cli=secure(ROOT,'tools','offline_trial.py')
        cmd=[sys.executable,'-ISB',str(cli),'--archive',str(archive),'--repo',repo,'--revision',rev,'--archive-sha256',h,'--run-id',id]
        if selected_entry:cmd+=['--entry',selected_entry]
        # The snapshot and all product scripts stay inside the browser worker.
        # Only a static repository name, path and hashes are passed to trusted code.
        proc=subprocess.run(cmd,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=135,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        path=secure(job_dir(id),'trial.json')
        if not path.is_file():raise GateError('startup','offline_trial_did_not_emit_receipt')
        gate=read(path,1000000)
        if gate.get('repo')!=repo or gate.get('revision')!=rev or gate.get('archiveSha256')!=h or gate.get('runId')!=id:raise GateError('result','trial_identity_mismatch')
        if subset and gate.get('browserSubset')!=compact.scope_summary(subset):
            raise GateError('startup','compact_browser_worker_source_not_verified')
        if selected_entry and gate.get('selectedEntry')!=selected_entry:raise GateError('input','reviewed_entry_did_not_reach_browser_worker')
        from tools.preview_contract import selected as select_preview, observed_previews
        naturally_verified=proc.returncode==0 and gate.get('status')=='verified' and gate.get('filmPass') is False
        selected_health=select_preview(gate,h,need_action=naturally_verified)
        ok=bool(naturally_verified and selected_health)
        st='result' if ok else 'startup' if naturally_verified else str(gate.get('failureStage') or 'result')
        inputs=dict(runnerSha256=sha(cli),proofCount=len(gate.get('evidence') or []) if ok else 0,receiptSha256=sha(path),filmPass=False,
            attempts=[{k:g.get(k) for k in ('entry','stage','reason','eligiblePlans')} for g in gate.get('runs',[])[:3]],singleActionVerified=ok,
            previewHealth=selected_health,observedPreviews=observed_previews(gate,h))
        if not ok:
            update(st,'failed','ready_preview_contract_missing' if naturally_verified else str(gate.get('reason',''))[:160],**inputs)
            return wrap()
        update('capture',reason='single_action_verified_need_connected_workflow',**inputs)
        finish_campaign(doc,archive,update)
        if doc.get('status')=='partial' and doc.get('capturedSteps')==1 and doc.get('gapPlansRemaining',0)>0:
            old={k:doc.get(k) for k in ('updated','stage','status','reason')};old['narrativeDir']=narrative_name(doc)
            new='narrative-attempt-'+secrets.token_hex(6)
            update('capture',reason='retrying_only_unverified_linked_result',narrativeDir=new,automaticGapRetries=1,captureRetries=1,reusedInitialGate=True,attemptHistory=[old])
            finish_campaign(doc,archive,update)
    except GateError as exc:update(exc.stage,'failed',exc.reason)
    except error.HTTPError as exc:
        reason='public_repository_not_found_or_private' if exc.code==404 else 'github_rate_or_permission_limit' if exc.code in (403,429) else 'github_http_'+str(exc.code)
        update(stage,'failed',reason)
    except (error.URLError,TimeoutError):update(stage,'failed','github_unreachable_or_timed_out')
    except subprocess.TimeoutExpired:update('startup','failed','offline_trial_timeout')
    except Exception as exc:update(stage,'failed','local_'+type(exc).__name__)
    if doc['status'] not in ('candidate','author_candidate','fixture_candidate','fixture_capture_only','staged'):return wrap()
    if _remove_successful_download(doc,owner):
        # Cleanup must never downgrade an already archived, playable film.
        doc['sourceCleanup']='removed-owned-source-after-delivery'
        try:record(doc);announce(dict(doc))
        except (OSError,ValueError):pass
    return doc

def registry_preflight(archive,repo,rev,sha256,selected=None):
    cli=secure(ROOT,'tools','registry_prepare.py')
    argv=[sys.executable,'-ISB',str(cli),'--archive',str(archive),'--repo',repo,'--revision',rev,'--archive-sha',sha256]
    if selected:argv+=['--entry',selected]
    try:
        p=subprocess.run(argv,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=46,check=False)
        if p.returncode or len(p.stdout)>250000:raise ValueError('invalid_registry_preflight')
        data=json.loads(p.stdout)
        if not isinstance(data,dict) or data.get('mode')!='locked-browser-dependency-preflight':raise ValueError('invalid_registry_receipt')
        return data
    except (OSError,subprocess.SubprocessError,ValueError):
        return {'mode':'locked-browser-dependency-preflight','status':'blocked','reason':'bounded_dependency_preflight_not_completed'}

def recovery(doc):
    stage=doc.get('stage','input')
    options={
      'pin':('无法锁定公开提交。','可换为这个仓库的公开 40 位提交链接，或网络恢复后重试。'),
      'download':('还缺可核验的固定归档。','恢复公开 GitHub 连接或释放副本剩余空间后重试；不会运行外部安装脚本。'),
      'build':('当前条件下未能准备可运行的应用入口。','保留固定提交和预检记录。固定公开归档可用时，系统自动核查发布包和授权素材。'),
      'startup':('应用没有在隔离浏览器正常呈现。','保留固定版本。固定公开归档可用时，系统自动核查发布包和授权素材。'),
      'action':('未核验到可安全操作的核心控件。','记录已打开的页面和尝试；自动检查可用的授权素材。'),
      'result':('还缺能与点击或输入对应并可复验的业务结果。','保留本次已有证据；系统检查可复用镜头和授权素材。'),
      'capture':('现有录制缺少所需的连续业务状态或真实动作帧。','保留已经核验的步骤，只补还缺的镜头，不从头录制。'),
      'screening':('编码后的原生结果区域未完全通过清晰度/像素复核。','保留已完成的研究和原生镜头；只需重新审片或补妥问题镜头。'),
      'edit':('剪辑或编码未完成。','保留全部验证素材；纠正资源限制后单独恢复后段。'),
      'delivery':('成片已制作，但发布到副本目录未完成。','核对副本磁盘空间后重试；不重新获取源仓库。')}
    missing,action=options.get(stage,('证据暂不完整。','检查本地判定记录，修复阻塞后继续。'))
    if stage in ('capture','result') and doc.get('capturedSteps')==1 and doc.get('singleActionVerified') and doc.get('workflowMode')!='one-complete-result':
        missing='已保留第一段真实动作；还缺同一产品对象的第二个可复验状态，不把现有一镜当作整片。'
        action='在同一任务补拍时复用归档与首个已验证动作，并保留上一轮录像。可补充本地录屏参与人工核对。'
    if stage=='pin' and doc.get('reason') in ('public_branch_not_found','public_tree_branch_not_found','tree_branch_ambiguous_or_subpath'):
        missing='未能锁定指定的公开分支，尚未下载或启动产品。'
        action='确认分支名，建议使用仓库首页链接加分支名，或直接贴完整提交链接后重新提交。不会自动改用默认分支。'
    if stage=='download' and not doc.get('archiveSha256') and re.fullmatch(r'[0-9a-f]{40}',str(doc.get('revision') or '')):
        missing='提交已固定，尚未收到完整快照。没有启动或运行应用。'
        action='恢复会重新获取同一提交，不换到最新分支，也不会续用不完整文件。'
    if stage=='release':
        missing='未找到或无法核验同一提交的作者浏览器发布包。'
        action='保留原源码记录；系统继续核查可明确授权的同提交素材。不会执行仓库安装脚本。'
    if doc.get('automaticRecovery'):
        action='已保留同一提交和已有证据。查看此任务下的自动兜底结果、素材来源以及未通过阶段。'
    doc['recovery']={'missing':missing,'action':action,'reusePinnedSnapshot':bool(doc.get('archiveSha256')),'retainPriorEvidence':True,'supplementIsUserSource':True}
def finalize_failure(doc,archive,announce,*,author=None):
    """Keep the primary blocked outcome and attach independently proven fallback."""
    recovery(doc);record(doc);announce(dict(doc))
    from backend.automatic_recovery import eligible,run,run_selected,run_source_only
    def recovered(progress):
        doc['automaticRecovery']=progress
        doc['updated']=utc()
        recovery(doc);record(doc);announce(dict(doc))
    if doc.get('sourceCoverage')==compact.COVERAGE:
        run_selected(doc,report=recovered)
    elif archive is None:
        if run_selected(doc,report=recovered) is None:
            run_source_only(doc,report=recovered)
    elif eligible(doc):
        run(doc,archive,report=recovered,author=author)
    return doc

def narrative_name(doc):
    name=doc.get('narrativeDir') or 'narrative'
    if not isinstance(name,str) or not re.fullmatch(r'narrative(?:-attempt-[0-9a-f]{12})?',name):raise GateError('input','invalid_capture_reference')
    return name

def finish_campaign(doc,archive,update):
    did=doc['id'];name=narrative_name(doc);nar=secure(job_dir(did),name,'narrative.json')
    if not nar.is_file():
        tool=secure(ROOT,'tools','narrative_capture.py')
        if not tool.exists():raise GateError('capture','narrative_camera_unavailable')
        try:
            subprocess.run([sys.executable,'-ISB',str(tool),'--diagnosis-id',did,'--archive',str(archive),'--capture-name',name],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=180,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except subprocess.TimeoutExpired:
            raise GateError('capture','narrative_camera_timeout') from None
        except OSError:
            raise GateError('capture','narrative_camera_not_started') from None
    if not nar.is_file():raise GateError('capture','narrative_camera_did_not_emit_receipt')
    proof=read(nar,1000000)
    if proof.get('status')!='verified':
        stage=proof.get('failureStage') or 'capture'
        update(stage,'partial' if proof.get('steps') else 'failed',proof.get('reason') or 'continuous_proof_missing',capturedSteps=len(proof.get('steps',[])),narrativeStatus=proof.get('status'),gapPlansRemaining=min(5,int(proof.get('safeUntriedFollowups',0))),filmPass=False)
        return
    single=bool(proof.get('validation',{}).get('singleCompleteWorkflow') is True and
                proof.get('reason')=='single_complete_replay_verified_workflow' and len(proof.get('steps',[]))==1)
    update('director',reason='continuous_raw_proof_verified',capturedSteps=len(proof.get('steps',[])),narrativeSha256=sha(nar),
           workflowMode='one-complete-result' if single else 'two-linked-results')
    update('edit',reason='cut_recorded_actions_and_results')
    env={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'}
    try:
        proc=subprocess.run([sys.executable,'-B','-S','-m','backend.product_campaign',did],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.TimeoutExpired:
        raise GateError('edit','native_render_worker_timeout') from None
    except OSError:
        raise GateError('edit','native_render_worker_not_started') from None
    try:result=json.loads(proc.stdout.decode('utf8','replace').splitlines()[-1])
    except (ValueError,IndexError):raise GateError('edit','native_render_worker_returned_no_report') from None
    if proc.returncode:
        wait=result.get('stagedId')
        if re.fullmatch('[0-9a-f]{16}',str(wait or '')):
            from backend.staged_media import asset
            try:media=read(asset(wait,'review.json'));okay=media.get('source')==did and media.get('archiveSha256')==doc.get('archiveSha256')
            except (OSError,ValueError,KeyError):okay=False
            if okay:
                update('delivery','staged','temporary_master_verified_not_archived',stagedCandidate=wait,filmPass=False,commercialApproved=False);return
        raise GateError(result.get('stage','edit'),str(result.get('error','native_render_failed'))[:180])
    rid=result.get('id')
    if not isinstance(rid,str) or not re.fullmatch('[0-9a-f]{16}',rid):raise GateError('delivery','invalid_media_receipt_id')
    qa_d=(doc.get('sourceClass')=='synthetic-local-fixture')
    package=read(secure(job_dir(did),'qa-screening',rid,'review.json')) if qa_d else read(secure(DATA,'reels',rid,'review.json'))
    operator=doc.get('recoveryMode')=='operator-selected-entry'
    author=doc.get('recoveryMode')=='author-browser-release'
    subset=compact.for_task(doc) if doc.get('sourceCoverage')==compact.COVERAGE else None
    provenance=('author-browser-release' if author else 'operator-selected-entry' if operator else
        compact.FILM_PROVENANCE if subset else 'native-github-single-session' if doc.get('sourceClass')=='public-github'
        else 'synthetic-local-regression')
    if package.get('source')!=did or package.get('archiveSha256')!=doc.get('archiveSha256') or package.get('provenance')!=provenance or not package.get('cut',{}).get('nativeDecodedChecks'):raise GateError('screening','output_not_bound_to_this_github_run')
    if author and (package.get('authorRelease')!=doc.get('authorRelease') or
                   package.get('sourceArchiveSha256')!=doc.get('sourceArchiveSha256') or
                   package.get('sourceBuildReproduced') is not False or package.get('automaticFirstPass') is not False):
        raise GateError('screening','author_release_lineage_not_preserved')
    if subset and (package.get('compactTree')!=subset or package.get('sourceCoverage')!=compact.COVERAGE or
                   package.get('sourceBuildReproduced') is not False or package.get('automaticFirstPass') is not False):
        raise GateError('screening','compact_browser_source_lineage_not_preserved')
    if operator and (package.get('selectedEntry')!=doc.get('selectedEntry') or package.get('automaticFirstPass') is not False):raise GateError('screening','chosen_entry_lineage_not_preserved')
    update('screening',reason='encoded_frames_matched_native_result_and_tracks_verified',nativeDecodedCount=len(package['cut']['nativeDecodedChecks']))
    if qa_d:
        update('delivery','fixture_candidate','synthetic_film_verified_on_working_volume',filmPass=False,commercialApproved=False,fixtureCandidate=rid,duration=result['duration'],filmSha256=result['sha256'],nativeDecodedCount=len(package['cut']['nativeDecodedChecks']),understanding=package['research']);return
    if author:
        update('delivery','author_candidate','verified_author_release_candidate_not_a_source_build',filmPass=False,
               commercialApproved=False,nativeCandidate=rid,duration=result['duration'],filmSha256=result['sha256'],
               nativeDecodedCount=len(package['cut']['nativeDecodedChecks']),understanding=package['research'])
        return
    update('delivery','candidate', 'native_candidate_passed_technical_checks',filmPass=True,commercialApproved=False,nativeCandidate=rid,duration=result['duration'],filmSha256=result['sha256'],nativeDecodedCount=len(package['cut']['nativeDecodedChecks']),understanding=package['research'])

def resume(did,announce,*,expected_local_receipt=None):
    if not re.fullmatch('diag-[0-9a-f]{18}',did):raise GateError('input','invalid_job_id')
    if expected_local_receipt is not None:
        from tools.local_public_resume import Rejected, open_plan
        try:local_plan,doc=open_plan(did,expected_digest=expected_local_receipt,validate_media=True)
        except Rejected as exc:raise GateError('input',exc.code) from None
    else:
        local_plan=None
        doc=read(secure(reports_root(),did+'.json'))
    if doc.get('status') in ('candidate','author_candidate'):return doc
    capture_repeat=doc.get('stage') in ('capture','result','action','startup') and doc.get('singleActionVerified') and doc.get('runnerSha256')==sha(secure(ROOT,'tools','offline_trial.py'))
    keep_gate=(capture_repeat or doc.get('stage') in ('director','edit','screening','delivery')) and doc.get('singleActionVerified') and doc.get('archiveSha256') and not is_separate(job_dir(did))
    if local_plan is not None and bool(keep_gate)!=(local_plan.mode in ('reuse-evidence-finish','reuse-evidence-capture')):
        raise GateError('input','local_resume_evidence_route_changed')
    if keep_gate:
        name=doc.get('archiveName') or doc['archiveSha256']+'.zip'
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,90}\.zip',name):raise GateError('input','invalid_cached_source_reference')
        archive=archive_path(name)
        if sha(archive)!=doc['archiveSha256']:raise GateError('input','cached_snapshot_identity_mismatch')
        old={k:doc.get(k) for k in ('updated','stage','status','reason')}
        old['narrativeDir']=narrative_name(doc)
        if isinstance(doc.get('automaticRecovery'),dict):
            old['fallbackStatus']={k:doc['automaticRecovery'][k].get('status')
                for k in ('partialAction','editorial') if isinstance(doc['automaticRecovery'].get(k),dict)}
        doc.pop('automaticRecovery',None)
        if capture_repeat:
            if int(doc.get('captureRetries',0))>=2:raise GateError('capture','two_bounded_gap_retries_exhausted_please_supply_missing_shot')
            doc['narrativeDir']='narrative-attempt-'+secrets.token_hex(6);doc['captureRetries']=int(doc.get('captureRetries',0))+1
            doc['reusedInitialGate']=True
        doc['attemptHistory']=(doc.get('attemptHistory',[])+[old])[-10:];doc['firstPass']=False
        def update(stage,status='working',reason='',**kw):
            doc.update(stage=stage,status=status,reason=reason,updated=utc(),**kw);record(doc);announce(dict(doc))
        try:finish_campaign(doc,archive,update)
        except (GateError,ValueError,OSError,subprocess.TimeoutExpired) as exc:
            update(getattr(exc,'stage','edit'),'failed',getattr(exc,'reason','local_resume_failed'))
        if doc.get('status') not in ('candidate','author_candidate'):
            return finalize_failure(doc,archive,announce)
        return doc
    if doc.get('recoveryMode')=='author-browser-release':
        raise GateError('release','restart_from_the_parent_source_receipt')
    child='diag-'+secrets.token_hex(9)
    # Preserve old observations verbatim. A retry after the evidence gate is a
    # new, linked attempt on the same immutable ZIP, not another "first run".
    return diagnose(doc['repo'],child,announce,prior=doc,selected_entry=doc.get('selectedEntry') if doc.get('recoveryMode')=='operator-selected-entry' else None)
