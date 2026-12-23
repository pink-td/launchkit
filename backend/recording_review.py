"""Bounded local review for a user-picked recording. Never change blind artifacts."""
import json,os,re,subprocess,sys
from backend.core import ROOT,DATA,utc,save
from backend import evidence_reel as E
from backend import supplement
from tools.job_storage import writable_media
from tools.process_temp import scoped_env

def target(did,key):
    path,m=supplement.video(did,key)
    return E.secure(path.parent,'assessment.json'),m

def require_writable(did,key):
    path,meta=target(did,key)
    if not writable_media(path):
        raise ValueError('Previous-volume recording is read-only; add a recording to this Studio copy for a new assessment.')
    return path,meta

def status(did,key):
    path,meta=target(did,key)
    if path.is_file():
        doc=E.read(path,220000)
        if doc.get('did')==did and doc.get('key')==key and doc.get('originalSha256')==meta['sha256']:
            return {**doc,'readOnly':not writable_media(path)}
        raise ValueError('Stored assessment identity mismatch')
    return dict(did=did,key=key,originalSha256=meta['sha256'],state='not_checked',commercialApproved=False,readOnly=not writable_media(path))

def save_state(did,key,d):
    path,meta=require_writable(did,key)
    d={**d,'did':did,'key':key,'originalSha256':meta['sha256'],'updated':utc(),'commercialApproved':False}
    save(path,d)
    return d

def run(did,key,mode):
    old=status(did,key);old.pop('error',None)
    old.update(state='running',operation=mode);save_state(did,key,old)
    env={**scoped_env(),'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONUTF8':'1'}
    try:
        if mode=='compare':
            c=[sys.executable,'-ISB',str(E.secure(ROOT,'tools','recording_match.py')),'--diagnosis-id',did,'--recording-id',key]
            p=subprocess.run(c,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,timeout=145,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            check=json.loads(p.stdout.decode('utf8','replace').splitlines()[-1])
            if check.get('id')!=key or check.get('did')!=did or check.get('sha256')!=old['originalSha256'] or check.get('automaticProof') is not False or check.get('filmPass') is not False:
                raise ValueError('Review did not bind both media sources')
            old.update(state='reviewed',match=check)
        elif mode=='cut':
            check=old.get('match') or {}
            if check.get('status')!='matched' or check.get('manualReviewRequired') is not True:raise ValueError('No matched movement available to choose')
            c=[sys.executable,'-B','-S','-m','backend.product_campaign',did,key]
            p=subprocess.run(c,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,timeout=550,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            obj=json.loads(p.stdout.decode('utf8','replace').splitlines()[-1])
            if p.returncode:raise ValueError(str(obj.get('error','operator_edit_failed'))[:160])
            rid=obj.get('id')
            if not re.fullmatch('[0-9a-f]{16}',str(rid)):raise ValueError('Wrong output identity')
            pack=E.read(E.secure(DATA,'reels',rid,'review.json'));used=pack.get('operatorSupplement') or {}
            if (pack.get('source')!=did or pack.get('releaseApproved') is not False or pack.get('automaticFirstPass') is not False or
                used.get('recordingId')!=key or used.get('sha256')!=old['originalSha256'] or used.get('automaticProof') is not False):
                raise ValueError('Assisted edit receipt identity mismatch')
            old.update(state='assisted_edit_ready',assistedCandidate=rid,originalCandidateUnchanged=True)
        else:raise ValueError('Unknown recording review operation')
    except Exception as exc:old.update(state='blocked',error=str(exc)[:175])
    return save_state(did,key,old)
