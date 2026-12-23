"""Map actual source event timestamps onto an edit and its score, frame-accurately."""
from __future__ import annotations
import math
def clamp(v,l,h):return min(h,max(l,v))
def ease(z):
    z=clamp(z,0.,1.);return z*z*(3-2*z)

def markers(row,segment,bpm,fps=30):
    frames=segment['frames'];start=segment['start'];duration=frames/fps
    ref=row.get('sourceClock')
    if not ref:return None
    x=float(ref['act']);y=float(ref['settle'])
    if not all(math.isfinite(n) for n in (x,y)) or not 0<=x<=y<=1:raise ValueError('Invalid measured action clock')
    # A real multi-control setup or a detail-heavy surface needs more establishing time.
    base=.205+min(.068,.02*max(0,len(row.get('actions',[]))-1))
    if row.get('resultKind') in ('list','svg','canvas'):base+=.035
    beat=.5*60/clamp(float(bpm),35,200)
    when=start+duration*base
    snap=round(when/beat)*beat
    if abs(snap-when)<=.090:when=snap
    action=int(clamp(round((when-start)*fps),4,frames*.34))
    reveal=int(clamp(round(frames*(.50+.10*min(1,y-x))),action+6,frames*.65))
    locked=int(clamp(round(frames*.725),reveal+2,frames*.74))
    clock=dict(actionFrame=action,revealFrame=reveal,lockedFrame=locked,actionSource=x,firstStableSource=y,
                actionSec=round(start+action/fps,6),resultSec=round(start+reveal/fps,6),lockedSec=round(start+locked/fps,6),
                role="editorial mapping of observed input and first stable native result",fps=fps)
    cues=[]
    for setup in ref.get("setup",[])[:3]:
        fraction=setup["fraction"]
        if not 0<=fraction<x or not isinstance(setup.get("roi"),list):continue
        k=min(range(action),key=lambda f:(abs(position(clock,f)-fraction),f))
        if action-k<5 or any(abs(q["frame"]-k)<4 for q in cues):continue
        cues.append(dict(setup,frame=k,time=round(start+k/fps,6)))
    if cues:clock["nativeSetupCues"]=cues
    return clock

def position(mark,k):
    t=mark['actionFrame'];r=mark['revealFrame'];end=mark['lockedFrame'];a=mark['actionSource'];b=mark['firstStableSource']
    if k<=t:return a*ease(k/max(1,t))
    if k<r:return a+(b-a)*ease((k-t)/max(1,r-t))
    if k<end:return b+(1-b)*ease((k-r)/max(1,end-r))
    return 1.
