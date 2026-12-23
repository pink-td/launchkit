"""Authenticated acceptance handoff for one verified temporary render.

Never browses render scratch. A tiny receipt, not a derived video, lives in the
copy's acceptance directory. Only a registered package may be served on loopback.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import shutil
import threading
from datetime import datetime, timezone

from backend import evidence_reel as E
from backend.core import DATA

FILES={"film.mp4":55*1024*1024,"review.json":1_500_000,"poster.jpg":2_000_000,"contact.jpg":4_000_000}
SCHEMA="studio/staged-preview/v1"
STATUS="temporary-preview-not-archived"
SCRATCH=Path("D:/StudioDot-Render-20261223-PM")
HEX=re.compile(r"[0-9a-f]{64}")
RID=re.compile(r"[0-9a-f]{16}")
DID=re.compile(r"diag-[0-9a-f]{18}")
NAM=re.compile(r"narrative(?:-attempt-[0-9a-f]{12})?")
REPO=re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
LOCK=threading.RLock()


def _require(allowed,message):
    if not allowed:
        raise ValueError(message)


def _matches(r,s):
    return isinstance(s,str) and bool(r.fullmatch(s))


def _num(x,lo,hi):
    return type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi


def _safe(base,*names):
    p=E.secure(base,*names)
    if p.is_symlink() or getattr(p,"is_junction",lambda:False)():
        raise ValueError("Staged media links are not accepted")
    return p


def _ready(rid,*,writable=False):
    _require(_matches(RID,rid),"Invalid temporary preview")
    local=E.scratch_root(create=False)
    primary=_safe(local,"ready-"+rid)
    if writable:
        _require(primary.is_dir(),"No new copy-owned temporary preview")
        return primary
    from tools.media_workspace import render_scratch
    try:legacy=render_scratch()
    except (ValueError,OSError,TypeError):legacy=None
    prior=_safe(legacy,"ready-"+rid) if legacy==SCRATCH else None
    if primary.exists():
        _require(primary.is_dir() and not (prior and prior.exists()),"Ambiguous temporary preview identity")
        return primary
    _require(prior is not None and prior.is_dir(),"Temporary preview no longer available")
    return prior


def _receipt(rid):
    _require(_matches(RID,rid),"Invalid temporary preview")
    return _safe(DATA,"acceptance","staged-"+rid+".json")


def _read(path,cap):
    x=E.read(path,cap)
    _require(isinstance(x,dict),"Malformed temporary proof")
    return x


def _file(folder,name):
    _require(name in FILES,"Unknown staged media asset")
    p=_safe(folder,name)
    size=p.stat().st_size if p.is_file() else 0
    _require(1<=size<=FILES[name],"Unqualified staged media asset")
    return p,size


def _check_media(ready):
    manifest,size=_file(ready,"review.json")
    m=_read(manifest,FILES["review.json"])
    rid=ready.name[6:];sha=m.get("sha256");did=m.get("source")
    _require(m.get("schema")=="studio/native-campaign/v1" and m.get("id")==rid and _matches(DID,did)
             and m.get("provenance")=="native-github-single-session" and m.get("technicalCandidate") is True
             and m.get("releaseApproved") is False and not m.get("operatorSupplement")
             and m.get("continuity")=="one recorded application session",
             "Not an automatically recorded native campaign preview")
    repo,rev,archive=m.get("repo"),m.get("revision"),m.get("archiveSha256")
    _require(_matches(REPO,repo) and ".." not in repo and _matches(re.compile(r"[a-f0-9]{40}"),rev)
             and _matches(HEX,archive) and _matches(HEX,sha) and _num(m.get("duration"),15,30),
             "Invalid pinned preview identity")
    official="https://codeload.github.com/"+repo+"/zip/"+rev
    parent=_read(_safe(DATA,"diagnoses",did+".json"),300_000)
    _require(parent.get("schema")=="studio/public-github-diagnosis/v1" and parent.get("id")==did
             and parent.get("sourceClass")=="public-github" and parent.get("officialSource")==official
             and parent.get("singleActionVerified") is True
             and all(parent.get(k)==m.get(k) for k in ("repo","revision","archiveSha256")),
             "Parent diagnosis does not match the fixed public snapshot")
    from tools.job_storage import job_dir
    folder=job_dir(did)
    expect_name=parent.get("narrativeDir") or "narrative"
    _require(_matches(NAM,expect_name),"Unexpected narrative reference")
    trial=_safe(folder,"trial.json")
    narration=_safe(folder,expect_name,"narrative.json")
    t=_read(trial,1_000_000);n=_read(narration,1_200_000)
    th,nh=E.sha(trial),E.sha(narration)
    _require(t.get("schema")=="launchkit.offline_trial/v1" and t.get("runId")==did and t.get("status")=="verified"
             and t.get("filmPass") is False and t.get("offline") is True
             and n.get("schema")=="launchkit.narrative_capture/v1" and n.get("id")==did and n.get("status")=="verified"
             and n.get("sameSession") is True and n.get("trialSha256")==th
             and m.get("trialSha256")==th and m.get("narrativeSha256")==nh
             and parent.get("receiptSha256")==th and parent.get("narrativeSha256")==nh
             and all(t.get(k)==n.get(k)==m.get(k) for k in ("repo","revision","archiveSha256")),
             "Preview receipt differs from the same-job browser evidence")
    val=n.get("validation") or {};steps=n.get("steps") or []
    _require(isinstance(val,dict) and all(val.get(k) is True for k in (
                "recordedActionsKeptOneBrowserSession","twoDistinctLinkedResults","negativeMatchedForEveryMilestone",
                "hasNativeIntermediateFramesForEveryMilestone","approvedForFinalEncoder"))
             and isinstance(steps,list) and len(steps)>=2 and all(isinstance(s,dict) and bool(s.get("visibleResult"))
                and isinstance(s.get("proof"),dict) and s["proof"].get("independentReplays")==2 for s in steps[:2]),
             "Native outcomes did not pass the same-session proof gate")
    clip=n.get("clip") or {};clip_id=clip.get("sha256")
    _require(_matches(HEX,clip_id) and m.get("sourceClipSha256")==clip_id and clip.get("file")=="take00.clip",
             "Unqualified original recording")
    source=_safe(folder,expect_name,"take00.clip")
    _require(source.is_file() and 1<=source.stat().st_size<=30_000_000 and E.sha(source)==clip_id,
             "Original recording is absent or changed")
    native=(n.get("resultFrame") or {})
    _require(native.get("file")=="native-result.jpg" and _matches(HEX,native.get("sha256")),
             "Native result image is not bound")
    original=_safe(folder,expect_name,"native-result.jpg")
    _require(original.is_file() and 1<=original.stat().st_size<=3_500_000 and E.sha(original)==native["sha256"],
             "Native result image is absent or changed")
    streams=m.get("streams") or []
    _require(isinstance(streams,list) and len(streams)==2 and all(isinstance(s,dict) for s in streams),
             "Unexpected encoded tracks")
    video=next((v for v in streams if v.get("codec_type")=="video"),{})
    audio=next((v for v in streams if v.get("codec_type")=="audio"),{})
    _require((video.get("codec_name"),video.get("width"),video.get("height"))==("h264",1920,1080)
             and audio.get("codec_name")=="aac","Temporary candidate is not validated 1080p H.264/AAC")
    checks=(m.get("cut") or {}).get("nativeDecodedChecks") or []
    _require(isinstance(checks,list) and 4<=len(checks)<=32 and all(isinstance(c,dict) for c in checks),
             "Encoded native result checks are missing")
    by_scene={}
    for c in checks:
        if c.get("verificationRole"):continue
        region=c.get("screenROI");tim=c.get("seconds")
        _require(isinstance(region,list) and len(region)==4 and all(type(v) is int for v in region)
                 and 0<=region[0]<region[0]+region[2]<=1920 and 0<=region[1]<region[1]+region[3]<=1080
                 and c.get("sourceSha256")==clip_id and _matches(HEX,c.get("decodedPatchSha256"))
                 and _num(c.get("correlation"),.85,1) and _num(tim,0,m["duration"])
                 and type(c.get("scene")) is int and type(c.get("frame")) is int,
                 "Encoded native result proof did not bind the underlying frame")
        by_scene.setdefault(c["scene"],set()).add(c["frame"])
    _require(sum(len(frames)>=2 for frames in by_scene.values())>=2,"Need two originals with two encoded checks each")
    return m,th,nh


def _public(d):
    keys=("id","source","repo","revision","archiveSha256","duration","bytes","sha256","registeredAt")
    return {**{k:d[k] for k in keys},"status":STATUS,"releaseApproved":False,
            "technicalCandidate":True,"permanentlySaved":False}


def _registered(rid):
    rec=_read(_receipt(rid),9500)
    _require(rec.get("schema")==SCHEMA and rec.get("id")==rid and rec.get("status")==STATUS
             and rec.get("releaseApproved") is False and rec.get("permanentlySaved") is False,
             "Invalid or unregistered temporary preview")
    return rec


def register(rid):
    """Bind one ready package and write its small independent local receipt."""
    with LOCK:
        ready=_ready(rid,writable=True);p=_receipt(rid)
        m,th,nh=_check_media(ready)
        assets={}
        for n in FILES:
            path,size=_file(ready,n)
            assets[n]={"bytes":size,"sha256":E.sha(path)}
        _require(assets["film.mp4"]=={"bytes":m.get("bytes"),"sha256":m.get("sha256")},
                 "Encoded film size or hash does not match its certified package")
        # Verify the same reviewed manifest is still bound before publication.
        manifest,_=_file(ready,"review.json")
        _require(_read(manifest,FILES["review.json"])==m,"The preview manifest changed while registering")
        if p.is_file():
            old=_registered(rid)
            _require(old.get("assets")==assets and old.get("trialSha256")==th and old.get("narrativeSha256")==nh,
                     "Temp candidate identity already registered with different evidence")
            return _public(old)
        p.parent.mkdir(exist_ok=True)
        _require(shutil.disk_usage(p.parent).free>=E.MIN_FREE+16*1024,"Keep the C-drive reserve; cannot register preview")
        now=datetime.now(timezone.utc).isoformat()
        rec=dict(schema=SCHEMA,status=STATUS,releaseApproved=False,permanentlySaved=False,registeredAt=now,
                 trialSha256=th,narrativeSha256=nh,assets=assets,
                 **{k:m[k] for k in ("id","source","repo","revision","archiveSha256","duration","bytes","sha256")})
        data=json.dumps(rec,ensure_ascii=True,indent=2)
        _require(len(data)<=7500,"Temporary receipt too large")
        with p.open("x",encoding="utf8") as f:f.write(data)
        return _public(rec)


def asset(rid,name):
    """Return exactly one registered path; never returns scratch directory names."""
    try:
        _require(isinstance(name,str) and name in FILES,"Unknown staged media asset")
        rec=_registered(rid);root=_ready(rid)
        manifest,n=_file(root,"review.json")
        records=rec.get("assets") or {}
        _require(records.get("review.json")=={"bytes":n,"sha256":E.sha(manifest)}
                 and records.get("film.mp4")=={"bytes":rec["bytes"],"sha256":rec["sha256"]},
                 "Registered staged package was altered")
        p,sz=_file(root,name)
        _require(records.get(name)=={"bytes":sz,"sha256":E.sha(p)},
                 "Registered staged media was altered")
        return p
    except (OSError,KeyError,TypeError):
        raise ValueError("Registered preview is unavailable") from None


def list_registered():
    """List small acceptance receipts, not arbitrary render scratch entries."""
    accepted=_safe(DATA,"acceptance")
    if not accepted.is_dir():return []
    out=[]
    for p in sorted(accepted.glob("staged-*.json"),key=lambda p:p.name)[:240]:
        rid=p.stem[7:]
        try:
            rec=_registered(rid)
            ready=_ready(rid)
            film,n=_file(ready,"film.mp4")
            if n!=rec["bytes"]:continue
            manifest,m=_file(ready,"review.json")
            if rec["assets"]["review.json"]!={"bytes":m,"sha256":E.sha(manifest)}:continue
            out.append(_public(rec))
        except (ValueError,OSError,KeyError,TypeError):
            continue
    return sorted(out,key=lambda d:d["registeredAt"],reverse=True)

def archive_registered(rid):
    """Permanently save a registered film without deleting its temporary master."""
    with LOCK:
        rec=_registered(rid);ready=_ready(rid);manifest,th,nh=_check_media(ready)
        _require(rec['trialSha256']==th and rec['narrativeSha256']==nh,'Source receipt no longer matches')
        final=E.secure(DATA,'reels',rid)
        if final.exists():
            m=E.read(E.secure(final,'review.json'))
            _require(m['sha256']==manifest['sha256']==E.sha(E.secure(final,'film.mp4')),'Existing permanent film does not match')
            return {'id':rid,'permanentlySaved':True,'sha256':m['sha256'],'source':m['source'],'retainedTemporaryMaster':True}
        assets={name:asset(rid,name) for name in FILES}
        total=sum(p.stat().st_size for p in assets.values());reserve=E.MIN_FREE+4*1024*1024
        _require(shutil.disk_usage(final.parent).free>=reserve+total,'空间不足，暂时无法正式归档；母版仍可在本机原位播放。')
        import tempfile
        with tempfile.TemporaryDirectory(prefix='.archive-verified-',dir=final.parent) as raw:
            tmp=E.secure(Path(raw),'finished');tmp.mkdir()
            for name,src in assets.items():
                # Account for host space changes even while the copy is running.
                _require(shutil.disk_usage(final.parent).free>=reserve+src.stat().st_size,'归档时空间下降，已保留原母版。')
                dst=E.secure(tmp,name);shutil.copyfile(src,dst)
                _require(rec['assets'][name]['sha256']==E.sha(dst),'Permanent copy failed hashing')
            _require(shutil.disk_usage(final.parent).free>=reserve,'归档时系统空间下降，已保留原母版。')
            tmp.replace(final)
        return {'id':rid,'permanentlySaved':True,'sha256':manifest['sha256'],'source':manifest['source'],'retainedTemporaryMaster':True}
