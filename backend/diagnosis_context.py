"""Read-only, bounded context for retrying a pinned GitHub diagnosis."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import zipfile

from tools.job_storage import archive_path, is_separate, job_dir

ROOT = Path(__file__).resolve().parents[1]
IDENT = re.compile(r'diag-[0-9a-f]{18}')
SHA = re.compile(r'[a-f0-9]{64}')
REV = re.compile(r'[a-f0-9]{40}')
REPO = re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}')
CODE = re.compile(r'[a-z0-9_-]{1,130}')
ARCHIVE = re.compile(r'[A-Za-z0-9_-]{1,90}\.zip')
NARRATIVE = re.compile(r'narrative(?:-attempt-[0-9a-f]{12})?')
JSON_LIMIT = 1_500_000
ARCHIVE_LIMIT = 48 * 1024**2
CLIP_LIMIT = 48 * 1024**2
CAPTURE_STAGES = {'capture','result','action','startup'}
POST_CAPTURE = {'director','edit','screening','delivery'}


def _validated(pattern, value):
    return value if isinstance(value,str) and pattern.fullmatch(value) else None


def _safe(base, *pieces):
    p=base.joinpath(*pieces)
    if not p.is_relative_to(base) or p.resolve()!=p or base.resolve()!=base:
        raise ValueError('nonlocal diagnosis evidence')
    for part in (p,*p.parents):
        if part.is_symlink() or getattr(part,'is_junction',lambda:False)():
            raise ValueError('linked diagnosis evidence')
        if part==base:break
    return p


def _read(path):
    with path.open('rb') as f:
        raw=f.read(JSON_LIMIT+1)
    if not raw or len(raw)>JSON_LIMIT:
        return None,None
    obj=json.loads(raw.decode('utf-8-sig'))
    return (obj,hashlib.sha256(raw).hexdigest()) if isinstance(obj,dict) else (None,None)


def _digest(path,limit):
    if not path.is_file() or not 0<path.stat().st_size<=limit:
        return None
    h=hashlib.sha256();total=0
    with path.open('rb') as f:
        while block:=f.read(128*1024):
            total+=len(block)
            if total>limit:return None
            h.update(block)
    return h.hexdigest() if total else None


def _matches(path,want,limit):
    return bool(_validated(SHA,want) and _digest(path,limit)==want)


def _numeric(x):
    return type(x) in (int,float) and math.isfinite(x)


def _frames(path,count):
    with zipfile.ZipFile(path) as f:
        members=f.infolist()
        names={z.filename for z in members}
        n=len(members)
        return (2<=n<=135 and (count is None or n==count) and
                names=={f'{i}.jpg' for i in range(n)} and
                all(z.compress_type==zipfile.ZIP_STORED and not z.flag_bits & 1 and
                    80<=z.file_size<=3_500_000 and z.compress_size==z.file_size for z in members) and
                sum(z.file_size for z in members)<=48*1024**2)


def _source(obj,out,id_key):
    return obj.get(id_key)==out['id'] and all(obj.get(k)==out[k] for k in ('repo','revision','archiveSha256'))


def _seeds(base,gate):
    evidence=gate.get('evidence')
    if not isinstance(evidence,list) or len(evidence)>12:
        return 0
    counted=set()
    for item in evidence[:2]:
        try:
            name=item.get('file')
            if name not in ('take00.clip','take01.clip') or name in counted or type(item.get('pixels')) is not int or item['pixels']<=0:
                continue
            stem=name[:-5]
            proofs=item.get('negativeAndReplay')
            if not isinstance(proofs,dict) or set(proofs)!= {'control','replay'}:
                continue
            if not all(isinstance(proofs[k],dict) and proofs[k].get('file')==stem+'-'+k+'.jpg' and
                       _matches(_safe(base,proofs[k]['file']),proofs[k].get('sha256'),3_500_000)
                       for k in proofs):
                continue
            clip=_safe(base,name)
            if _matches(clip,item.get('sha256'),CLIP_LIMIT) and _frames(clip,None):
                counted.add(name)
        except (AttributeError,KeyError,OSError,TypeError,ValueError,zipfile.BadZipFile):
            continue
    return len(counted)


def _saved(base,doc,out,trial_hash,runner):
    name=_validated(NARRATIVE,doc.get('narrativeDir') or 'narrative')
    if not name:return 0
    nar_base=_safe(base,name)
    obj,digest=_read(_safe(nar_base,'narrative.json'))
    if (not obj or obj.get('schema')!='launchkit.narrative_capture/v1' or
        obj.get('status') not in ('partial','verified') or obj.get('sameSession') is not True or
        not _source(obj,out,'id') or obj.get('trialSha256')!=trial_hash or
        obj.get('trialRunnerSha256')!=runner or
        (doc.get('narrativeSha256') is not None and doc['narrativeSha256']!=digest)):
        return 0
    clip=obj.get('clip')
    steps=obj.get('steps')
    if not isinstance(clip,dict) or clip.get('file')!='take00.clip' or not isinstance(steps,list) or not 1<=len(steps)<=3:
        return 0
    times,seconds=clip.get('times'),clip.get('seconds')
    if (not isinstance(times,list) or not isinstance(seconds,list) or not 2<=len(times)==len(seconds)<=135 or
        not all(_numeric(x) for x in times+seconds) or times[0]!=0 or times[-1]!=1 or seconds[0]!=0 or
        not all(a<b for a,b in zip(times,times[1:])) or not all(a<b for a,b in zip(seconds,seconds[1:])) or
        not all(abs(a-b/seconds[-1])<.0015 for a,b in zip(times,seconds))):
        return 0
    take=_safe(nar_base,'take00.clip')
    if not _matches(take,clip.get('sha256'),CLIP_LIMIT) or not _frames(take,len(times)):
        return 0
    end_prior=-1
    for i,step in enumerate(steps):
        if not isinstance(step,dict) or type(step.get('id')) is not int or step['id']!=i:
            return 0
        keys=('beginFrameIndex','resultFrameIndex','endFrameIndex')
        idx=[step.get(k) for k in keys]
        if (any(type(k) is not int for k in idx) or not 0<=idx[0]<idx[1]<=idx[2]<len(seconds) or
            idx[0]<end_prior or not all(_numeric(step.get(k)) and abs(seconds[j]-step[k])<=.015
            for j,k in zip(idx,('beginSec','resultSec','endSec')))):
            return 0
        from tools.single_outcome_story import negative_witness
        proof=step.get('proof')
        if (not isinstance(proof,dict) or type(proof.get('independentReplays')) is not int or
            proof['independentReplays']<2 or not negative_witness(proof,step.get('resultKind')) or
            type(step.get('rawCDPFrames')) is not int or step['rawCDPFrames']<1 or
            type(step.get('pixels')) is not int or step['pixels']<=0):
            return 0
        end_prior=idx[2]
    return len(steps)


def context(did):
    """Project only source binding and usable-stage counts; never start or repair a job."""
    did=_validated(IDENT,did)
    out=dict(schema='launchkit.diagnosis_context/v1',id=did,repo=None,revision=None,archiveSha256=None,
             stage=None,reason=None,archiveBound=False,gateBound=False,nativeSeedCount=0,savedSegments=0,
             resumeMode='not-available')
    if not did:
        return out
    try:
        doc,_=_read(_safe(ROOT,'workbench','diagnoses',did+'.json'))
    except (OSError,ValueError,TypeError):
        return out
    if not doc or doc.get('id')!=did or doc.get('schema')!='studio/public-github-diagnosis/v1':
        return out
    out.update(repo=_validated(REPO,doc.get('repo')),revision=_validated(REV,doc.get('revision')),
               archiveSha256=_validated(SHA,doc.get('archiveSha256')),stage=_validated(CODE,doc.get('stage')),
               reason=_validated(CODE,doc.get('reason')))
    if doc.get('status') in ('candidate','author_candidate'):
        out['resumeMode']='not-required'
    if not out['repo'] or not out['revision']:
        return out
    if not out['archiveSha256']:
        if (doc.get('status') in ('partial','failed') and out['stage']=='download' and
            not doc.get('archiveSha256') and doc.get('recoveryMode')!='author-browser-release'):
            out['resumeMode']='redownload-pinned'
        return out
    try:
        name=_validated(ARCHIVE,doc.get('archiveName') or out['archiveSha256']+'.zip')
        if name:
            out['archiveBound']=_matches(archive_path(name),out['archiveSha256'],ARCHIVE_LIMIT)
    except (OSError,TypeError,ValueError):
        pass
    base=gate=None; gate_sha=runner=None; current=False; separate=True
    try:
        base=job_dir(did)
        separate=is_separate(base)
        expected=_validated(SHA,doc.get('receiptSha256'))
        if expected:
            gate,gate_sha=_read(_safe(base,'trial.json'))
            if (gate and gate_sha==expected and _source(gate,out,'runId') and
                gate.get('schema')=='launchkit.offline_trial/v1' and gate.get('status') in ('verified','failed')):
                runner=_validated(SHA,gate.get('runnerSha256'))
                out['gateBound']=bool(runner and runner==doc.get('runnerSha256'))
                if out['gateBound'] and gate.get('status')=='verified':
                    current=_matches(_safe(ROOT,'tools','offline_trial.py'),runner,4*1024**2)
                    out['nativeSeedCount']=_seeds(base,gate)
                    out['savedSegments']=_saved(base,doc,out,gate_sha,runner)
    except (OSError,ValueError,TypeError,zipfile.BadZipFile):
        pass
    if (out['resumeMode']=='not-required' or doc.get('recoveryMode')=='author-browser-release' or
        doc.get('status') not in ('partial','failed') or not out['archiveBound']):
        return out
    eligible=(out['gateBound'] and not separate and doc.get('singleActionVerified') is True and
              gate.get('status')=='verified' and out['nativeSeedCount']>0)
    stage=out['stage']
    if eligible and stage in POST_CAPTURE:
        out['resumeMode']='recheck-saved-film'
    elif eligible and current and stage in CAPTURE_STAGES:
        retries=doc.get('captureRetries',0)
        if type(retries) is not int or retries<0:
            return out
        out['resumeMode']='capture-retries-exhausted' if stage in CAPTURE_STAGES and retries>=2 else 'reuse-verified-stage'
    else:
        out['resumeMode']='replay-pinned-archive'
    return out
