"""Map actual source event timestamps onto an edit and its score, frame-accurately."""
from __future__ import annotations
import math
def clamp(v,l,h):return min(h,max(l,v))
def ease(z):
    z=clamp(z,0.,1.);return z*z*(3-2*z)

def _file_arrival(ref,segment,action,reveal,fps,silent):
    """Remove editorial stretch, not observed wait or genuine source frames."""
    if (not silent or fps!=30 or segment.get("role")!="setup" or
        segment.get("visibleStoryPacing")!="object-journey"):
        return reveal, []
    samples=ref.get("verifiedFileArrivalSamples")
    if not isinstance(samples,list) or not 1<=len(samples)<=19:return reveal,[]
    if not all(type(v) in (int,float) and math.isfinite(v) for v in samples):return reveal,[]
    a,b=ref["act"],ref["settle"]
    if not a<samples[0]<=samples[-1]<b or samples!=sorted(set(samples)):return reveal,[]
    seconds=(b-a)*float(ref.get("recordedSeconds",0.))
    if not .30<=seconds<=1.15:return reveal,[]
    # Never show an artificially shorter response than the measured recording.
    # Prefer leaving eight added editorial frames for reading the click.
    clear=max(24,math.ceil(seconds*fps)+5,len(samples)+1)
    target=max(action+clear,reveal-23)
    if reveal-target<9:return reveal,[]
    knots=[(action,a)]
    for i, p in enumerate(samples):
        at=round(action+(p-a)*(target-action)/(b-a))
        at=max(knots[-1][0]+1,min(at,target-(len(samples)-i)))
        knots.append((at,p))
    knots.append((target,b))
    return target,knots


def markers(row,segment,bpm,fps=30,*,video_only=False):
    frames=segment['frames'];start=segment['start'];duration=frames/fps
    ref=row.get('sourceClock')
    if not ref:return None
    x=float(ref['act']);y=float(ref['settle'])
    if not all(math.isfinite(n) for n in (x,y)) or not 0<=x<=y<=1:raise ValueError('Invalid measured action clock')
    if row.get('resultKind')=='native-timer' and row.get('op')=='timer_transport':
        span=float(ref['recordedSeconds'])
        if not math.isfinite(span) or not 2.10<=span<=6.2 or fps!=30:
            raise ValueError('A timer requires a measured, real-time transport interval')
        motion_frames=max(1,round(span*fps))
        # Two honest holds around a real-speed excerpt. An edit may add time,
        # never speed up the clock being presented as the product's result.
        lead=min(round(.55*fps),max(0,frames-motion_frames-round(1.02*fps)))
        action=lead+round(x*motion_frames)
        reveal=lead+round(y*motion_frames)
        locked=lead+motion_frames
        if not 0<=action<reveal<locked<=frames-round(.9*fps):
            raise ValueError('A timer excerpt needs its full recorded motion and an intelligible result hold')
        return dict(actionFrame=action,revealFrame=reveal,lockedFrame=locked,actionSource=x,
                    firstStableSource=y,actionSec=round(start+action/fps,6),
                    resultSec=round(start+reveal/fps,6),lockedSec=round(start+locked/fps,6),
                    realTimeStartFrame=lead,realTimeFrameCount=motion_frames,
                    role="original verified clock motion at recorded speed",fps=fps)
    if segment.get('visibleStoryPacing')=='native-typing-real-time':
        actual=float(ref['recordedSeconds'])
        if row.get('resultKind')!='native-typing-completion' or row.get('op')!='typing_complete' or (
                not math.isfinite(actual) or not 1.72<=actual<=15.5 or fps!=30):
            raise ValueError('Typing playback requires a bound measured source clock')
        moving=round(actual*fps); lead=round(.40*fps)
        action=lead+round(x*moving); reveal=lead+round(y*moving); locked=lead+moving
        if not 0<=action<reveal<locked<=frames-round(.8*fps):
            raise ValueError('The true-speed typing clip could not retain its completion hold')
        return dict(actionFrame=action,revealFrame=reveal,lockedFrame=locked,actionSource=x,firstStableSource=y,
                    actionSec=round(start+action/fps,6),resultSec=round(start+reveal/fps,6),lockedSec=round(start+locked/fps,6),
                    realTimeStartFrame=lead,realTimeFrameCount=moving,role='automated practice captured at recorded speed',fps=fps)
    if segment.get("visibleStoryPacing")=="native-note-sidebar-readback":
        q=row["noteSidebarCamera"]
        pre,saved,back,settle=q["positions"]
        f1,f2,save,choose=q["actionPositions"]
        if (fps!=30 or frames!=357 or q.get("schema")!="same-take-note-sidebar-camera/v1" or
            not 0<f1<f2<pre<save<q["afterSave"]<=saved<back<choose<q["afterClick"]<settle<=1):
            raise ValueError("Note sidebar camera positions are not grounded")
        # Source time only advances, except for the one explicit edit across
        # the real browser reload. Both ends of that cut are authentic stills.
        knots=[(0,0.),(24,f1),(81,f2),(127,pre),(147,pre),
               (151,save),(157,q["afterSave"]),(165,saved),(197,saved),
               (198,back),(263,back),(278,choose),(287,q["afterClick"]),
               (332,settle),(352,1.),(356,1.)]
        clock=dict(actionFrame=278,revealFrame=332,lockedFrame=352,actionSource=choose,
                   firstStableSource=settle,actionSec=round(start+278/fps,6),
                   resultSec=round(start+332/fps,6),lockedSec=round(start+352/fps,6),
                   role="whole original workspace from saved item to reopened note",fps=fps,
                   sidebarKnots=knots,sidebarProofFrames={"beforeSave":140,"saved":181,"reopened":232,"result":332},
                   sidebarSaveSec=round(start+151/fps,6),sidebarReopenedSec=round(start+198/fps,6))
        return clock
    if segment.get('visibleStoryPacing')=='single-complete-native-workflow':
        span=float(ref['recordedSeconds'])
        if not math.isfinite(span) or not .6<=span<=30:raise ValueError('Invalid measured complete workflow time')
        record=segment.get("originalRecordInput")
        if record:
            lead=int(clamp(round((1.36+span*x*.86)*fps),round(1.76*fps),round(frames*.41)))
        elif row.get('resultKind') in ('native-merge-grid','native-table-sort') and not ref.get('setup'):
            lead=int(clamp(round((.34+span*x*.77)*fps),round(.52*fps),round(frames*.28)))
        else:
            lead=int(clamp(round((.48+span*x*.88)*fps),round(.80*fps),round(frames*.38)))
        reveal=int(clamp(lead+round(clamp((y-x)*span*1.20,.45,2.15)*fps),
                         lead+6,frames*.61))
        locked=int(clamp(reveal+round(clamp((1-y)*span*.92,.28,1.18)*fps),reveal+2,frames*.70))
        clock=dict(actionFrame=lead,revealFrame=reveal,lockedFrame=locked,actionSource=x,firstStableSource=y,
                   actionSec=round(start+lead/fps,6),resultSec=round(start+reveal/fps,6),lockedSec=round(start+locked/fps,6),
                   role="complete workflow pacing follows real setup, action and native change",fps=fps)
        if record:
            native=record["sourcePosition"]
            # A short exact original frame hold makes the entered name legible.
            # Resume the same source in order before the physically observed commit.
            right=lead-max(3,round(.18*fps)); left=right-round(.63*fps)
            if not 0<left<right<lead or not 0<native<x:raise ValueError("Record input or save time is not bound")
            clock.update(recordInputFirstFrame=left,recordInputUntilFrame=right,recordInputSource=native,
                         recordCommitWitnessFrame=lead-1,recordInputSourceIndex=record["sourceIndex"])
        cues=[]
        for setup in ref.get('setup',[])[:4 if record else 3]:
            fraction=setup['fraction']
            if not 0<=fraction<x or not isinstance(setup.get('roi'),list):continue
            k=min(range(lead),key=lambda f:(abs(position(clock,f)-fraction),f))
            if lead-k>=3 and all(abs(q['frame']-k)>=4 for q in cues):
                cues.append(dict(setup,frame=k,time=round(start+k/fps,6)))
        if cues:clock['nativeSetupCues']=cues
        return clock
    from backend.cinema.launch_cut import KINDS as LAUNCH_KINDS,timings as launch_timings
    if segment.get('visibleStoryPacing') in LAUNCH_KINDS:
        action,reveal,locked=launch_timings(ref,frames,fps,row.get('actions',[]))
        clock=dict(actionFrame=action,revealFrame=reveal,lockedFrame=locked,actionSource=x,
                    firstStableSource=y,actionSec=round(start+action/fps,6),
                    resultSec=round(start+reveal/fps,6),lockedSec=round(start+locked/fps,6),
                    role="short verified launch beat, original operating order and held outcome",fps=fps)
        cues=[]
        for setup in ref.get('setup',[])[:3]:
            fraction=setup['fraction']
            if not 0<=fraction<x or not isinstance(setup.get('roi'),list):continue
            k=min(range(action),key=lambda f:(abs(position(clock,f)-fraction),f))
            if action-k>=4 and all(abs(q['frame']-k)>=4 for q in cues):
                cues.append(dict(setup,frame=k,time=round(start+k/fps,6)))
        if cues:clock['nativeSetupCues']=cues
        return clock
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
    original_reveal=reveal
    reveal,arrival=_file_arrival(ref,segment,action,reveal,fps,video_only)
    clock=dict(actionFrame=action,revealFrame=reveal,lockedFrame=locked,actionSource=x,firstStableSource=y,
                actionSec=round(start+action/fps,6),resultSec=round(start+reveal/fps,6),lockedSec=round(start+locked/fps,6),
                role="editorial mapping of observed input and first stable native result",fps=fps)
    if arrival:
        clock.update(originalFileArrivalKnots=arrival,removedEditorialWaitFrames=original_reveal-reveal)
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
    if "sidebarKnots" in mark:
        knots=mark["sidebarKnots"]
        if k<=knots[0][0]:return knots[0][1]
        for (lo,a),(hi,b) in zip(knots,knots[1:]):
            if k<=hi:return a+(b-a)*(k-lo)/(hi-lo)
        return knots[-1][1]
    if 'realTimeStartFrame' in mark:
        return clamp((k-mark['realTimeStartFrame'])/mark['realTimeFrameCount'],0.,1.)
    t=mark['actionFrame'];r=mark['revealFrame'];end=mark['lockedFrame'];a=mark['actionSource'];b=mark['firstStableSource']
    if k<=t and "recordInputSource" in mark:
        l,r,q=mark["recordInputFirstFrame"],mark["recordInputUntilFrame"],mark["recordInputSource"]
        if k<l:return q*ease(k/max(1,l))
        if k<=r:return q
        return q+(a-q)*ease((k-r)/max(1,t-r))
    if k<=t:return a*ease(k/max(1,t))
    if k<r:
        if (knots:=mark.get("originalFileArrivalKnots")):
            for (lo,x),(hi,y) in zip(knots,knots[1:]):
                if k<=hi:return x+(y-x)*(k-lo)/(hi-lo)
        return a+(b-a)*ease((k-t)/max(1,r-t))
    if k<end:return b+(1-b)*ease((k-r)/max(1,end-r))
    return 1.
