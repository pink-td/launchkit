"""Local-only workstation API. All model, repository and render work stays off the UI thread."""
from contextlib import asynccontextmanager
from fastapi import FastAPI,Request as Incoming
from fastapi.responses import FileResponse,JSONResponse,HTMLResponse,Response
import threading,secrets,re,time,copy
from backend.core import *
from backend.catalog import SCORES,THEMES
from backend.providers import roles
# Offline home doesn't import renderer/scientific libraries into a long-lived web server.
def workflow(*args,**kw):
    from backend.workflows import workflow as run
    return run(*args,**kw)
def compile_plan(*args,**kw):
    from backend.workflows import compile_plan as run
    return run(*args,**kw)
def render(*args,**kw):
    from backend.workflows import render as run
    return run(*args,**kw)
from backend.launch_profile import profile as launch_profile, PRIMARY_PORT
_ACCEPTANCE=launch_profile(ROOT)
PORT=_ACCEPTANCE.port if _ACCEPTANCE else PRIMARY_PORT
_SOURCE_PREVIEW=bool(_ACCEPTANCE and _ACCEPTANCE.source_preview)
DOCKER=False  # No global container calls from this checkout.
token=secrets.token_hex(24)
_loaded_build=None

@asynccontextmanager
async def lifespan(_):
    global _loaded_build
    _loaded_build=None
    if _ACCEPTANCE:
        try:
            from tools.frozen_product import inventory
            fingerprint,_inputs=inventory()
            _loaded_build={'instance':BRANCH_ID,'launchBuildId':secrets.token_hex(12),'productFingerprint':fingerprint}
            if _SOURCE_PREVIEW:
                from backend.product_campaign import signature
                _loaded_build.update(sourceCommit=_ACCEPTANCE.commit,sourceOnly=True,filmRecipeFingerprint=signature())
        except Exception:
            _loaded_build=None  # Do not attest a partial install as a frozen build.
            if _SOURCE_PREVIEW:
                raise RuntimeError('The source preview could not verify its local rendering tools') from None
    yield

app=FastAPI(openapi_url=None,docs_url=None,redoc_url=None,lifespan=lifespan)
lock=threading.RLock()
jobs={};active={};service=None
def persist(j):
    with lock:
        j['updated']=utc()
        save(LIB/j['id']/'job.json',j)
def initialize():
    for p in LIB.glob('*/job.json'):
        if not re.fullmatch('[0-9a-f]{20}',p.parent.name):continue
        try:
            j=load(p)
            if j['id']!=p.parent.name:continue
            if j['state'] not in ('ready','failed','review','cancelled'):j.update(state='review' if j.get('plan') and (j.get('pipeline')!=9 or j.get('screening',{}).get('passed')) else 'failed',error='上次任务中断，请重新生成。')
            jobs[j['id']]=j
        except Exception:continue
initialize()
def summary(j):
    return {k:j[k] for k in ('id','state','request','percent','roles','updated','error','poster','rendered','title','parent') if k in j}
def error(msg,status=400):return JSONResponse(dict(error=msg),status_code=status)
def _source_preview_route(method,path):
    if method=="POST":return path in ("/api/launch","/api/stop")
    if method not in ("GET","HEAD"):return False
    if path in ("/","/launch-ui.js","/launch.css","/api/status","/api/launch/build"):return True
    if re.fullmatch(r"/api/launch/diag-[0-9a-f]{18}",path):return True
    if re.fullmatch(r"/(?:review-media|staged-media)/[0-9a-f]{16}/(?:film[.]mp4|poster[.]jpg|contact[.]jpg|review[.]json)",path):return True
    return bool(re.fullmatch(r"/diagnosis/diag-[0-9a-f]{18}/(?:receipt[.]json|trial[.]json|narrative[.]json|brief[.]json|"
        r"(?:documentary|material|partial-action)/(?:film[.]mp4|poster[.]jpg|review[.]json)|"
        r"attempt-frame/[1-9][0-9]?/(?:before|observed|hover|replay)[.]jpg)",path))

@app.middleware('http')
async def access(r:Incoming,call_next):
    host=r.headers.get('host')
    if host not in {f'127.0.0.1:{PORT}',f'localhost:{PORT}'} or r.headers.get('origin','http://'+host)!='http://'+host or r.headers.get('sec-fetch-site')=='cross-site':return error('仅限本机同源',403)
    if r.method=='POST' and not secrets.compare_digest(r.headers.get('x-session',''),token):return error('请刷新本地页面。',403)
    if _SOURCE_PREVIEW and not _source_preview_route(r.method,r.url.path):
        return error('这个独立版本只提供首页制作和本次结果。',404)
    if not r.headers.get('content-length','0').isdigit():return error('Invalid content length',400)
    if int(r.headers.get('content-length','0'))>(40*1024**2 if r.url.path=='/api/media' else 24*1024**2 if r.url.path.endswith('/recording') else 500000):return error('请求过大',413)
    res=await call_next(r)
    res.headers['Cache-Control']='no-store'
    res.headers['Content-Security-Policy']="default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    return res
@app.get('/')
def home():return HTMLResponse((ROOT/'frontend/launch.html').read_text('utf-8-sig').replace('SESSION_TOKEN',token))
@app.get('/{name}')
def static(name:str):
    if name=='studio':return HTMLResponse((ROOT/'frontend/index.html').read_text('utf-8-sig').replace('SESSION_TOKEN',token))
    if name=='review':return HTMLResponse((ROOT/'frontend/review.html').read_text('utf-8-sig').replace('SESSION_TOKEN',token))
    path={'app.js':'frontend/dist/app.js','app.css':'frontend/dist/app.css','reel-ui.js':'frontend/reel-ui.js',
          'launch-ui.js':'frontend/launch-ui.js','launch.css':'frontend/launch.css'}.get(name)
    if not path:return error('文件不存在',404)
    return FileResponse(ROOT/path)
@app.get('/listen/{key}')
def listen(key:str):
    if key not in SCORES:return error('曲目不存在',404)
    return FileResponse(ROOT/'backend/editing/listen'/(key+'.mp3'),media_type='audio/mpeg')
@app.get('/look/{key}')
def look(key:str):
    if key not in THEMES:return error('背景不存在',404)
    return FileResponse(ROOT/'frontend/dist/look'/(key+'.jpg'),media_type='image/jpeg')
@app.get('/api/status')
def status():
    with lock:return dict(version=6,instance=BRANCH_ID,offlineReview=True,vision=all(cfg().get('VISION_'+s) for s in ('MODEL','API_KEY','BASE_URL')),docker=DOCKER,jobs=sorted([summary(j) for j in jobs.values()],key=lambda j:j.get('updated',''),reverse=True),roles=roles(cfg()))
def start(j,only=False):
    stop=threading.Event();id=j['id'];active[id]=stop
    def work():
        try:workflow(Run(j,persist,stop),only)
        finally:
            with lock:active.pop(id,None)
    threading.Thread(target=work,daemon=True).start()
@app.post('/api/media')
async def upload(r:Incoming):
    from backend.acquisition.sources import UPLOADS
    if r.headers.get('content-type','').partition(';')[0] not in ('image/png','image/jpeg','image/webp','image/gif','video/mp4','video/webm','video/quicktime'):return error('只接受图片和视频')
    data=bytearray()
    async for chunk in r.stream():
        if len(data)+len(chunk)>40*1024**2:return error('单个素材最多 40 MB',413)
        data.extend(chunk)
    if not data:return error('空文件')
    UPLOADS.mkdir(parents=True,exist_ok=True)
    key=secrets.token_hex(16)
    (UPLOADS/key).write_bytes(data)
    return dict(id=key)
@app.post('/api/create')
def create(data:dict):
    return error('This offline branch does not send repository data to paid model providers. Use the local review room or offline archive trial.',409)
@app.get('/api/jobs/{id}')
def get(id:str):
    with lock:return copy.deepcopy(jobs[id]) if id in jobs else error('没有这个任务',404)
@app.get('/api/jobs/{id}/{name}')
def file(id:str,name:str,r:Incoming):
    if id not in jobs or not re.fullmatch(r'(?:brief|job|timeline|quality|assets|research|motion|production|discovery|screen-[01]|capture|builder|commission|rushes|takes|projections|rehearsal|cut-[01])\.json|asset(?:[0-9]|1[0-2])\.img|(?:poster|proof|monitor)\.jpg|film\.mp4',name):return error('文件不存在',404)
    path=LIB/id/name
    if not path.is_file():return error('素材尚未生成',404)
    return FileResponse(path,filename=jobs[id]['request']['repo'].split('/')[-1]+'-'+name if 'download' in r.query_params else None,media_type='image/png' if name.endswith('.img') else None)
@app.post('/api/jobs/{id}/{verb}')
def edit(id:str,verb:str,data:dict):
    try:
        with lock:
            if id not in jobs:return error('没有找到作品')
            if verb=='cancel':
                if id in active:active[id].set()
                return dict(ok=True)
            if id in active:return error('作品处理中')
            j=jobs[id]
            if verb not in ('save','render','preview') or j.get('generation')!=4:return error('旧版作品可查看或复用需求。')
            if j.get('pipeline')==9 and (verb=='save' or not j.get('screening',{}).get('passed') or j['state'] not in ('review','ready') or (j['state']=='ready' and verb!='preview')):
                return error('需要实拍核验和审片通过后才能继续。')
            if j.get('plan',{}).get('motion'):
                p=copy.deepcopy(j['plan'])
            else:p=compile_plan({**data,'userEdit':True},j,False)
            for i,s in enumerate(p['shots'] if not p.get('motion') else []):s['carry']=p['shots'][i-1]['items'][-1] if i else ''
            if verb=='preview':
                stop=threading.Event();active[id]=stop
            else:
                j.update(plan=p,state='waiting' if verb=='render' else 'review',percent=40,error='')
                save(LIB/id/'timeline.json',p);persist(j)
                if verb=='render':start(j,True)
                return summary(j)
        try:return Response(render(Run(j,persist,stop),p),media_type='image/jpeg')
        finally:
            with lock:active.pop(id,None)
    except Exception as e:return error(str(e)[:360])
@app.post('/api/stop')
def stop():
    with lock:
        if active or reel_task.get('busy') or diag_task.get('busy'):return error('任务执行中，未关闭。',409)
        if service:service.should_exit=True
        return {"ok":True}

from backend import evidence_reel as reels
reel_task={'busy':False,'error':'','done':None}
@app.get('/api/reel/status')
def reel_status():
    with lock:task=dict(reel_task)
    return dict(sources=reels.sources(),reels=reels.list_reels(),task=task,instance=BRANCH_ID)
@app.post('/api/reel/{sid}')
def reel_build(sid:str):
    try:reels.source(sid)
    except (ValueError,OSError,KeyError,TypeError):return error('No screened source with this ID',404)
    with lock:
        if reel_task['busy'] or diag_task['busy']:return error('A local render or diagnosis is already running',409)
        reel_task.update(busy=True,error='',done=None)
    def work():
        try:
            import subprocess,sys,json,os
            proc=subprocess.run([sys.executable,'-B','-S','-m','backend.reel_worker',sid],cwd=ROOT,env={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'},capture_output=True,timeout=600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            lines=proc.stdout.decode('utf8','replace').splitlines()
            info=json.loads(lines[-1]) if lines else {}
            if proc.returncode or not info.get('id'):raise ValueError(info.get('error') or 'Local renderer failed')
            with lock:reel_task.update(busy=False,error='',done=info['id'])
        except Exception as exc:
            with lock:reel_task.update(busy=False,error=str(exc)[:210],done=None)
    threading.Thread(target=work,daemon=True).start()
    return JSONResponse({'accepted':True},status_code=202)
@app.get('/review-media/{rid}/{name}')
def reel_media(rid:str,name:str,r:Incoming):
    if not re.fullmatch('[0-9a-f]{16}',rid) or name not in ('film.mp4','review.json','contact.jpg','poster.jpg'):return error('Not found',404)
    try:path=reels.secure(reels.REELS,rid,name)
    except ValueError:return error('Not found',404)
    if not path.is_file() or not reels.secure(reels.REELS,rid,'review.json').is_file():return error('Not found',404)
    return FileResponse(path,media_type={'film.mp4':'video/mp4','review.json':'application/json','poster.jpg':'image/jpeg','contact.jpg':'image/jpeg'}[name],filename=('studio-'+rid+'-'+name) if 'download' in r.query_params else None)

@app.get('/api/staged-previews')
def staged_previews():
    from backend.staged_media import list_registered
    return {'items':list_registered(),'permanentlySaved':False}

@app.post('/api/staged-previews/{rid}/archive')
def archive_staged_preview(rid:str):
    from backend.staged_media import archive_registered
    with lock:
        if reel_task.get('busy') or diag_task.get('busy'):return error('另一个本机任务正在工作，请稍后归档；暂存母版仍可播放。',409)
        try:return archive_registered(rid)
        except (ValueError,OSError,KeyError) as exc:return error(str(exc)[:205] or '未归档；原母版没有删除。',409)

@app.get('/staged-media/{rid}/{name}')
def local_staged_media(rid:str,name:str):
    from backend.staged_media import asset
    try:path=asset(rid,name)
    except (ValueError,OSError,KeyError):return error('No registered temporary preview',404)
    return FileResponse(path,media_type={'film.mp4':'video/mp4','review.json':'application/json','contact.jpg':'image/jpeg','poster.jpg':'image/jpeg'}[name],headers={'Cache-Control':'private, no-store'})

from backend import github_trial as github_diagnosis
from backend import local_checkpoint
diag_task={'busy':False,'current':None}

_LAUNCH_FIELDS=('id','repo','revision','sourceBranch','requestedBranch','sourceRefKind','stage','status','reason','proofCount',
    'nativeCandidate','stagedCandidate','filmPass','recoveryMode','selectedEntry','automaticRecovery',
    'archiveSha256','previewHealth','observedPreviews','duration','sourceClass','filmDirection','firstPass','sourceCleanup','sourceCoverage')


def _launch_projection(doc):
    return {k:doc.get(k) for k in _LAUNCH_FIELDS}


def _announce_diagnosis(doc):
    with lock:diag_task['current']=_launch_projection(doc)

@app.get('/api/qualification')
def quality_summary():
    from backend.qualification import overview
    return overview()

@app.get('/api/diagnosis/status')
def diagnosis_status():
    history=github_diagnosis.history()
    with lock:task=copy.deepcopy(diag_task)
    return dict(task=task,features={'githubBranchSelection':True,'automaticRecovery':True,'editorialMaterialStill':True,'selectedDocumentary':True},history=[local_checkpoint.project(row,task) for row in history])
@app.get('/api/launch/build')
def launch_build():
    if _loaded_build is None:return error('No verified acceptance build is running',503)
    with lock:
        return dict(_loaded_build,busy=bool(diag_task.get('busy') or reel_task.get('busy')))

@app.get('/api/launch/{did}')
def launch_status(did:str):
    if not re.fullmatch(r'diag-[0-9a-f]{18}',did):return error('Not found',404)
    with lock:
        current=diag_task.get('current')
        if isinstance(current,dict) and current.get('id')==did:
            return dict(busy=diag_task.get('busy') is True,current=copy.deepcopy(current))
    try:
        path=github_diagnosis.secure(DATA,'diagnoses',did+'.json')
        report=github_diagnosis.read(path,500000)
        if not isinstance(report,dict) or report.get('id')!=did or report.get('schema')!='studio/public-github-diagnosis/v1':
            return error('Not found',404)
        current=_launch_projection(report)
        if current['status'] in ('working','running','queued'):
            current.update(status='interrupted',reason='previous_run_interrupted')
        return dict(busy=False,current=current)
    except (OSError,ValueError,TypeError):
        return error('Not found',404)

@app.post('/api/launch')
def launch_create(data:dict):
    return _diagnosis_create(data,temporary_source=True)


@app.post('/api/diagnosis')
def diagnosis_create(data:dict):
    return _diagnosis_create(data,temporary_source=False)


def _diagnosis_create(data,*,temporary_source):
    try:
        allowed={'url','prompt'} if temporary_source else {'url','branch','prompt'}
        if 'url' not in data or set(data)-allowed:
            return error('Only a public GitHub URL and optional film direction are accepted',400)
        url=data['url']
        branch=data.get('branch','')
        selection=github_diagnosis.parse_source(url,branch)
        from backend.film_direction import from_prompt
        direction=from_prompt(data.get('prompt',''))
        repo=selection.repo
    except (TypeError,ValueError,KeyError) as exc:return error(str(exc)[:110],400)
    with lock:
        if reel_task['busy'] or diag_task['busy']:return error('Another local render or diagnosis is running',409)
        did='diag-'+secrets.token_hex(9);diag_task.update(busy=True,current=dict(
            id=did,repo=repo,requestedBranch=selection.branch,sourceRefKind=selection.kind,stage='pin',status='working',filmDirection=direction))
    announce=_announce_diagnosis
    def check():
        try:
            options={'branch':branch}
            if temporary_source:options['temporary_source']=True
            if direction is not None:options['film_direction']=direction
            github_diagnosis.diagnose(url,did,announce,**options)
        except Exception as exc:announce(dict(id=did,repo=repo,stage='startup',status='failed',reason='local_'+type(exc).__name__,filmPass=False))
        finally:
            with lock:diag_task['busy']=False
    threading.Thread(target=check,daemon=True).start()
    return JSONResponse(dict(id=did,stage='pin'),status_code=202)
@app.get('/diagnosis/{did}/{name}')
def diagnosis_receipt(did:str,name:str):
    if not re.fullmatch('diag-[0-9a-f]{18}',did) or name not in ('receipt.json','trial.json','brief.json','narrative.json'):return error('Not found',404)
    try:
        if name in ('receipt.json','brief.json'):
            suffix='.json' if name=='receipt.json' else '-brief.json'
            p=github_diagnosis.secure(DATA,'diagnoses',did+suffix)
        else:
            from tools.job_storage import job_dir
            root=job_dir(did)
            if name=='narrative.json':
                parent=github_diagnosis.read(github_diagnosis.secure(DATA,'diagnoses',did+'.json'))
                p=github_diagnosis.secure(root,github_diagnosis.narrative_name(parent),name)
            else:p=github_diagnosis.secure(root,name)
    except (ValueError,OSError):return error('Not found',404)
    if not p.is_file():return error('Not found',404)
    return FileResponse(p,media_type='application/json')


@app.get('/diagnosis/{did}/documentary/{name}')
def documentary_fallback_media(did:str,name:str):
    from backend.editorial_render import EditorialBlocked, media_path
    try:
        p=media_path(did,name)
        summary=github_diagnosis.read(github_diagnosis.secure(DATA,'diagnoses',did+'.json'),250000)
        child=(summary.get('automaticRecovery') or {}).get('editorial') or {}
        manifest=github_diagnosis.read(media_path(did,'review.json'),160000)
        from backend.selective_documentary import COVERAGE, matches
        source_agrees=(matches(summary,child,manifest) if manifest.get('sourceCoverage')==COVERAGE else
                        all(summary.get(k)==manifest.get(k) for k in ('repo','revision','archiveSha256')))
        if (summary.get('id')!=did or summary.get('sourceClass')!='public-github' or
                summary.get('status') not in ('failed','partial') or summary.get('filmPass') is not False or
                child.get('status')!='candidate' or child.get('diagnosis')!=did or
                child.get('filmSha256')!=manifest.get('filmSha256') or not source_agrees):
            return error('Not found',404)
    except (EditorialBlocked,OSError,ValueError,TypeError,KeyError,AttributeError):return error('Not found',404)
    return FileResponse(p,media_type='video/mp4' if name=='film.mp4' else 'application/json',
                        headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})


@app.get('/diagnosis/{did}/material/{name}')
def editorial_material_media(did:str,name:str):
    from backend.editorial_material import MaterialBlocked, media_path
    try:
        p=media_path(did,name)
        summary=github_diagnosis.read(github_diagnosis.secure(DATA,'diagnoses',did+'.json'),250000)
        child=(summary.get('automaticRecovery') or {}).get('editorial') or {}
        manifest=github_diagnosis.read(media_path(did,'review.json'),32768)
        if (summary.get('id')!=did or summary.get('sourceClass')!='public-github' or
                summary.get('status') not in ('failed','partial') or summary.get('filmPass') is not False or
                child.get('status')!='material' or child.get('diagnosis')!=did or
                child.get('nativeResultVerified') is not False or child.get('publicationReviewRequired') is not True or
                child.get('posterSha256')!=manifest.get('posterSha256') or
                any(summary.get(k)!=manifest.get(k) for k in ('repo','revision','archiveSha256'))):
            return error('Not found',404)
    except (MaterialBlocked,OSError,ValueError,TypeError,KeyError,AttributeError):return error('Not found',404)
    return FileResponse(p,media_type='image/jpeg' if name=='poster.jpg' else 'application/json',
                        headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})


@app.get('/diagnosis/{did}/partial-action/{name}')
def partial_action_media(did:str,name:str):
    from backend.partial_native_preview import PartialBlocked, media_path
    try:
        p=media_path(did,name)
        summary=github_diagnosis.read(github_diagnosis.secure(DATA,'diagnoses',did+'.json'),250000)
        child=(summary.get('automaticRecovery') or {}).get('partialAction') or {}
        manifest=github_diagnosis.read(media_path(did,'review.json'),160000)
        if (summary.get('id')!=did or summary.get('sourceClass')!='public-github' or
                summary.get('status') not in ('failed','partial') or summary.get('filmPass') is not False or
                child.get('status')!='candidate' or child.get('diagnosis')!=did or
                child.get('filmSha256')!=manifest.get('filmSha256') or
                any(summary.get(k)!=manifest.get(k) for k in ('repo','revision','archiveSha256','receiptSha256'))):
            return error('Not found',404)
    except (PartialBlocked,OSError,ValueError,TypeError,KeyError):return error('Not found',404)
    return FileResponse(p,media_type='video/mp4' if name=='film.mp4' else 'application/json',
                        headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})


@app.get('/diagnosis/{did}/attempt-frame/{slot}/{role}.jpg')
def diagnosis_attempt_frame(did:str,slot:str,role:str):
    """Serve only bounded, receipt-listed, immutable native failure evidence."""
    import hashlib,json
    from tools.job_storage import job_dir
    if (not re.fullmatch(r'diag-[a-f0-9]{18}',did) or
        not re.fullmatch(r'[1-9][0-9]?',slot) or int(slot)>32 or
        role not in ('before','observed','hover','replay')):
        return error('Not found',404)
    try:
        index=int(slot)
        record=github_diagnosis.read(github_diagnosis.secure(DATA,'diagnoses',did+'.json'),500000)
        if (not isinstance(record,dict) or record.get('id')!=did or
            record.get('schema')!='studio/public-github-diagnosis/v1' or
            record.get('status') not in ('failed','partial') or record.get('filmPass') is not False or
            not re.fullmatch(r'[a-f0-9]{40}',str(record.get('revision',''))) or
            not re.fullmatch(r'[a-f0-9]{64}',str(record.get('archiveSha256',''))) or
            not re.fullmatch(r'[a-f0-9]{64}',str(record.get('receiptSha256',''))) or
            not isinstance(record.get('repo'),str) or not record['repo']):
            return error('Not found',404)
        root=job_dir(did)
        trial_path=github_diagnosis.secure(root,'trial.json')
        with trial_path.open('rb') as fh:
            trial_bytes=fh.read(1_500_001)
        if (len(trial_bytes)>1_500_000 or
            hashlib.sha256(trial_bytes).hexdigest()!=record['receiptSha256']):
            return error('Not found',404)
        receipt=json.loads(trial_bytes)
        if (not isinstance(receipt,dict) or receipt.get('runId')!=did or
            receipt.get('schema')!='launchkit.offline_trial/v1' or receipt.get('filmPass') is not False or
            any(record[k]!=receipt.get(k) for k in ('repo','revision','archiveSha256'))):
            return error('Not found',404)
        groups=receipt.get('runs')
        if not isinstance(groups,list) or index>len(groups) or not isinstance(groups[index-1],dict):
            return error('Not found',404)
        rejected=groups[index-1].get('rejectedSamples')
        imagename=f'reject-{index:02d}-{role}.jpg'
        leaf=rejected.get(role) if isinstance(rejected,dict) else None
        if (not isinstance(leaf,dict) or leaf.get('file')!=imagename or
            not re.fullmatch(r'[a-f0-9]{64}',str(leaf.get('sha256','')))):
            return error('Not found',404)
        image_path=github_diagnosis.secure(root,imagename)
        # Serve these exact verified bytes, never a path re-opened after hashing.
        with image_path.open('rb') as fh:
            image=fh.read(3_500_001)
        if (not 12<=len(image)<=3_500_000 or not image.startswith(b'\xff\xd8\xff') or
            not image.endswith(b'\xff\xd9') or hashlib.sha256(image).hexdigest()!=leaf['sha256']):
            return error('Not found',404)
        return Response(content=image,media_type='image/jpeg',headers={
            'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
            'Cross-Origin-Resource-Policy':'same-origin'})
    except (ValueError,OSError,KeyError,TypeError,OverflowError):
        return error('Not found',404)

from backend import supplement as recording


@app.get('/api/diagnosis/{did}/recovery-context')
def diagnosis_recovery_context(did:str):
    # Same-origin middleware applies. The helper projects small verified
    # booleans/counts; neither raw local paths nor media cross this route.
    if not re.fullmatch(r'diag-[a-f0-9]{18}',did):return error('Not found',404)
    from backend.diagnosis_context import context
    found=context(did)
    if found.get('id')!=did or not found.get('repo'):return error('Not found',404)
    return JSONResponse(found,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
                                       'Cross-Origin-Resource-Policy':'same-origin'})


def diagnosis_resume_block(did):
    # Caller holds the task lock. The same authoritative receipt drives
    # admission to either recovery POST; the normal replay checks still apply.
    try:
        row=github_diagnosis.read(recording.record_id(did),500000)
        if not isinstance(row,dict) or row.get('schema')!='studio/public-github-diagnosis/v1' or row.get('id')!=did:
            raise ValueError('Invalid local diagnosis')
    except (ValueError,OSError):
        return error('找不到本地任务。',404)
    if local_checkpoint.projected_status(row,diag_task)==local_checkpoint.WAITING:
        return error('上一次执行暂不可确认，先不重复启动。请等待本机记录超过 13 分钟后再检查。',409)
    return None
@app.post('/api/diagnosis/{did}/resume')
def diagnosis_resume(did:str):
    with lock:
        if reel_task['busy'] or diag_task['busy']:return error('A local job is already running',409)
        blocked=diagnosis_resume_block(did)
        if blocked is not None:return blocked
        diag_task.update(busy=True,current={'id':did,'stage':'resume','status':'working'})
    announce=_announce_diagnosis
    def resume_work():
        try:announce(github_diagnosis.resume(did,announce))
        except Exception as e:announce(dict(id=did,stage=getattr(e,'stage','resume'),status='failed',
                                            reason=getattr(e,'reason','same_snapshot_resume_failed'),filmPass=False))
        finally:
            with lock:diag_task['busy']=False
    threading.Thread(target=resume_work,daemon=True).start()
    return JSONResponse({'queued':True},status_code=202)

@app.post('/api/diagnosis/{did}/resume-release')
def diagnosis_resume_release(did:str):
    with lock:
        if reel_task['busy'] or diag_task['busy']:return error('Another local task is active',409)
        blocked=diagnosis_resume_block(did)
        if blocked is not None:return blocked
        try:prior=github_diagnosis.read(recording.record_id(did),500000)
        except (ValueError,OSError):return error('Original source receipt is not available',404)
        if not github_diagnosis.can_try_author_release(prior):
            return error('Only a fixed source build or startup failure can use this route',409)
        child='diag-'+secrets.token_hex(9)
        diag_task.update(busy=True,current={'id':child,'repo':prior['repo'],'stage':'release','status':'working',
                                          'recoveryMode':'author-browser-release'})
    announce=_announce_diagnosis
    def run():
        try:announce(github_diagnosis.diagnose(prior['repo'],child,announce,prior=prior,author_release=True))
        except (ValueError,OSError) as exc:
            announce(dict(id=child,repo=prior['repo'],stage='release',status='failed',
                          reason=getattr(exc,'reason','author_release_recovery_failed'),filmPass=False))
        finally:
            with lock:diag_task['busy']=False
    threading.Thread(target=run,daemon=True).start()
    return JSONResponse({'queued':True,'id':child,'parent':did,'firstPass':False,'sourceBuildReproduced':False},status_code=202)

@app.get('/api/diagnosis/{did}/entry-options')
def diagnosis_entry_options(did:str):
    from backend import entry_recovery
    try:_,items=entry_recovery.evaluate(did)
    except (ValueError,OSError,KeyError,TypeError):return {'items':[]}
    return {'items':items,'staticCheckNotAPlaybackResult':True}

@app.post('/api/diagnosis/{did}/resume-entry')
def diagnosis_resume_entry(did:str,data:dict):
    from backend import entry_recovery
    if set(data)!={'option'} or not isinstance(data.get('option'),str) or not re.fullmatch('[a-f0-9]{16}',data['option']):
        return error('Choose one verified entry option',400)
    with lock:
        if reel_task['busy'] or diag_task['busy']:return error('Another local task is active',409)
        blocked=diagnosis_resume_block(did)
        if blocked is not None:return blocked
    try:prior,items=entry_recovery.evaluate(did,data['option'])
    except (ValueError,OSError,KeyError,TypeError):return error('This entry no longer passes the fixed snapshot checks',404)
    chosen=items[0]['entry'];child='diag-'+secrets.token_hex(9)
    with lock:
        if reel_task['busy'] or diag_task['busy']:return error('Another local task is active',409)
        blocked=diagnosis_resume_block(did)
        if blocked is not None:return blocked
        diag_task.update(busy=True,current={'id':child,'repo':prior['repo'],'stage':'pin','status':'working','recoveryMode':'operator-selected-entry'})
    announce=_announce_diagnosis
    def only_chosen():
        try:announce(github_diagnosis.diagnose(prior['repo'],child,announce,prior=prior,selected_entry=chosen))
        except Exception as exc:announce(dict(id=child,repo=prior['repo'],stage=getattr(exc,'stage','input'),status='failed',reason=getattr(exc,'reason','operator_selected_entry_failed'),filmPass=False,recoveryMode='operator-selected-entry'))
        finally:
            with lock:diag_task['busy']=False
    threading.Thread(target=only_chosen,daemon=True).start()
    return JSONResponse({'queued':True,'id':child,'parent':did,'firstPass':False,'recoveryMode':'operator-selected-entry'},status_code=202)

@app.post('/api/diagnosis/{did}/recording')
async def append_recording(did:str,r:Incoming):
    try:
        m=await recording.attach(did,r.query_params.get('role','result'),r)
        return dict(id=m['id'],did=m['did'],source=m['source'],duration=m['duration'],verifiedBusinessResult=False)
    except (OSError,ValueError,RuntimeError,__import__('subprocess').SubprocessError) as e:return error(str(e)[:150])
@app.get('/api/diagnosis/{did}/recordings')
def recordings(did:str):
    try:return recording.discover(did)
    except (OSError,ValueError):return error('No such diagnosis',404)
@app.get('/user-footage/{did}/{kid}')
def user_footage(did:str,kid:str):
    try:p,m=recording.video(did,kid);return FileResponse(p,media_type=m['mediaType'])
    except (OSError,ValueError):return error('No such local footage',404)

@app.get('/api/diagnosis/{did}/recording/{kid}/assessment')
def recording_assessment(did:str,kid:str):
    from backend import recording_review as rr
    try:return rr.status(did,kid)
    except (ValueError,OSError):return error('No matching local recording',404)

@app.post('/api/diagnosis/{did}/recording/{kid}/assessment')
def recording_assess(did:str,kid:str,data:dict):
    from backend import recording_review as rr
    mode=data.get('mode')
    if not (data=={'mode':'compare'} or set(data)=={'mode','reviewed'} and mode=='cut' and data.get('reviewed') is True):return error('Choose comparison or affirm personal review before a separate assisted cut',400)
    try:previous=rr.status(did,kid)
    except (ValueError,OSError):return error('No matching local recording',404)
    if mode=='cut' and (previous.get('match') or {}).get('status')!='matched':return error('先比对并人工查看录屏；没有匹配的前后状态，不能选用。',409)
    try:rr.require_writable(did,kid)
    except (ValueError,OSError):return error('旧工作盘录屏是只读的。请在本副本重新选择录屏后比对。',409)
    with lock:
        if diag_task['busy'] or reel_task['busy']:return error('另一项本地工作正在进行，请稍后重试。',409)
        reel_task.update(busy=True,error='',done=None)
        rr.save_state(did,kid,{**previous,'state':'queued','operation':mode})
    def job():
        try:rr.run(did,kid,mode)
        finally:
            with lock:reel_task.update(busy=False)
    threading.Thread(target=job,daemon=True).start()
    return JSONResponse({'queued':True,'mode':mode},status_code=202)
