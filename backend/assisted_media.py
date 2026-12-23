"""Human-opted edit source. Evidence from user media never certifies a business outcome."""
from __future__ import annotations
import hashlib,io,math,re,shutil,subprocess,zipfile
from pathlib import Path
from PIL import Image
from backend import evidence_reel as E
from backend.core import DATA,ROOT
from backend.supplement import video
from backend.cinema.frame_check import compare

def checked_match(did,key,nar,rows):
    from tools.recording_match import match_job
    report=match_job(did,key)
    if (report.get('source')!='user-provided-recording' or report.get('status')!='matched' or
        report.get('automaticProof') is not False or report.get('filmPass') is not False or report.get('manualReviewRequired') is not True):
        raise ValueError('User footage is not eligible for a separate assisted edit: '+str(report.get('reason'))[:88])
    idx=report.get('matchedStep')
    if type(idx) is not int or not 0<=idx<len(rows):raise ValueError('Matched action is not in this two-outcome film')
    path,meta=video(did,key);ref=(report.get('evidence') or {}).get('reference') or {}
    if (report.get('sha256')!=E.sha(path) or ref.get('narrativeSha256')!=E.sha(E.secure(nar,'narrative.json')) or
            rows[idx]['hash']!=ref.get('nativeClipSha256') or list(rows[idx]['resultROI'])!=list(ref.get('resultROI') or [])):
        raise ValueError('Native reference or selected recording identity changed')
    return report,meta,path

def _crop(image,coords):
    x,y,w,h=coords;W,H=image.size
    return image.crop((max(0,math.floor((x-w/2)*W)-3),max(0,math.floor((y-h/2)*H)-3),min(W,math.ceil((x+w/2)*W)+3),min(H,math.ceil((y+h/2)*H)+3)))

def render_sources(work,nar,rows,report,meta,path):
    i=report['matchedStep'];ref=report['evidence']['reference'];row=rows[i]
    lo,peak,hi=(float(report[k]) for k in ('startSec','resultSec','endSec'))
    hi=min(hi,peak+.45)
    if not all(math.isfinite(x) for x in (lo,peak,hi)) or not 0<=lo<peak<=hi<=meta['duration']+.16 or not .45<=hi-lo<=9:
        raise ValueError('Selected action has no safely bounded authored interval')
    folder=E.secure(work,'footage');folder.mkdir(exist_ok=False)
    basic=E.secure(nar,rows[0]['file']);original=E.secure(folder,'automatic.clip')
    if E.sha(basic)!=rows[0]['hash']:raise ValueError('Original recording changed')
    shutil.copyfile(basic,original)
    if E.sha(original)!=rows[0]['hash']:raise ValueError('Native clip stage checksum mismatch')
    src=E.secure(folder,'local-%03d.jpg')
    cmd=[E.tool('ffmpeg'),'-nostdin','-v','error','-protocol_whitelist','file,pipe','-max_alloc','100663296','-ss',f'{lo:.4f}','-i',str(path),'-t',f'{hi-lo:.4f}','-map','0:v:0','-an','-sn','-dn','-filter_threads','1','-vf','fps=12,scale=1600:1000:flags=bicubic,setsar=1','-frames:v','110','-threads','1','-q:v','2',str(src)]
    subprocess.run(cmd,timeout=42,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    frames=sorted(folder.glob('local-*.jpg'))
    if not 5<=len(frames)<=110 or sum(f.stat().st_size for f in frames)>32*1024**2:raise ValueError('Supplied movement could not be safely decoded')
    if any(not re.fullmatch('local-[0-9]{3}\\.jpg',f.name) or f.resolve()!=f for f in frames):raise ValueError('Unexpected local decoded frame path')
    if E.sha(path)!=meta['sha256']:raise ValueError('User recording changed during decoding')
    metrics={}
    with zipfile.ZipFile(original) as z:
        for name,fr,idx in (('before',frames[0],ref['beforeFrameIndex']),('result',frames[-1],ref['resultFrameIndex'])):
            with Image.open(io.BytesIO(z.read(str(idx)+'.jpg'))) as baseline,Image.open(fr) as current:
                if baseline.size!=(1600,1000) or current.size!=baseline.size:raise ValueError('Supplement not aligned to native viewport')
                metrics[name]=compare(_crop(baseline,row['resultROI']),_crop(current,row['resultROI']))
    reel=E.secure(folder,'operator.clip')
    with zipfile.ZipFile(reel,'x',compression=zipfile.ZIP_STORED) as z:
        for j,f in enumerate(frames):z.write(f,str(j)+'.jpg')
    digest=E.sha(reel);out=[dict(r,file=original.name,mediaSource='automatic_native_capture') for r in rows]
    out[i].update(file=reel.name,hash=digest,times=[round(j/(len(frames)-1),7) for j in range(len(frames))],
                  sourceRange=[0.,1.],sourceFrames=[0,len(frames)-1],sourceClock=None,mediaSource='operator_recording_matched_to_verified_step')
    receipt=dict(source='user-provided-recording',role=meta['role'],operatorPicked=True,recordingId=meta['id'],sha256=meta['sha256'],
                 matchedStep=i,nativeReferenceSha256=ref['nativeClipSha256'],startSec=lo,resultSec=peak,endSec=hi,
                 matchedReceipt=report,sourceClipSha256=digest,decodedFrameCount=len(frames),sourceVsNative=metrics,
                 automaticProof=False,sourceAuthenticityProved=False,continuity='Cuts combine separate sessions; the operator footage is not part of the automatic recording.')
    return folder,out,receipt
