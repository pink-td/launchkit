"""Compare an explicitly attached local recording to already verified native frames.

Only a supplemental review candidate. Matching pictures and time ordering do
not establish the recording's origin, a real performed action, or absence of
editing. No extraction to disk, output movie, network, or automatic proof.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import zipfile

SCHEMA="launchkit.recording_match/v1"
BASE=Path(__file__).resolve().parents[1]
SAMPLE_W,SAMPLE_H,HZ=400,250,4
MAX_SECONDS=150
MAX_RECORDING=24*1024*1024
MAX_CLIP=30*1024*1024
CAP_IMAGE=3_500_000
ROLES={"context","action","result"}
HEX=re.compile(r"^[a-f0-9]{64}$")

class Reject(ValueError):
    def __init__(self, reason):
        self.reason=reason
        super().__init__(reason)


def stamp(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle,"sha256").hexdigest()


def shape(value):
    if not isinstance(value,(list,tuple)) or len(value)!=4:
        raise Reject("reference_result_region_missing")
    if not all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=1 for v in value):
        raise Reject("reference_result_region_missing")
    cx,cy,w,h=value
    if min(w,h)<=0 or cx-w/2<-.001 or cy-h/2<-.001 or cx+w/2>1.001 or cy+h/2>1.001:
        raise Reject("reference_result_region_outside_native_frame")
    return cx,cy,w,h


def bounds(roi,pad=0):
    x,y,w,h=shape(roi)
    l=max(0,round((x-w/2)*SAMPLE_W)-pad); r=min(SAMPLE_W,round((x+w/2)*SAMPLE_W)+pad)
    t=max(0,round((y-h/2)*SAMPLE_H)-pad); b=min(SAMPLE_H,round((y+h/2)*SAMPLE_H)+pad)
    return l,t,r,b


def _raster(data):
    import numpy as np
    from PIL import Image
    if not isinstance(data,bytes) or not 40<=len(data)<=CAP_IMAGE:
        raise Reject("reference_native_frame_over_budget")
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format!="JPEG" or im.size!=(1600,1000):
                raise Reject("reference_native_viewport_not_supported")
            im=im.convert("L").resize((SAMPLE_W,SAMPLE_H),Image.Resampling.BOX)
            return np.asarray(im,dtype=np.int16)
    except OSError:
        raise Reject("reference_native_frame_unreadable") from None


def _edges(arr):
    import numpy as np
    x=np.abs(np.diff(arr,axis=1,prepend=arr[:,:1]))
    y=np.abs(np.diff(arr,axis=0,prepend=arr[:1,:]))
    return np.maximum(x,y)


def _ref(pre,post,result_roi,control_roi=None):
    import numpy as np
    before,after=_raster(pre),_raster(post)
    if before.shape!=(SAMPLE_H,SAMPLE_W) or after.shape!=before.shape:
        raise Reject("reference_native_viewport_not_supported")
    a,b,c,d=bounds(result_roi,2)
    if c-a<10 or d-b<5:
        raise Reject("reference_result_too_small_to_match")
    local=np.zeros_like(before,dtype=bool)
    local[b:d,a:c]=True
    delta=np.abs(after-before)
    features=(delta>=29)&local
    if int(features.sum())<22:
        raise Reject("reference_before_and_after_too_similar")
    local_edges=(_edges(before)>20)|(_edges(after)>20)
    in_result=local_edges&local
    if int(in_result.sum())<22:
        raise Reject("reference_result_native_detail_insufficient")
    # Ignore any genuinely changed native area when assessing stable context.
    # Similar pale backgrounds alone are never enough: require stable UI edges.
    context=(delta<=15)&~local
    control=np.zeros_like(context)
    if control_roi:
        try:
            x,y,u,v=bounds(control_roi,3)
            control[y:v,x:u]=True
            context&=~control
        except Reject:
            pass
    context_edges=context&(_edges(before)>17)&(_edges(after)>17)
    if int(context_edges.sum())<160 or int(context.sum())<int(before.size*.60):
        raise Reject("reference_surrounding_native_ui_insufficient")
    return before,after,local,features,in_result,context,context_edges,control


def _measure(frame,reference):
    import numpy as np
    a,b,local,feature,edges,context,context_edges,control=reference
    q=np.asarray(frame,dtype=np.int16)
    if q.shape!=a.shape:
        raise Reject("recording_frame_has_different_viewport")
    da=np.abs(q-a);db=np.abs(q-b)
    ctx=float(da[context].mean())
    ctx_edge=float(da[context_edges].mean())
    ctx_ok=ctx<=7.5 and ctx_edge<=19.5
    u,v=float(da[feature].mean()),float(db[feature].mean())
    edge_a,edge_b=float(da[edges].mean()),float(db[edges].mean())
    wide_a,wide_b=float(da[local].mean()),float(db[local].mean())
    state=None
    if ctx_ok and u<=21 and v-u>=12 and edge_a<=24 and wide_a<=17:state="before"
    if ctx_ok and v<=21 and u-v>=12 and edge_b<=24 and wide_b<=17:state="after"
    continuation={}
    if ctx_ok and state is None and u>13 and v>13:
        # Detect an intermediate actual motion pattern, not a linear crossfade
        # between two still anchors. Projection uses only the target's changed
        # native pixels; signed residuals prevent sizing unknown graphics as an
        # observation of a different result.
        difference=(b-a)[feature].astype("float32")
        fragment=(q-a)[feature].astype("float32")
        denom=float(np.dot(difference,difference))
        mix=float(np.dot(fragment,difference)/denom) if denom else -1.
        residual=float(np.mean(np.abs(fragment-difference*min(1.,max(0.,mix)))))
        local_novel=int(((da>36)&(db>36)&local).sum())
        control_novel=int(((da>36)&(db>36)&control).sum())
        edge_need=max(10,int(feature.sum()*.035))
        enough_novel=local_novel>=edge_need or control_novel>=34
        contrast=float(np.mean(np.abs(difference)))
        if .13<=mix<=.87 and residual>=12 and enough_novel and (u+v)<=contrast*1.14+10 and min(wide_a,wide_b)<38:
            continuation=dict(projection=round(mix,3),nonBlendError=round(residual,3),
                              novelLocal=local_novel,novelControl=control_novel)
    return dict(state=state,contextOk=ctx_ok,uiError=round(ctx,3),edgeUiError=round(ctx_edge,3),
                beforeError=round(u,3),afterError=round(v,3),
                beforeEdge=round(edge_a,3),afterEdge=round(edge_b,3),motion=continuation)


def _holds(observed,state):
    out=[]
    i=0
    while i<len(observed):
        if observed[i]["state"]!=state:
            i+=1
            continue
        j=i+1
        while j<len(observed) and observed[j]["state"]==state:
            j+=1
        if j-i>=2:
            out.append((i,j-1))
        i=j
    return out


def compare_frames(frames,before,after,result_roi,control_roi=None,seconds=None):
    """Pure local comparison of regularly sampled, already decoded frames.

    Anchors require separated holds, and their intervening samples must keep
    the same UI context. Apparent hard cuts or crossfades are only for manual
    inspection. Even a motion candidate does not certify how it was recorded.
    """
    import numpy as np
    if not hasattr(frames,"shape") or len(frames.shape)!=3 or frames.shape[1:]!=(SAMPLE_H,SAMPLE_W):
        raise Reject("recording_frame_has_different_viewport")
    if not 4<=len(frames)<=MAX_SECONDS*HZ+1:
        raise Reject("recording_sampling_budget_or_duration_not_supported")
    rr=_ref(before,after,result_roi,control_roi)
    samples=[_measure(f,rr) for f in frames]
    pre,post=_holds(samples,"before"),_holds(samples,"after")
    diagnostics=dict(sampleRate=HZ,decodedSamples=len(frames),observedBeforeHolds=len(pre),observedAfterHolds=len(post))
    def base(why):
        return dict(status="unmatched",reason=why,evidence=diagnostics,confidence=None,
                    startSec=None,resultSec=None,endSec=None)
    if not pre or not post:
        return base("both_verified_native_states_not_held")
    pairs=[];reverse=False
    for first in pre:
        after_this=next((v for v in post if v[0]>first[1]),None)
        if after_this is None:
            reverse=True
            continue
        second=after_this
        if second[0]-first[1] > 5*HZ:
            continue
        if not all(s["contextOk"] for s in samples[first[1]:second[0]+1]):
            continue
        between=range(first[1]+1,second[0])
        mid=[(n,samples[n]["motion"]) for n in between if samples[n]["motion"]]
        pairs.append((first,second,mid))
    if not pairs:
        return base("after_state_precedes_before" if reverse else "intervening_context_unreliable")
    # Windows that span two otherwise identical replays are not a unique
    # occurrence. Keep only a manual time-range hint instead of guessing.
    complete=[p for p in pairs if p[2]]
    def times(pair):
        first,second,_=pair
        start=max(0,first[1]-3)/HZ
        start=max(start,first[0]/HZ)
        result=second[0]/HZ
        end=min((second[1]+1)/HZ,result+1.5)
        if seconds is not None:end=min(end,seconds)
        return {"startSec":round(start,3),"resultSec":round(result,3),"endSec":round(end,3)}
    if not complete:
        # The same states with no observed action could be two spliced stills.
        r=base("both_anchors_found_but_transition_unverified")
        r["reviewCandidate"]={**times(pairs[0]),"automaticUse":False}
        return r
    if len(pairs)!=1 or len(complete)!=1:
        r=base("multiple_indistinguishable_occurrences")
        r["reviewCandidate"]={**times(complete[0]),"automaticUse":False}
        return r
    if len(pre)>1 or len(post)>1:
        r=base("non_unique_recording_order")
        r["reviewCandidate"]={**times(complete[0]),"automaticUse":False}
        return r
    chosen=complete[0]
    first,second,mid=chosen
    # Within the proposed range, backwards motion or return to a source state
    # invalidates the tested ordering instead of being hidden in a loose cut.
    progress=[v["projection"] for _,v in mid]
    if any(p+.18<q for q,p in zip(progress,progress[1:])):
        r=base("intermediate_motion_does_not_follow_native_result_order")
        r["reviewCandidate"]={**times(chosen),"automaticUse":False}
        return r
    selected=[samples[i]["beforeError"] for i in range(first[0],first[1]+1)]
    selected+=[samples[i]["afterError"] for i in range(second[0],second[1]+1)]
    average=float(np.median(selected))
    diagnostics.update(beforeHeldSamples=first[1]-first[0]+1,afterHeldSamples=second[1]-second[0]+1,
                       anchorError=round(average,3),motionSamples=[{"atSec":i/HZ,**item} for i,item in mid[:5]],
                       dimensions=[SAMPLE_W,SAMPLE_H],replayOrEditingNotExcluded=True)
    density=min(1.,len(mid)/2)
    confidence=round(min(.95,max(.52,.66+(.20*density)-average*.010)),3)
    return dict(status="matched",reason="native_states_and_intervening_visual_motion_match_for_manual_review",
                confidence=confidence,evidence=diagnostics,**times(chosen))


def decode_video(path, tool, width, height, duration):
    """Decode only a bounded local ISO BMFF input. External track references off."""
    import numpy as np
    from tools.process_temp import scoped_env
    if (type(width) is not int or type(height) is not int or
            not 64<=width<=4096 or not 64<=height<=4096 or abs(width/height-1.6)>.025 or
            type(duration) not in (int,float) or not math.isfinite(duration) or not 1<=duration<=MAX_SECONDS):
        raise Reject("recording_is_not_the_same_unobstructed_viewport_scale")
    count=min(MAX_SECONDS*HZ+1,math.ceil(duration*HZ)+1)
    with path.open("rb") as f:
        if f.read(12)[4:8]!=b"ftyp":
            raise Reject("only_local_mp4_container_can_be_matched")
    cmd=[str(tool),"-hide_banner","-nostdin","-loglevel","error","-protocol_whitelist","file,pipe",
         "-max_alloc","100663296","-threads","2","-filter_threads","1","-max_pixels","16777216",
         "-analyzeduration","6000000","-probesize","2097152","-f","mov",
         "-use_absolute_path","0","-enable_drefs","0","-noautorotate","-i",str(path),
         "-map","0:v:0","-an","-sn","-dn","-vf",
         f"fps={HZ}:start_time=0,scale={SAMPLE_W}:{SAMPLE_H}:flags=area,format=gray",
         "-frames:v",str(count),"-pix_fmt","gray","-f","rawvideo","pipe:1"]
    try:
        p=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         env=scoped_env(),timeout=40,check=False,
                         creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except subprocess.TimeoutExpired:
        raise Reject("local_recording_decode_timed_out") from None
    except OSError:
        raise Reject("local_ffmpeg_unavailable") from None
    size=SAMPLE_W*SAMPLE_H
    if p.returncode or len(p.stdout)%size or len(p.stdout)>count*size or len(p.stdout)<4*size:
        raise Reject("local_recording_decode_failed")
    return np.frombuffer(p.stdout,dtype=np.uint8).reshape((-1,SAMPLE_H,SAMPLE_W))


def base_report(did,key):
    return {"schema":SCHEMA,"id":key,"did":did,"source":"user-provided-recording",
            "sourceLabel":"操作员主动提供的本地录屏", "sha256":None,"role":None,
            "status":"unmatched","reason":"not_started","matchedStep":None,
            "startSec":None,"resultSec":None,"endSec":None,"confidence":None,"evidence":{},
            "manualReviewRequired":True,"automaticProof":False,"verifiedBusinessResult":False,
            "sourceAuthenticityProved":False,"filmPass":False,"commercialApproved":False,
            "mayConsiderForSupplement":False}


REASONS = {
    "recording_identity_or_role_invalid":"这份录屏不属于当前任务，或补充用途无效。",
    "recording_content_hash_changed":"录屏指纹与主动添加时不一致，未采用。",
    "recording_archive_not_supported":"这份录屏超出本地审阅范围。",
    "only_local_mp4_container_can_be_matched":"本次取证比对只接受本地 MP4 容器。",
    "recording_is_not_the_same_unobstructed_viewport_scale":"录屏纵横比或尺寸不符合原生界面，不能可靠配准；不会自动裁剪。",
    "local_recording_decode_timed_out":"本地解码超时，未匹配。",
    "local_recording_decode_failed":"本地解码未取得足够连续的可读画面。",
    "local_ffmpeg_unavailable":"本机比对所需的解码工具不可用。",
    "same_task_verified_native_reference_missing":"当前任务没有可用于比对的原生前后证据；录屏不补足自动验证。",
    "same_task_native_reference_identity_mismatch":"原生证据和当前任务的来源或指纹不一致。",
    "same_task_native_capture_name_invalid":"当前任务的原生拍摄目录标识无效，未回退到旧拍摄。",
    "reference_before_and_after_too_similar":"已验证原生界面的前后结果在此录屏比对尺寸下太相似。",
    "both_verified_native_states_not_held":"没有同时找到稳定停留的原生动作前与结果画面。",
    "after_state_precedes_before":"录屏里结果画面出现在操作前画面之前，不能引用为该动作的连续过程。",
    "intervening_context_unreliable":"前后画面之间界面中断或超过可核对距离。",
    "both_anchors_found_but_transition_unverified":"前后界面可能对应，但中间动作无法与跳切或淡化区分，只能人工复核。",
    "multiple_indistinguishable_occurrences":"存在多处相似的前后画面，不能确定是哪一段。",
    "non_unique_recording_order":"录屏里多个区段重复了原生状态，不能唯一确认该段。",
    "intermediate_motion_does_not_follow_native_result_order":"中间变化与原生结果顺序不吻合，只能人工复核。",
    "native_states_and_intervening_visual_motion_match_for_manual_review":"前后状态及中间画面可定位，可人工审阅为补充素材，不是自动实拍或来源认证。",
}


def _capture_dir(diagnosis):
    if not isinstance(diagnosis,dict):
        raise Reject("same_task_native_reference_identity_mismatch")
    # Missing means legacy default. Explicit null, empty names, and malformed
    # names fail closed; never enumerate or fall back to an older capture.
    name=diagnosis.get("narrativeDir","narrative")
    if not isinstance(name,str) or not re.fullmatch(r"narrative(?:-attempt-[a-f0-9]{12})?",name):
        raise Reject("same_task_native_capture_name_invalid")
    return name


def _job_reference(did):
    from backend.core import DATA
    from backend.evidence_reel import secure,read,sha
    from tools.job_storage import job_dir
    root=job_dir(did)
    parent=secure(DATA,"diagnoses",did+".json")
    trial=secure(root,"trial.json")
    if not parent.is_file() or not trial.is_file():
        raise Reject("same_task_verified_native_reference_missing")
    diagnosis=read(parent,300000)
    name=_capture_dir(diagnosis)
    nar=secure(root,name,"narrative.json")
    if not nar.is_file():
        raise Reject("same_task_verified_native_reference_missing")
    proof=read(nar,1200000)
    gate=read(trial,1200000)
    nar_sha=sha(nar)
    if (not all(isinstance(v,dict) for v in (proof,diagnosis,gate)) or
            gate.get("status")!="verified" or gate.get("filmPass") is not False or
            gate.get("runId")!=did or diagnosis.get("id")!=did or
            proof.get("schema")!="launchkit.narrative_capture/v1" or proof.get("id")!=did or
            proof.get("captureName") not in (None,name) or
            not all(isinstance(gate.get(k),str) and gate[k] and gate[k]==proof.get(k)==diagnosis.get(k)
                    for k in ("repo","revision","archiveSha256")) or
            proof.get("trialSha256")!=sha(trial) or
            diagnosis.get("receiptSha256") not in (None,proof.get("trialSha256")) or
            diagnosis.get("narrativeSha256") not in (None,nar_sha) or
            proof.get("trialRunnerSha256")!=gate.get("runnerSha256")):
        raise Reject("same_task_native_reference_identity_mismatch")
    if proof.get("status") not in ("verified","partial") or proof.get("sameSession") is not True:
        raise Reject("same_task_verified_native_reference_missing")
    clip=proof.get("clip")
    steps=proof.get("steps")
    if (not isinstance(steps,list) or not 1<=len(steps)<=5 or not isinstance(clip,dict) or
            clip.get("file")!="take00.clip" or not HEX.fullmatch(str(clip.get("sha256","")))):
        raise Reject("same_task_verified_native_reference_missing")
    digest=clip["sha256"]
    path=secure(root,name,clip["file"])
    if not path.is_file() or path.stat().st_size>MAX_CLIP or sha(path)!=digest:
        raise Reject("same_task_native_reference_identity_mismatch")
    times=clip.get("seconds")
    if (not isinstance(times,list) or not 3<=len(times)<=160 or times[0]!=0 or
            any(type(t) not in (float,int) or not math.isfinite(t) or not 0<=t<=120 for t in times) or
            any(a>=b for a,b in zip(times,times[1:]))):
        raise Reject("same_task_native_reference_identity_mismatch")
    references=[]
    try:
        with zipfile.ZipFile(path) as z:
            infos=z.infolist()
            if (len(infos)!=len(times) or {v.filename for v in infos}!={f"{i}.jpg" for i in range(len(times))} or
                    any(not 30<=v.file_size<=CAP_IMAGE for v in infos)):
                raise Reject("same_task_native_reference_identity_mismatch")
            for s in steps:
                if not isinstance(s,dict):
                    continue
                why=s.get("proof")
                if not isinstance(why,dict) or why.get("independentReplays",0)!=2 or why.get("negativeHoverFocusDidNotProduceResult") is not True:
                    continue
                i,j,step=s.get("beginFrameIndex"),s.get("resultFrameIndex"),s.get("id")
                if type(i) is not int or type(j) is not int or type(step) is not int or not (
                        0<=step<=4 and 0<=i<j<len(times) and
                        times[i]==s.get("beginSec") and times[j]==s.get("resultSec")):
                    continue
                labels=(("controlFrame","control"),("replayFrame","replay"))
                try:
                    for field,tag in labels:
                        leaf=why[field]
                        expected=f"{tag}-step{step:02d}.jpg"
                        media=secure(root,name,expected)
                        if (leaf.get("file")!=expected or not media.is_file() or
                                media.stat().st_size>CAP_IMAGE or sha(media)!=leaf.get("sha256")):
                            raise Reject("same_task_native_reference_identity_mismatch")
                    roi=shape(s.get("resultROI"))
                except (KeyError,Reject,TypeError,ValueError):
                    continue
                before=z.read(f"{i}.jpg");after=z.read(f"{j}.jpg")
                references.append(dict(step=step,before=before,after=after,resultROI=roi,
                                       control=s.get("control"),beforeFrameIndex=i,resultFrameIndex=j,
                                       beforeSha256=hashlib.sha256(before).hexdigest(),
                                       resultSha256=hashlib.sha256(after).hexdigest(),nativeClipSha256=digest,
                                       narrativeSha256=nar_sha,narrativeDir=name,archiveSha256=proof["archiveSha256"]))
    except zipfile.BadZipFile:
        raise Reject("same_task_native_reference_identity_mismatch") from None
    if not references:
        raise Reject("same_task_verified_native_reference_missing")
    return references


def _recording(did,key):
    from backend.supplement import video
    p,m=video(did,key)
    if (m.get("id")!=key or m.get("did")!=did or m.get("source")!="user-provided-recording" or
            m.get("role") not in ROLES or m.get("verifiedBusinessResult") is not False or
            not HEX.fullmatch(str(m.get("sha256","")))):
        raise Reject("recording_identity_or_role_invalid")
    if (not p.is_file() or p.stat().st_size!=m.get("bytes") or not 16<=p.stat().st_size<=MAX_RECORDING or
            m.get("mediaType")!="video/mp4"):
        raise Reject("recording_archive_not_supported")
    return p,m


def _join(report,entry,reference):
    report.update(entry)
    if entry.get("reviewCandidate"):
        report["reviewCandidate"]["possibleStep"]=reference["step"]
    report["evidence"]["reference"]={k:reference[k] for k in (
        "step","beforeFrameIndex","resultFrameIndex","beforeSha256","resultSha256",
        "nativeClipSha256","narrativeSha256","narrativeDir","archiveSha256","resultROI")}
    if report["status"]=="matched":
        report["matchedStep"]=reference["step"]
        report["mayConsiderForSupplement"]=True


def match_job(did,key):
    """Public Python API. Reads only the named attachment and its own native reference."""
    report=base_report(did,key)
    try:
        if not isinstance(did,str) or not isinstance(key,str) or not re.fullmatch(r"diag-[a-f0-9]{18}",did) or not re.fullmatch(r"[a-f0-9]{16}",key):
            raise Reject("recording_identity_or_role_invalid")
        path,meta=_recording(did,key)
        report.update(sha256=meta["sha256"],role=meta["role"])
        if stamp(path)!=meta["sha256"]:
            raise Reject("recording_content_hash_changed")
        try:
            refs=_job_reference(did)
        except (Reject,ValueError,KeyError,OSError,zipfile.BadZipFile) as ex:
            report.update(status="no_reference",reason=ex.reason if isinstance(ex,Reject)
                          else "same_task_native_reference_identity_mismatch")
            report["message"]=REASONS.get(report["reason"],REASONS["same_task_verified_native_reference_missing"])
            return report
        from backend.evidence_reel import tool
        pv=meta.get("probe") or {}
        frames=decode_video(path,tool("ffmpeg"),pv.get("width"),pv.get("height"),meta.get("duration"))
        if stamp(path)!=meta["sha256"]:
            raise Reject("recording_content_hash_changed")
        results=[]
        rejected=[]
        for ref in refs:
            try:
                entry=compare_frames(frames,ref["before"],ref["after"],ref["resultROI"],ref["control"],meta["duration"])
            except Reject as reason:
                rejected.append(reason.reason)
                continue
            results.append((entry,ref))
        if not results:
            report.update(status="no_reference",reason=rejected[0] if rejected else "same_task_verified_native_reference_missing")
        else:
            good=[(entry,ref) for entry,ref in results if entry["status"]=="matched"]
            if len(good)==1:
                _join(report,*good[0])
            elif len(good)>1:
                report["reason"]="multiple_indistinguishable_occurrences"
                report["evidence"]={"possibleSteps":[ref["step"] for _,ref in good],"automaticUse":False}
            else:
                chosen=next(((entry,ref) for entry,ref in results if entry.get("reviewCandidate")),None)
                _join(report,*(chosen or results[0]))
    except (Reject,ValueError,KeyError,OSError,AttributeError,TypeError):
        ex=sys.exc_info()[1]
        report["reason"]=ex.reason if isinstance(ex,Reject) else "recording_identity_or_role_invalid"
    report["message"]=REASONS.get(report["reason"],"证据不足，不能用于自动验证；请在本机人工复核。")
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--diagnosis-id",required=True)
    p.add_argument("--recording-id",required=True)
    a=p.parse_args()
    sys.path[:0]=[str(BASE),str(BASE/".runtime")]
    doc=match_job(a.diagnosis_id,a.recording_id)
    print(json.dumps(doc,ensure_ascii=False))
    return int(doc["status"]!="matched")


if __name__=="__main__":
    raise SystemExit(main())
