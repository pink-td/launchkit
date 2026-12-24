"""Editor timing from two linked, original results on the same native surface."""
from __future__ import annotations
import math,re

_HEX=re.compile(r"[0-9a-f]{64}\Z")
_KINDS=("native-interval-chart","native-timer")
HOLD_FRAMES=36


def _hash(v):return isinstance(v,str) and _HEX.fullmatch(v) is not None


def _roi(v):
    return (isinstance(v,(list,tuple)) and len(v)==4 and all(type(x) in (int,float) and math.isfinite(x) for x in v) and
            0<v[2]<=1 and 0<v[3]<=1 and 0<=v[0]-v[2]/2<v[0]+v[2]/2<=1 and 0<=v[1]-v[3]/2<v[1]+v[3]/2<=1)


def details(row):
    surface=row.get("surface") or {}
    if surface.get("kind")!="native-interval-chart":return {}
    a,b=(surface.get(k) for k in ("labelROI","barROI"))
    if not (_roi(a) and _roi(b)):return {}
    # A separate source-painted bar must not be the same patch as its label.
    if a[0]-a[2]/2<b[0]+b[2]/2-.006 or abs(a[1]-b[1])>.04:return {}
    return {"linked-label":a,"linked-shape":b}


def select(rows):
    if not isinstance(rows,(list,tuple)) or len(rows)!=2:return None
    a,b=rows
    sa,sb=(q.get("surface") or {} for q in (a,b))
    kind=sa.get("kind");s=a.get("hash")
    if (kind not in _KINDS or sb.get("kind")!=kind or not _hash(s) or
        not isinstance(a.get("file"),str) or not a["file"].endswith(".clip") or
        not isinstance(sa.get("key"),str) or not sa["key"] or sa["key"]!=sb.get("key") or
        not all(_hash(x) for x in (sa.get("beforeSig"),sa.get("afterSig"),sb.get("beforeSig"),sb.get("afterSig"))) or
        len({sa["beforeSig"],sa["afterSig"],sb["afterSig"]})!=3 or sa["afterSig"]!=sb["beforeSig"]):return None
    for r,surf in zip(rows,(sa,sb)):
        xs=r.get("sourceFrames")
        i=r.get("firstVerifiedSourceFrame")
        if (r.get("proved") is not True or r.get("hash")!=s or r.get("file")!=a["file"] or
            r.get("mediaSource","") not in ("","native_capture","automatic_native_capture") or
            not isinstance(xs,(list,tuple)) or len(xs)!=2 or not all(type(n) is int for n in (*xs,i)) or
            not 0<=xs[0]<i<=xs[1] or not _roi(r.get("resultROI"))):return None
        if kind=="native-interval-chart" and not details(r):return None
    if a["sourceFrames"][1]>=b["sourceFrames"][0]:return None
    if kind=="native-interval-chart":
        if (b.get("linkage")!="same_named_native_task_keeps_start_and_extends_its_actual_bar" or
            type(sa.get("duration")) is not int or type(sb.get("duration")) is not int or
            not 0<sa["duration"]<sb["duration"] or sa.get("startIndex")!=sb.get("startIndex")):return None
    elif (b.get("linkage")!="same_native_clock_started_advanced_then_held" or
          (sa.get("phase"),sb.get("phase"))!=("timer:start","timer:pause")):return None
    return kind


def tighten(segments,kind,fps):
    """Make the original workspace brief without speeding up recorded time."""
    if fps!=30 or kind not in _KINDS or len(segments)!=4:return
    hook,first,second,end=segments
    old=hook["frames"];target=34 if kind=="native-timer" else 38
    if old<=target+6:return
    hook["frames"]=target
    for s in (hook,first,second,end):s["linkedNativeReveal"]=kind
    if kind=="native-interval-chart":
        # Some default end captions leave several seconds of inactive screen.
        # Keep the real result under the title and remove up to .6s of the tail.
        end["frames"]=max(round(3.1*fps),end["frames"]-14)
    # The format has a 15s minimum. Extra time goes to the final observed state,
    # not to the intro or another action.
    second["frames"]+=max(0,round(15.03*fps)-sum(s["frames"] for s in segments))


def index_at(row,relative):
    import bisect
    a,b=row["sourceRange"]
    p=a+(b-a)*max(0.,min(1.,relative))
    return bisect.bisect_right(row["times"],p+1.e-8)-1


def verified_frame(row,segment):
    """Return the first edited frame that actually decodes the verified sample."""
    from backend.cinema.action_clock import position
    clock=segment.get("actionClock")
    if not clock:return None
    source=row["firstVerifiedSourceFrame"]
    for f in range(clock["actionFrame"]+2,segment["frames"]-HOLD_FRAMES):
        if index_at(row,position(clock,f))>=source:
            return f
    return None
