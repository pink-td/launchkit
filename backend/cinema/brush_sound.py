"""Design local brush foley from the edit clock and a verified native source ROI.

This analyzes original capture frames at the same source positions used by the
film. Nothing here claims to have seen the subsequently encoded deliverable.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import math

import numpy as np

_MISS={'friction':None,'harmony':None}
_MAX_SOURCES=13
_W,_H=80,48
_MIN_DURATION,_MAX_DURATION=.12,1.4


def _finite(x):
    return type(x) in (int,float) and math.isfinite(x)


def _roi(v):
    if not isinstance(v,(list,tuple)) or len(v)!=4 or not all(map(_finite,v)):return None
    x,y,w,h=v
    if not (.005<=w<=.66 and .005<=h<=.66 and w/2<=x<=1-w/2 and h/2<=y<=1-h/2):return None
    # Capture regions already include the result; a small margin includes the
    # initial nib without pulling in unrelated panels or the whole viewport.
    dx=min(.018,max(.008,w*.12));dy=min(.018,max(.008,h*.12))
    return max(0,x-w/2-dx),max(0,y-h/2-dy),min(1,x+w/2+dx),min(1,y+h/2+dy)


def _read(clip,p,expected,box):
    from PIL import Image
    frame,idx=clip.get(p)
    if idx!=expected or not isinstance(frame,Image.Image) or frame.width*frame.height>2_700_000:
        raise ValueError('Source frame differs from its edit clock')
    x,y,u,v=box;w,h=frame.size
    bounds=math.floor(x*w),math.floor(y*h),math.ceil(u*w),math.ceil(v*h)
    if bounds[2]-bounds[0]<12 or bounds[3]-bounds[1]<12:
        raise ValueError('Cannot read the real result region')
    return np.asarray(frame.crop(bounds).convert('RGB').resize((_W,_H),Image.Resampling.BILINEAR),dtype=np.int16)


def _sample(clip,row,mark,position,start_frame,end_frame,box):
    times=row.get('times')
    span=row.get('sourceRange')
    if not isinstance(times,(list,tuple)) or not 3<=len(times)<=160 or not isinstance(span,(list,tuple)) or len(span)!=2:
        return []
    if not all(_finite(v) and 0<=v<=1.00001 for v in [*times,*span]):
        return []
    if any(a>b for a,b in zip(times,times[1:])) or not 0<=span[0]<span[1]<=1:
        return []
    source=[]
    for k in range(start_frame,end_frame+1):
        p=position(mark,k)
        if not _finite(p) or not 0<=p<=1:raise ValueError('Invalid planned source position')
        normalized=span[0]+(span[1]-span[0])*p
        idx=max(0,min(len(times)-1,bisect.bisect_right(times,normalized+1e-8)-1))
        if source and idx<source[-1][2]:raise ValueError('Native action reverses its source')
        if not source or idx!=source[-1][2]:source.append((k,p,idx))
    if len(source)<4:return []
    # Decode a bounded subset, but retain the exact first displayed edit frame
    # of each sampled original. No synthetic image interpolation is used.
    if len(source)>_MAX_SOURCES:
        indices=sorted({round(i*(len(source)-1)/(_MAX_SOURCES-1)) for i in range(_MAX_SOURCES)})
        source=[source[i] for i in indices]
    return [(k,idx,_read(clip,p,idx,box)) for k,p,idx in source]


def _change(a,b):
    return np.max(np.abs(b-a),axis=2)>=25


def _voicing(a,b):
    changed=b[_change(a,b)]
    if len(changed)<10:return 'open'
    saturation=changed.max(axis=1)-changed.min(axis=1)
    chroma=changed[saturation>=38]
    if len(chroma)<max(6,.14*len(changed)):return 'open'
    # This is a palette choice, never a UI or product-state classification.
    warm=np.count_nonzero(chroma[:,0]-chroma[:,2]>=38)
    cool=np.count_nonzero(chroma[:,2]-chroma[:,0]>=32)
    if warm>=.59*len(chroma):return 'warm'
    if cool>=.59*len(chroma):return 'cool'
    return 'open'


def _runs(marks,maxgap):
    chains=[]
    for m in marks:
        if not chains or m[0]-chains[-1][-1][0]>maxgap:chains.append([])
        chains[-1].append(m)
    return sorted(chains,key=lambda chain:(-sum(m[1] for m in chain),chain[0][0]))


def cue(clip,row,segment,position,fps=30):
    """Return bounded score events, or None events if no native movement is observable."""
    if (not isinstance(row,dict) or not isinstance(segment,dict) or row.get('proved') is not True
        or row.get('op') not in ('ink','drag') or segment.get('role') in ('hook','end')
        or row.get('mediaSource')=='operator_recording_matched_to_verified_step'
        or not _finite(fps) or not 20<=fps<=60):
        return dict(_MISS)
    if row['op']=='ink' and (row.get('surface') or {}).get('kind')!='ink-canvas':
        return dict(_MISS)
    box=_roi(row.get('resultROI'))
    mark=segment.get('actionClock');start=segment.get('start');frames=segment.get('frames')
    if box is None or not callable(position) or not isinstance(mark,dict) or not _finite(start) or start<0 or type(frames) is not int:
        return dict(_MISS)
    act,rev=mark.get('actionFrame'),mark.get('revealFrame')
    if type(act) is not int or type(rev) is not int or not 0<act+3<=rev<frames or rev-act>3.8*fps:
        return dict(_MISS)
    result=start+rev/fps
    if not _finite(mark.get('resultSec')) or abs(mark['resultSec']-result)>1/fps:return dict(_MISS)
    try:samples=_sample(clip,row,mark,position,max(0,act-1),rev,box)
    except (OSError,ValueError,TypeError,IndexError,KeyError):return dict(_MISS)
    if not samples:return dict(_MISS)
    origin,final=samples[0][2],samples[-1][2]
    final_mask=_change(origin,final)
    total=int(final_mask.sum())
    if total<10 or total>.62*_W*_H:return dict(_MISS)
    marks=[]
    prior=None
    for (k0,_,a),(k,_,b) in zip(samples,samples[1:]):
        change=_change(a,b); size=int(change.sum())
        if size<4:continue
        if size>.34*_W*_H:return dict(_MISS)  # flush or cut, not reliable friction
        # For ink, the newly painted trail must still be present in the verified
        # result. Drag allows a moving object's temporary intermediate location.
        keep=change & final_mask
        if row['op']=='ink' and int(keep.sum())<.55*size:continue
        ys,xs=np.nonzero(keep if row['op']=='ink' else change)
        cx=float(xs.mean())/(_W-1);cy=float(ys.mean())/(_H-1)
        if not np.isfinite(cx+cy):continue
        phase=box[0]+(box[2]-box[0])*cx
        drift=0 if prior is None else math.dist(prior,(cx,cy))
        strength=min(.96,.20+.066*math.sqrt(size)+min(.17,.65*drift)) / max(1.,(max(1,k-k0)/5)**.22)
        prior=cx,cy
        marks.append((max(act,k),float(strength),phase))
    # Two native incremental transformations within one clip, not an instantaneous
    # before/after, dot, cursor, or stable result sound masquerading as movement.
    chains=_runs(marks,max(2,round(fps*.22)))
    if not chains:return dict(_MISS)
    chain=None;end=None
    for part in chains:
        if len(part)<2:continue
        start_motion=part[0][0]
        last=part[-1][0]
        stop=min(rev,last+1,start_motion+int(fps*_MAX_DURATION))
        available=[m for m in part if m[0]<=stop]
        if len(available)<2 or (stop-start_motion)/fps<_MIN_DURATION:continue
        chain,end=available,stop;break
    if not chain:return dict(_MISS)
    first=chain[0][0]
    times=[float(i[0]) for i in chain]
    slots=np.linspace(first,end,6)
    vigor=np.interp(slots,times,[i[1] for i in chain])
    pan=np.interp(slots,times,[i[2] for i in chain])
    friction=dict(action='soft_friction',time=round(start+first/fps,6),until=round(start+end/fps,6),
                  energy=[round(float(x),3) for x in vigor],pan=[round(float(x),3) for x in pan],gain=.11,
                  editStartFrame=first,editEndFrame=end,
                  basis='planned edit frame clock + verified native source ROI motion')
    harmony=dict(action='native_color',time=round(result,6),voicing=_voicing(origin,final),
                 basis='changed pixels in verified native source result ROI')
    return dict(friction=friction,harmony=harmony)


def texture(event,sample_rate):
    """Return a deterministic, already gain-scaled stereo float32 friction cue."""
    silent=np.zeros((0,2),dtype=np.float32)
    if (not isinstance(event,dict) or event.get('action')!='soft_friction'
        or type(sample_rate) is not int or not 16000<=sample_rate<=96000):return silent
    start,end,gain=(event.get(k) for k in ('time','until','gain'))
    if not all(map(_finite,(start,end,gain))) or not 0<=start<end or not 0<gain<=.15:
        return silent
    duration=end-start
    if not _MIN_DURATION-.000001<=duration<=_MAX_DURATION+.000001:return silent
    energy=event.get('energy');pan=event.get('pan')
    if (not isinstance(energy,list) or not isinstance(pan,list) or not 4<=len(energy)==len(pan)<=6 or
        not all(_finite(n) and 0<=n<=1 for n in energy+pan)):
        return silent
    from scipy.signal import butter,sosfilt
    length=round(duration*sample_rate)
    seed=int.from_bytes(hashlib.sha256(json.dumps([sample_rate,length,energy,pan],separators=(',',':')).encode()).digest()[:8],'big')
    rng=np.random.Generator(np.random.PCG64(seed))
    carrier=sosfilt(butter(2,(680,2480),'bandpass',fs=sample_rate,output='sos'),rng.standard_normal(length))
    tau=np.linspace(0,1,length)
    intensities=np.interp(tau,np.linspace(0,1,len(energy)),energy)
    gentle_pan=(np.interp(tau,np.linspace(0,1,len(pan)),pan)-.5)*.48
    t=np.arange(length)/sample_rate
    start_fade=min(.026,duration*.19); end_fade=min(.074,duration*.37)
    ramp=np.sin(.5*np.pi*np.minimum(1.,t/start_fade))**2
    tail=np.sin(.5*np.pi*np.minimum(1.,t[::-1]/end_fade))**2
    mono=np.tanh(carrier*1.25)*ramp*tail*intensities*gain
    return np.column_stack((mono*np.sqrt(1-gentle_pan),mono*np.sqrt(1+gentle_pan))).astype(np.float32)
