"""A pickup of bytes the user explicitly selected; never automatic capture/proof."""
import hashlib
import json
import re
import secrets
import subprocess
import threading

from backend.core import DATA,utc
from backend.evidence_reel import secure,read,sha,tool
from tools import job_storage
from tools.media_workspace import enough_for

CAP=24*1024*1024
ROLES={"context","action","result"}
STORE="dedicated-local-operator-copy"
SCHEMA="studio/operator-recording/v1"
SESSION_LIMIT=4
LOCK=threading.RLock()


def record_id(did):
    if not isinstance(did,str) or not re.fullmatch('diag-[0-9a-f]{18}',did):
        raise ValueError('Invalid campaign')
    receipt=secure(DATA,'diagnoses',did+'.json')
    if not receipt.is_file():
        raise ValueError('Campaign not found')
    return receipt


def _keys(did):
    result=[]
    for folder in job_storage.operator_recording_dirs(did):
        if not folder.is_dir():continue
        for path in folder.iterdir():
            key=path.name
            if not re.fullmatch('[a-f0-9]{16}',key):continue
            result.append(key)
            if len(result)>24:raise ValueError('Too many same-job recording entries')
    return result


def _reference(did,key,check_hash=True):
    folder=job_storage.operator_recording_dir(did,key)
    media=secure(folder,'original.media')
    rec=read(secure(folder,'receipt.json'),10000)
    if not isinstance(rec,dict) or rec.get('id')!=key or rec.get('did')!=did or rec.get('source')!='user-provided-recording' or rec.get('role') not in ROLES or rec.get('verifiedBusinessResult') is not False:
        raise ValueError('Recording identity mismatch')
    if job_storage.is_separate(folder) and (rec.get('schema')!=SCHEMA or rec.get('storageClass')!=STORE or rec.get('copyOnly') is not True):
        raise ValueError('Missing bound operator recording receipt')
    expected=rec.get('sha256')
    size=rec.get('bytes')
    if not isinstance(expected,str) or not re.fullmatch('[a-f0-9]{64}',expected) or type(size) is not int or not 1<=size<=CAP or not media.is_file() or media.stat().st_size!=size:
        raise ValueError('Recording is absent or size changed')
    if rec.get('mediaType') not in ('video/mp4','video/webm') or not isinstance(rec.get('created'),str) or not isinstance(rec.get('duration'),(int,float)) or not 1<=rec['duration']<=150:
        raise ValueError('Recording format mismatch')
    if check_hash and (sha(media)!=expected or media.stat().st_size!=size):
        raise ValueError('Recording bytes changed after the user selected the copy')
    return media,rec


def discover(did):
    record_id(did);out=[]
    keys=_keys(did)
    for key in dict.fromkeys(keys):
        try:
            if keys.count(key)!=1:continue
            _,m=_reference(did,key,check_hash=True)
            out.append({k:m[k] for k in ('id','did','duration','created','source','role','verifiedBusinessResult','sha256')})
        except (ValueError,OSError,KeyError,TypeError):continue
    return sorted(out,key=lambda r:r['created'],reverse=True)


async def attach(did,role,req):
    record_id(did)
    if role not in ROLES:raise ValueError('Choose context, action or result')
    if req.headers.get('content-type','').split(';')[0] not in ('video/mp4','video/quicktime','video/webm','application/octet-stream'):
        raise ValueError('MP4, MOV or WebM required')
    declared=req.headers.get('content-length')
    if declared is not None and (not str(declared).isdigit() or not 1<=int(declared)<=CAP):
        raise ValueError('Recording exceeds 24 MiB or is empty')
    with LOCK:
        if len(_keys(did))>=SESSION_LIMIT:raise ValueError('Maximum four supplementary recordings per project')
        key=secrets.token_hex(8);p=job_storage.operator_recording_dir(did,key,new=True)
        enough_for(p,(int(declared) if declared is not None else 1)+8192)
        p.mkdir(parents=True,exist_ok=False)
    file=secure(p,'original.media');total=0;digest=hashlib.sha256()
    try:
        with file.open('xb') as f:
            async for chunk in req.stream():
                if not chunk:continue
                if total+len(chunk)>CAP:raise ValueError('Recording exceeds 24 MiB')
                enough_for(p,len(chunk)+8192)
                total+=len(chunk);digest.update(chunk);f.write(chunk)
        if not total or declared is not None and total!=int(declared):
            raise ValueError('Recording length changed during upload')
        with file.open('rb') as f:head=f.read(32)
        webm=head.startswith(b'\x1aE\xdf\xa3')
        if not (head[4:8]==b'ftyp' or webm):raise ValueError('Unsupported video container')
        container=['-f','matroska'] if webm else ['-f','mov','-enable_drefs','0','-use_absolute_path','0']
        args=[tool('ffprobe'),'-v','error','-protocol_whitelist','file,pipe',
              '-max_alloc','100663296','-analyzeduration','6000000','-probesize','2097152',
              *container,'-show_entries','format=duration,format_name:stream=codec_type,codec_name,width,height',
              '-of','json',str(file)]
        data=subprocess.check_output(args,timeout=9)
        info=json.loads(data);video=next((s for s in info.get('streams',[]) if s.get('codec_type')=='video'),{});duration=float(info.get('format',{}).get('duration',0))
        if video.get('codec_name') not in ('h264','hevc','vp8','vp9','av1') or not 64<=int(video.get('width') or 0)<=4096 or not 64<=int(video.get('height') or 0)<=4096 or not 1<=duration<=150:
            raise ValueError('Need a readable 1–150 second recording, up to 4096 px')
        m=dict(schema=SCHEMA,storageClass=STORE,copyOnly=True,id=key,did=did,created=utc(),source='user-provided-recording',
               role=role,verifiedBusinessResult=False,duration=round(duration,3),bytes=total,sha256=digest.hexdigest(),
               mediaType='video/webm' if webm else 'video/mp4',probe=video)
        if file.stat().st_size!=total or sha(file)!=m['sha256']:raise ValueError('Recording copy changed during intake')
        enough_for(p,8192)
        with secure(p,'receipt.json').open('x',encoding='utf8') as out:
            json.dump(m,out,ensure_ascii=True,sort_keys=True)
        return m
    except Exception:
        # These are this request's two newly allocated files, not the user's
        # source and never any earlier recording IDs.
        for n in ('original.media','receipt.json'):
            item=secure(p,n)
            if item.exists():item.unlink()
        p.rmdir()
        raise


def video(did,key):
    record_id(did)
    return _reference(did,key,check_hash=True)
