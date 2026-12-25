"""Local re-edit of previously screened genuine application footage. No model call.
A candidate is never a release approval. Copied source jobs are immutable input."""
from __future__ import annotations
import hashlib, json, math, os, re, shutil, subprocess, tempfile, threading, zipfile
from datetime import datetime, timezone
from pathlib import Path
from backend.core import ROOT, DATA
from backend.catalog import SCORES

REELS=DATA/'reels'
LOCK=threading.Lock()
RECIPE='evidence-reel/1'
MIN_FREE=320*1024*1024

def secure(base,*pieces):
    anchor=Path(base)
    p=anchor.joinpath(*pieces)
    if anchor.resolve()!=anchor or p.resolve()!=p or not p.is_relative_to(anchor):
        raise ValueError('A directory link is outside the permitted location.')
    return p

def read(p,maxsize=1500000):
    if not p.is_file() or p.stat().st_size>maxsize:raise ValueError('Missing or oversized evidence file')
    return json.loads(p.read_text(encoding='utf-8-sig'))

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as fp:
        for block in iter(lambda:fp.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def source(sid):
    if not re.fullmatch(r'[a-f0-9]{20}',sid):raise ValueError('Invalid source ID')
    base=secure(ROOT,'library',sid)
    j=read(secure(base,'job.json'))
    if j.get('id')!=sid or not (j.get('pipeline')==9 and j.get('state')=='ready' and j.get('builder',{}).get('verified') is True and j.get('screening',{}).get('passed') is True):
        raise ValueError('Missing screened source and verified Demo Builder evidence')
    intent=j.get('creative',{})
    judge=intent.get('verified',{})
    if judge.get('reject') is not False or not isinstance(judge.get('resultId'),int):
        raise ValueError('The saved edit has no independently identified result take')
    rows=read(secure(base,'takes.json'))
    if not isinstance(rows,list) or not 2<=len(rows)<=60:raise ValueError('Invalid take list')
    return base,j,intent,rows

def sources():
    rows=[]
    for p in sorted(secure(ROOT,'library').glob('*/job.json'))[:100]:
        try:
            b,j,intent,takes=source(p.parent.name)
            rows.append(dict(id=j['id'],repo=j['request']['repo'],label=j['repo'].get('name') or j['request']['repo'].split('/')[-1],opening=intent.get('opening',''),closing=intent.get('ending',''),takeCount=len(takes)))
        except (KeyError,OSError,TypeError,ValueError):continue
    return rows

def valid_row(base,r):
    if not isinstance(r,dict) or type(r.get('id')) is not int or not re.fullmatch(r'take\d{2}\.clip',str(r.get('file',''))):raise ValueError('Invalid take metadata')
    times=r.get('times')
    if not isinstance(times,list) or not 2<=len(times)<=160 or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in times) or sorted(times)!=times or times[0]!=0 or times[-1]!=1:
        raise ValueError('Invalid source timestamps')
    for name,n in [('point',2),('effect',4),('control',4)]:
        v=r.get(name)
        if not isinstance(v,list) or len(v)!=n or not all(isinstance(x,(int,float)) and math.isfinite(x) and 0<=x<=1.02 for x in v):raise ValueError('Invalid source framing metadata')
    p=secure(base,r['file'])
    if not p.is_file() or p.stat().st_size>30*1024*1024 or sha(p)!=r.get('hash'):raise ValueError('Source take checksum does not match')
    with zipfile.ZipFile(p) as z:
        infos=z.infolist()
        if {x.filename for x in infos}!={str(i)+'.jpg' for i in range(len(times))} or len(infos)!=len(times) or any(x.file_size>3.5*1024*1024 for x in infos):
            raise ValueError('Invalid source frame archive')
    return r

def select(intent,rows):
    eligible=[r for r in rows if isinstance(r,dict) and isinstance(r.get('id'),int) and r.get('pixels',0)>=19 and r.get('op') not in ('hover','focus')]
    byid={r['id']:r for r in eligible}
    if len(byid)!=len(eligible):raise ValueError('Duplicate source take')
    end=byid.get(intent.get('verified',{}).get('resultId'))
    if not end or end.get('before')==end.get('after') and not (end.get('proved') or end.get('op') in ('drag','highlight') or end.get('change')):raise ValueError('No evidenced outcome')
    prior=[r for r in eligible if r['id']<end['id']]
    if not prior:raise ValueError('An action and its resulting state are required')
    first=next((r for r in prior if r.get('op') in ('fill','drag','select','highlight')),prior[0])
    mids=[r for r in prior if first['id']<r['id'] and r.get('before')!=r.get('after')]
    # Prefer the first change where the user's supplied material survives an
    # operation: e.g. saved text, generated output, transformed shape.
    keychars=re.findall(r'[\w\u4e00-\u9fff]{2,}',str(first.get('value','')),re.UNICODE)
    def linked(r):
        return any(t.casefold() in (str(r.get('change',''))+' '+str(r.get('after',''))).casefold() for t in keychars[:12])
    def candidate(r):
        return bool(r.get('change')) and (r.get('label') or r.get('op')!='click') and r.get('pixels',0)>40
    mid=next((r for r in mids if candidate(r) and linked(r) and any(t.casefold() in str(r.get('change','')).casefold() for t in keychars[:12])),None)
    if not mid:mid=next((r for r in mids if candidate(r) and (r.get('op') not in ('fill','hover') or r.get('proved'))),None)
    selected=[first]+([mid] if mid else [])+[end]
    if len({r['hash'] for r in selected})!=len(selected):raise ValueError('Repeated clip cannot stand in for a different action')
    return selected

def scratch_root(*,create=True):
    """Render and publish only in our local copy. Legacy previews are a read source."""
    from tools.process_temp import process_temp
    return process_temp(create=create)
def promote(ready,final,rid):
    # Never move or remove a legacy preview; the registered archive API only copies it.
    if final!=secure(DATA,'reels',rid):raise ValueError('Published media must stay in the Studio copy')
    files=('film.mp4','poster.jpg','contact.jpg','review.json')
    if ready!=secure(scratch_root(),'ready-'+rid):raise ValueError('Unowned staging path')
    manifest=read(secure(ready,'review.json'))
    if manifest.get('id')!=rid or sha(secure(ready,'film.mp4'))!=manifest.get('sha256'):raise ValueError('Pending candidate checksum mismatch')
    total=sum(secure(ready,k).stat().st_size for k in files)
    if total>60*1024*1024:raise ValueError('Candidate package exceeds its delivery budget')
    free=shutil.disk_usage(final.parent).free
    if free<MIN_FREE+total+4*1024*1024:
        waiting=ValueError(f'Candidate verified and retained on its owned scratch disk; C: has {free//1048576} MiB free, needs {(MIN_FREE+total)//1048576+5} MiB to deliver');waiting.stage='delivery'
        if manifest.get('provenance')=='native-github-single-session' and free>=MIN_FREE+65536:
            try:
                from backend import staged_media
                staged_media.register(rid);waiting.stagedId=rid
            except (ValueError,OSError,KeyError):pass
        raise waiting
    staged_receipt=secure(DATA,'acceptance','staged-'+rid+'.json')
    if staged_receipt.is_file():
        # A registered preview must remain intact until the owner's acceptance.
        from backend.staged_media import archive_registered
        archive_registered(rid)
        return manifest
    with tempfile.TemporaryDirectory(prefix='.publish-',dir=final.parent) as tmp:
        dest=Path(tmp)/'finished';dest.mkdir()
        for name in files:shutil.copyfile(secure(ready,name),secure(dest,name))
        if sha(dest/'film.mp4')!=manifest['sha256']:raise ValueError('Published file checksum mismatch')
        dest.replace(final)
    for name in files:secure(ready,name).unlink()
    ready.rmdir()
    return manifest

def list_reels():
    rows=[]
    folder=secure(DATA,'reels')
    if not folder.is_dir():return []
    for p in list(folder.glob('*/review.json'))[:100]:
        try:
            rid=p.parent.name
            if not re.fullmatch('[0-9a-f]{16}',rid):continue
            m=read(secure(folder,rid,'review.json'))
            if m['id']==rid and m.get('provenance')!='synthetic-local-regression' and secure(folder,rid,'film.mp4').is_file():
                rows.append({k:m[k] for k in ('id','source','repo','created','duration','bytes','releaseApproved','provenance')})
        except (KeyError,ValueError,OSError):pass
    return sorted(rows,key=lambda x:x['created'],reverse=True)

def tool(name):
    from tools.source_preview_dependencies import dependency_root
    home=dependency_root(ROOT)
    if name=='ffmpeg':
        matches=sorted(secure(home,'.runtime','imageio_ffmpeg','binaries').glob('*.exe'))
        if len(matches)!=1:raise ValueError('Local FFmpeg missing or ambiguous')
        return str(secure(home,*matches[0].relative_to(home).parts))
    return str(secure(home,'node_modules','@remotion','compositor-win32-x64-msvc','ffprobe.exe'))

def build(sid):
    if not LOCK.acquire(False):raise ValueError('Another reel is rendering')
    try:return _build(sid)
    finally:LOCK.release()

def _build(sid):
    from backend.cinema.reel_render import render
    base,j,intent,rows=source(sid)
    take=[valid_row(base,r) for r in select(intent,rows)]
    if not all(t['op'] in ('click','fill','select','drag','highlight','press','footage','program','enter','key','choose','toggle','slide','tab') for t in take):raise ValueError('Unsupported evidence operation')
    repo=j['request']['repo']
    if not re.fullmatch(r'[\w.-]+/[\w.-]+',repo):raise ValueError('Invalid source repository')
    source_hash=sha(secure(base,'job.json'))
    recipe=hashlib.sha256((''.join(sha(secure(ROOT,*p.split('/'))) for p in ('backend/evidence_reel.py','backend/cinema/reel_render.py','backend/cinema/native_lens.py','backend/reel_audio.py','backend/editing/studio_score.py','backend/editing/score.py'))).encode()).hexdigest()
    rid=hashlib.sha256((source_hash+recipe+''.join(t['hash'] for t in take)).encode()).hexdigest()[:16]
    outroot=secure(DATA,'reels');outroot.mkdir(exist_ok=True)
    final=secure(outroot,rid)
    if final.is_dir():
        stored=read(secure(final,'review.json'))
        if stored['sha256']!=sha(secure(final,'film.mp4')):raise ValueError('Existing candidate checksum mismatch')
        return stored
    scratch=scratch_root()
    ready=secure(scratch,'ready-'+rid)
    if ready.is_dir():return promote(ready,final,rid)
    if shutil.disk_usage(outroot).free<MIN_FREE+4*1024*1024:raise ValueError('C: operating reserve below 324 MiB; rendering paused')
    if shutil.disk_usage(scratch).free<MIN_FREE+65*1024*1024:raise ValueError('Scratch space below 385 MiB; rendering paused')
    with tempfile.TemporaryDirectory(prefix='reel-',dir=scratch) as temp:
        work=Path(temp)
        for key in ('TEMP','TMP','TMPDIR'):os.environ[key]=str(work)
        m=render(work,base,j,intent,take,tool,MIN_FREE)
        deliver=work/'delivery';deliver.mkdir()
        f=work/'film.mp4'
        metadata=json.loads(subprocess.check_output([tool('ffprobe'),'-v','error','-show_entries','format=duration:stream=codec_name,codec_type,width,height,avg_frame_rate','-of','json',str(f)],timeout=15))
        video=next((s for s in metadata['streams'] if s['codec_type']=='video'),{})
        audio=next((s for s in metadata['streams'] if s['codec_type']=='audio'),{})
        duration=float(metadata['format']['duration'])
        if video.get('codec_name')!='h264' or video.get('width')!=1920 or video.get('height')!=1080 or audio.get('codec_name')!='aac' or abs(duration-m['duration'])>.12:raise ValueError('Delivery probe did not match edit timeline')
        manifest=dict(schema=RECIPE,id=rid,source=sid,repo=repo,created=datetime.now(timezone.utc).isoformat(),recipeSha256=recipe,sourceJobSha256=source_hash,provenance='recut-of-existing-verified-capture',releaseApproved=False,requires=['human picture and sound review','rights clearance before publication'],duration=duration,bytes=f.stat().st_size,sha256=sha(f),streams=metadata['streams'],cut=m)
        for name in ('film.mp4','poster.jpg','contact.jpg'):
            (work/name).replace(deliver/name)
        (deliver/'review.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
        deliver.replace(ready)
        return promote(ready,final,rid)
