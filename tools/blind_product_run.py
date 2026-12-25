"""Run the frozen product's actual HTTP entry point once. Preserve failed trials too."""
import argparse,hashlib,json,os,re,sys,time
from pathlib import Path
from urllib import request,error
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from backend.core import DATA,BRANCH_ID,utc
from backend.github_trial import parse_input,parse_source
from backend.evidence_reel import read,secure,sha
from frozen_product import load_or_create
BASE='http://127.0.0.1:44328'
def get(path):
    with request.urlopen(BASE+path,timeout=10) as f:return json.load(f)
def legacy_main():
    p=argparse.ArgumentParser();p.add_argument('--freeze',required=True);p.add_argument('--slot',required=True,choices=['a','b','c','d','p','x','y']);p.add_argument('--url',required=True)
    a=p.parse_args();repo,rev=parse_input(a.url)
    if not rev:raise ValueError('Blind source must have a full pinned commit URL')
    frozen=load_or_create(a.freeze,True);root=secure(DATA,'acceptance');out=secure(root,'blind-'+a.freeze+'-'+a.slot+'.json')
    if out.exists():raise ValueError('Refusing to overwrite a previous blind attempt')
    matched=[]
    for regfile in root.glob('*-preregistration.json'):
        if not re.fullmatch(r'(?:blind|regression|independent|positive)-[a-z0-9-]{2,24}-preregistration\.json',regfile.name):continue
        reg=read(secure(root,regfile.name),90000)
        if reg.get('freeze')!=a.freeze or (reg.get('fingerprint') or reg.get('productSha256'))!=frozen['fingerprint']:continue
        if any(c.get('slot')==a.slot and c.get('repo')==repo and c.get('revision')==rev for c in reg.get('cases',[])):matched.append(regfile.name)
    if len(matched)!=1:raise ValueError('Exactly one immutable pre-registration must identify this source, slot and freeze')
    assert get('/api/status')['instance']==BRANCH_ID
    with request.urlopen(BASE+'/',timeout=5) as page:token=re.search('name="session" content="([0-9a-f]+)"',page.read().decode())[1]
    start=utc()
    with request.urlopen(request.Request(BASE+'/api/diagnosis',data=json.dumps({'url':a.url}).encode(),headers={'x-session':token,'content-type':'application/json'}),timeout=10) as resp:did=json.load(resp)['id']
    entry=dict(schema='studio-blind-run/1',slot=a.slot,freeze=frozen['fingerprint'],repo=repo,revision=rev,id=did,started=start,stages=[],status='running',commercialApproved=False,preregistration=matched[0])
    with out.open('x',encoding='utf8') as f:json.dump(entry,f,indent=2)
    # Keep first-run identity even if the workstation is interrupted.
    def save():
        pending=out.with_suffix('.new');pending.write_text(json.dumps(entry,indent=2,ensure_ascii=False),encoding='utf8');pending.replace(out)
    end=time.monotonic()+1000
    while time.monotonic()<end:
        try:doc=get('/diagnosis/'+did+'/receipt.json')
        except error.HTTPError:time.sleep(.7);continue
        stage=doc.get('stage')
        if stage and (not entry['stages'] or entry['stages'][-1]!=stage):entry['stages'].append(stage);save()
        if doc.get('status') not in ('working','running'):break
        time.sleep(1)
    else:raise TimeoutError('Product deadline passed; first attempt receipt remains intact.')
    if doc.get('repo')!=repo or doc.get('revision')!=rev:raise ValueError('Receipt provenance mismatch')
    load_or_create(a.freeze,True)
    entry.update(finished=utc(),status=doc['status'],failureStage=None if doc.get('status')=='candidate' else doc.get('stage'),reason=doc.get('reason'),archiveSha256=doc.get('archiveSha256'),source=doc.get('sourceClass'),singleActionVerified=bool(doc.get('singleActionVerified')),capturedSteps=doc.get('capturedSteps',0),nativeCandidate=doc.get('nativeCandidate'),fullPass=False)
    if doc.get('status')=='candidate':
        rid=doc.get('nativeCandidate')
        if not re.fullmatch('[0-9a-f]{16}',rid or ''):raise ValueError('Missing film ID')
        meta=get('/review-media/'+rid+'/review.json')
        assert meta.get('provenance')=='native-github-single-session' and meta.get('source')==did and meta.get('revision')==rev and meta.get('archiveSha256')==doc.get('archiveSha256')
        assert meta.get('technicalCandidate') and meta.get('automaticFirstPass') is True and not meta.get('operatorSupplement') and not meta.get('releaseApproved') and len(meta['cut']['nativeDecodedChecks'])>=4
        with request.urlopen(BASE+'/review-media/'+rid+'/film.mp4?download=1',timeout=30) as video:actual=hashlib.file_digest(video,'sha256').hexdigest()
        if actual!=meta['sha256']:raise ValueError('Download checksum mismatch')
        entry.update(fullPass=True,outputSha256=actual,duration=meta['duration'],nativeChecks=len(meta['cut']['nativeDecodedChecks']))
    save();print(json.dumps(entry,ensure_ascii=True),flush=True)


HOME_SLOTS = tuple(f'{n:02}' for n in range(1, 11))
ROOT_LINK = re.compile(r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?')
TASK_ID = re.compile(r'diag-[0-9a-f]{18}')
HEX64 = re.compile(r'[0-9a-f]{64}')
HEX40 = re.compile(r'[0-9a-f]{40}')


class HomeBlocked(ValueError):
    pass


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def home_base(raw):
    if not isinstance(raw, str) or not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{4,5}', raw):
        raise HomeBlocked('new_workbench_must_be_loopback')
    port = int(raw.rsplit(':',1)[1])
    if port in (4328, 44328) or port is None or not 1024 <= port <= 65535:
        raise HomeBlocked('new_workbench_must_use_an_independent_port')
    return raw


def root_link(url):
    if not isinstance(url, str) or not ROOT_LINK.fullmatch(url):
        raise HomeBlocked('a_plain_public_github_repository_link_is_required')
    selected = parse_source(url)
    if selected.kind != 'default' or selected.branch or selected.revision:
        raise HomeBlocked('a_plain_public_github_repository_link_is_required')
    return selected.repo


def registered_home(root, freeze, slot, repo):
    matched = []
    for path in root.glob('*-preregistration.json'):
        if not re.fullmatch(r'blind-[a-z0-9-]{2,24}-preregistration\.json', path.name):
            continue
        doc = read(secure(root,path.name), 90000)
        if doc.get('freeze') != freeze['tag'] or (doc.get('fingerprint') or doc.get('productSha256')) != freeze['fingerprint']:
            continue
        cases = doc.get('cases')
        if not isinstance(cases,list) or len(cases) != len(HOME_SLOTS):
            continue
        if not all(isinstance(c,dict) and c.get('sourceRefKind')=='default'
                   and not c.get('revision') and not c.get('branch')
                   and isinstance(c.get('repo'),str) for c in cases):
            continue
        if ({c.get('slot') for c in cases} != set(HOME_SLOTS)
                or len({c['repo'].casefold() for c in cases}) != len(HOME_SLOTS)):
            continue
        if all(root_link('https://github.com/'+c['repo']).casefold()==c['repo'].casefold() for c in cases):
            if any(c['slot']==slot and c['repo'].casefold()==repo.casefold() for c in cases):
                matched.append(path.name)
    if len(matched) != 1:
        raise HomeBlocked('exactly_one_frozen_ten_repository_registration_required')
    return matched[0]


class _HomeHTTP:
    def __init__(self, base):
        self.base = home_base(base)
        self.opener = request.build_opener(request.ProxyHandler({}), _NoRedirect())

    def json(self, relative):
        with self.opener.open(self.base+relative, timeout=8) as source:
            data = source.read(1024*1024+1)
        if len(data)>1024*1024:
            raise HomeBlocked('workbench_receipt_above_limit')
        value=json.loads(data)
        if not isinstance(value,dict):
            raise HomeBlocked('invalid_workbench_receipt')
        return value

    def video_hash(self, rid):
        with self.opener.open(self.base+'/review-media/'+rid+'/film.mp4?download=1',timeout=15) as source:
            deadline=time.monotonic()+50
            total=0
            digest=hashlib.sha256()
            while True:
                chunk=source.read(256*1024)
                if not chunk:
                    break
                total+=len(chunk)
                if total>256*1024**2 or time.monotonic()>deadline:
                    raise HomeBlocked('archived_video_download_above_limits')
                digest.update(chunk)
            if not total:
                raise HomeBlocked('archived_video_is_empty')
            return digest.hexdigest()


def build_identity(info, freeze, instance):
    iid=info.get('launchBuildId')
    if (info.get('instance')!=instance or info.get('productFingerprint')!=freeze['fingerprint']
            or not isinstance(iid,str) or not re.fullmatch(r'[0-9a-f]{24,64}',iid)
            or type(info.get('busy')) is not bool):
        raise HomeBlocked('independent_workbench_fingerprint_unverified')
    return iid


def click_home_once(base, url, before_click):
    """Exercise the actual product front door; no second POST after ambiguity."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True,chromium_sandbox=True)
        try:
            context=browser.new_context(accept_downloads=False, permissions=[], service_workers='block',
                                        viewport={'width':1280,'height':900})
            try:
                def local_only(route):
                    req=route.request
                    if not req.url.startswith(base+'/'):
                        route.abort()
                        return
                    if req.method=='GET':
                        route.continue_()
                        return
                    if req.url==base+'/api/launch' and req.method=='POST':
                        try:
                            allowed=req.post_data_json=={'url':url} and not issued[0]
                        except (TypeError,ValueError):
                            allowed=False
                        if allowed:
                            issued[0]=True
                            route.continue_()
                            return
                    route.abort()
                issued=[False]
                context.route('**/*',local_only)
                page=context.new_page()
                page.goto(base+'/',wait_until='domcontentloaded',timeout=15000)
                if page.url!=base+'/':
                    raise HomeBlocked('new_home_did_not_stay_on_its_origin')
                form=page.locator('#launch-form')
                field=form.locator('#launch-url')
                start=form.locator('#launch-start')
                if not field.is_visible() or not start.is_visible() or not start.is_enabled():
                    raise HomeBlocked('new_home_form_or_start_button_unavailable')
                if form.locator('#launch-prompt').input_value(timeout=2000):
                    raise HomeBlocked('unexpected_prompt_on_fresh_home')
                field.fill(url,timeout=3000)
                before_click()  # Durably reserve the one allowed click before dispatch.
                with page.expect_response(lambda r:r.url==base+'/api/launch' and r.request.method=='POST',
                                          timeout=15000) as event:
                    start.click(timeout=5000)
                response=event.value
                if response.status in (400,409):
                    raise HomeBlocked('new_home_busy_rejection' if response.status==409 else 'new_home_rejected_link')
                if response.status!=202:
                    raise RuntimeError('acceptance_response_unconfirmed')
                did=response.json().get('id')
                if not isinstance(did,str) or not TASK_ID.fullmatch(did):
                    raise RuntimeError('acceptance_response_unconfirmed')
                return did
            finally:
                context.close()
        finally:
            browser.close()


def _technical(http, doc, did):
    if doc.get('status')!='candidate':
        return None
    rid=doc.get('nativeCandidate')
    if not isinstance(rid,str) or not re.fullmatch(r'[0-9a-f]{16}',rid):
        raise HomeBlocked('archived_film_id_missing')
    meta=http.json('/review-media/'+rid+'/review.json')
    cut=meta.get('cut')
    checks=cut.get('nativeDecodedChecks') if isinstance(cut,dict) else None
    if not (doc.get('sourceClass')=='public-github' and doc.get('singleActionVerified') is True
            and doc.get('filmPass') is True and isinstance(doc.get('archiveSha256'),str)
            and HEX64.fullmatch(doc['archiveSha256'])
            and meta.get('provenance')=='native-github-single-session' and meta.get('source')==did
            and meta.get('revision')==doc['revision'] and meta.get('archiveSha256')==doc['archiveSha256']
            and meta.get('technicalCandidate') is True and meta.get('automaticFirstPass') is True
            and not meta.get('operatorSupplement') and not meta.get('releaseApproved')
            and isinstance(checks,list) and len(checks)>=4):
        raise HomeBlocked('archived_film_missing_independent_native_evidence')
    actual=http.video_hash(rid)
    if actual!=meta.get('sha256') or actual!=doc.get('filmSha256'):
        raise HomeBlocked('archived_film_bytes_mismatch')
    return dict(outputSha256=actual,duration=meta.get('duration'),nativeChecks=len(checks))


def run_home_once(*, out, registered, freeze, url, repo, slot, http, click, verify,
                  instance=BRANCH_ID, timeout=1000, pause=time.sleep):
    row=dict(schema='studio-blind-run/2',mode='frozen-home',slot=slot,freeze=freeze['fingerprint'],
             repo=repo,url=url,sourceRefKind='default',revision=None,id=None,started=utc(),
             stages=[],status='reserved',technicalPass=False,sampleQuality='not_reviewed',
             fullPass=False,commercialApproved=False,preregistration=registered)
    def write(stream):
        json.dump(row,stream,ensure_ascii=True)
        stream.flush()
        os.fsync(stream.fileno())
    with out.open('x',encoding='utf8') as stream:
        write(stream)
    def save():
        pending=out.with_suffix('.new')
        with pending.open('w',encoding='utf8') as stream:
            write(stream)
        pending.replace(out)
    clicked=False
    def before_click():
        nonlocal clicked
        if clicked:
            raise HomeBlocked('duplicate_submit_refused')
        checked=http.json('/api/launch/build')
        if build_identity(checked,freeze,instance)!=row['launchBuildId']:
            raise HomeBlocked('workbench_restarted_before_submit')
        if checked['busy']:
            raise HomeBlocked('independent_workbench_busy')
        clicked=True
        row.update(status='submission_unknown')
        save()
    try:
        service=http.json('/api/launch/build')
        identity=build_identity(service,freeze,instance)
        row['launchBuildId']=identity
        if service['busy']:
            raise HomeBlocked('independent_workbench_busy')
        did=click(http.base,url,before_click)
        if not clicked or not isinstance(did,str) or not TASK_ID.fullmatch(did):
            raise RuntimeError('acceptance_response_unconfirmed')
        row.update(id=did,status='running')
        save()
        deadline=time.monotonic()+timeout
        terminal_seen=False
        while time.monotonic()<deadline:
            try:
                doc=http.json('/diagnosis/'+did+'/receipt.json')
            except error.HTTPError as exc:
                if exc.code!=404:
                    raise
                pause(.7)
                continue
            if (doc.get('id')!=did or str(doc.get('repo','')).casefold()!=repo.casefold()
                    or doc.get('sourceRefKind')!='default'):
                raise HomeBlocked('product_receipt_does_not_match_reserved_default_link')
            stage=doc.get('stage')
            if isinstance(stage,str) and (not row['stages'] or row['stages'][-1]!=stage):
                row['stages'].append(stage)
                save()
            if doc.get('status') not in ('queued','working','running'):
                terminal_seen=True
                # The receipt can be written before the job releases the home
                # page, for example while trying licensed fallback materials.
                # Finish only at the same boundary the real user can see.
                live=http.json('/api/launch/'+did)
                current=live.get('current') if isinstance(live,dict) else None
                if (not isinstance(current,dict) or current.get('id')!=did or
                        type(live.get('busy')) is not bool):
                    raise HomeBlocked('home_job_status_does_not_match_reserved_case')
                if (not live['busy'] and current.get('status')==doc.get('status') and
                        current.get('stage')==stage and current.get('reason')==doc.get('reason')):
                    break
            pause(1)
        else:
            row.update(status='timed_out',reason='home_job_not_finished_at_deadline' if terminal_seen else 'receipt_kept_after_test_deadline')
            return row
        if build_identity(http.json('/api/launch/build'),freeze,instance)!=identity:
            raise HomeBlocked('workbench_restarted_during_case')
        verify()
        rev=doc.get('revision')
        if rev is not None and (not isinstance(rev,str) or not HEX40.fullmatch(rev)):
            raise HomeBlocked('product_did_not_report_a_valid_pinned_revision')
        row.update(revision=rev,status=doc.get('status') or 'failed',
                   reason=doc.get('reason'),failureStage=None if doc.get('status')=='candidate' else stage,
                   archiveSha256=doc.get('archiveSha256'),nativeCandidate=doc.get('nativeCandidate'))
        if doc.get('status')=='candidate':
            if not rev:
                raise HomeBlocked('candidate_has_no_pinned_revision')
            proof=_technical(http,doc,did)
            if proof:
                row.update(proof,technicalPass=True,sampleQuality='pending_independent_review')
        return row
    except HomeBlocked as exc:
        row.update(status='blocked' if not row['id'] else 'failed',reason=str(exc))
        return row
    except Exception as exc:
        row.update(status='submission_unknown' if clicked and not row['id'] else 'failed',
                   reason=type(exc).__name__)
        return row
    finally:
        row['finished']=utc()
        save()


def home_main():
    p=argparse.ArgumentParser()
    p.add_argument('--home',action='store_true',required=True)
    p.add_argument('--base',required=True)
    p.add_argument('--freeze',required=True)
    p.add_argument('--slot',required=True,choices=HOME_SLOTS)
    p.add_argument('--url',required=True)
    a=p.parse_args()
    repo=root_link(a.url)
    http=_HomeHTTP(a.base)
    frozen=load_or_create(a.freeze,True)
    root=secure(DATA,'acceptance')
    registered=registered_home(root,frozen,a.slot,repo)
    out=secure(root,'blind-'+a.freeze+'-'+a.slot+'.json')
    row=run_home_once(out=out,registered=registered,freeze=frozen,url=a.url,repo=repo,slot=a.slot,
                      http=http,click=click_home_once,verify=lambda:load_or_create(a.freeze,True))
    print(json.dumps(row,ensure_ascii=True),flush=True)


if __name__=='__main__':
    (home_main if '--home' in sys.argv[1:] else legacy_main)()
