"""One-arrow native transport for a scoped local live numeric result."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import math
import re
import time
import weakref

from tools.native_palette_action import H, W, URL, _box, _element, _key, _near
from tools.numeric_panel_transport import Rejected

OP = "live_numeric_step"
PROBES = ("live-numeric:first", "live-numeric:contrast")
TAG = "native-live-numeric-action"
LINEAGE = weakref.WeakKeyDictionary()
DECIMAL = re.compile(r"-?(?:\d{1,10}(?:\.\d{1,8})?|\.\d{1,8})")
READOUT = re.compile(r"(?=.*[0-9])[0-9A-Za-z.,+% \-−×/²°:µ€$£]{1,35}")

_CHECK = r"""(e,p)=>{
 if(location.href!==p.url||performance.timeOrigin!==p.stamp||!e.isConnected||
    !(e instanceof HTMLInputElement)||e.type!=='range'||e.form||e.readOnly||
    e.matches(':disabled')||!e.validity.valid||
    e.closest('form,nav,dialog,[role=dialog],[inert],[hidden],[aria-hidden=true],a[href]')||
    ['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','commandfor'].some(k=>e.hasAttribute(k)))return false;
 const b=e.getBoundingClientRect(),v=[b.x,b.y,b.width,b.height];
 if(v.some((n,i)=>!Number.isFinite(n)||Math.abs(n-p.box[i])>3))return false;
 const h=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
 return !!h&&e.contains(h)&&e.hasAttribute('min')&&e.hasAttribute('max')&&
        e.min.trim()!==''&&e.max.trim()!==''&&Number(e.min)===Number(p.min)&&Number(e.max)===Number(p.max)&&
        (!e.hasAttribute('step')?Number(p.step)===1:e.step.trim()!==''&&Number(e.step)===Number(p.step))&&
        e.valueAsNumber===Number(p.value);
}"""


def _observe(page):
    from tools.live_numeric_widgets import observe
    return observe(page)


def _number(value):
    if type(value) not in (str,int,float) or not DECIMAL.fullmatch(str(value)):
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _render(value):
    return format(value.normalize(),"f")


def _result(value):
    if type(value) in (int,float):
        n=_number(value)
        return _render(n) if n is not None else None
    return value if isinstance(value,str) and READOUT.fullmatch(value) and value.strip()==value else None


def _state(page):
    if not isinstance(page.url,str) or not URL.fullmatch(page.url):
        return None
    data=_observe(page)
    if (not isinstance(data,dict) or data.get("kind")!="native-live-numeric" or
        not _key(data.get("key")) or not _box(data.get("box"))):
        return None
    stamp=data.get("stamp")
    if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0:
        return None
    rng,res=data.get("range"),data.get("result")
    if any(not isinstance(p,dict) or not _key(p.get("key")) or not _box(p.get("box")) or
           not isinstance(p.get("label"),str) or not p["label"].strip() or len(p["label"])>110
           for p in (rng,res)):
        return None
    if (len({data["key"],rng["key"],res["key"]})!=3 or
        not _key(res.get("labelKey")) or not _box(res.get("labelBox"))):
        return None
    lo,hi,cur=(_number(rng.get(k)) for k in ("min","max","value"))
    step=Decimal(1) if rng.get("step") is None else _number(rng.get("step"))
    shown=_result(res.get("value"))
    if (None in (lo,hi,cur,step,shown) or not lo<=cur<=hi or
        not 0<step<=hi-lo or (cur-lo)%step!=0):
        return None
    return dict(data,range_=dict(rng,min=lo,max=hi,step=step,value=cur),shown=shown)


def _identity(p):
    g,r=p["range_"],p["result"]
    return (p["key"],p["stamp"],g["key"],g["label"],g["min"],g["max"],g["step"],
            r["key"],r["labelKey"],r["label"])


def _snapshot(page,p):
    return page.url,_identity(p),p["range_"]["value"],p["shown"]


def _target(r):
    current,step=r["value"],r["step"]
    # A single deterministic native keypress, even for a decimal range.
    return current+step if current+step<=r["max"] else current-step


def _candidates(page,p):
    a=p["range_"]
    initial=_target(a)
    def row(phase,i,label,target):
        return dict(i=i,id=a["key"],liveNumericKey=p["key"],liveNumericPhase=phase,
                    tag=TAG,type=TAG,label=label,box=a["box"],form=False,
                    liveNumericTarget=_render(target))
    prior=LINEAGE.get(page)
    if prior and prior[0]==_snapshot(page,p):
        return [row(PROBES[1],59001,"Contrast calculator reading",prior[1])]
    return [row(PROBES[0],59000,"Adjust calculator setting",initial)]


def candidate_rows(page):
    p=_state(page)
    return _candidates(page,p) if p else []


def perform(page,row,probe,control=False):
    if probe not in PROBES or not isinstance(row,dict) or type(control) is not bool:
        raise Rejected("live_numeric_probe_not_permitted")
    before=_state(page)
    cand=next((x for x in _candidates(page,before) if x["liveNumericPhase"]==probe),None) if before else None
    if (not cand or any(cand[k]!=row.get(k) for k in
          ("id","liveNumericKey","liveNumericPhase","tag","type")) or not _near(cand["box"],row.get("box"))):
        raise Rejected("live_numeric_candidate_identity_changed")
    # Use our deterministic native target. Treat a provided row value only as
    # an optional equality constraint, never as a browsing instruction.
    if ("liveNumericTarget" in row and row["liveNumericTarget"]!=cand["liveNumericTarget"]):
        raise Rejected("live_numeric_target_changed")
    r=before["range_"]
    old,wanted=r["value"],_number(cand["liveNumericTarget"])
    if wanted is None or not r["min"]<=wanted<=r["max"] or abs(old-wanted)!=r["step"]:
        raise Rejected("live_numeric_unsafe_target")
    url,ident=page.url,_identity(before)

    def same_state():
        p=_state(page)
        if (page.url!=url or not p or _identity(p)!=ident or
            not _near(p["range_"]["box"],r["box"]) or
            not _near(p["result"]["labelBox"],before["result"]["labelBox"])):
            raise Rejected("live_numeric_left_original_scope")
        return p

    element=_element(page,cand["id"])
    try:
        if _snapshot(page,same_state())!=_snapshot(page,before) or not element.evaluate(
            _CHECK,dict(url=url,stamp=before["stamp"],box=r["box"],
                        **{k:_render(r[k]) for k in ("min","max","step","value")})):
            raise Rejected("live_numeric_native_range_changed")
        at=time.monotonic()
        if control:
            element.hover(timeout=1500)
        else:
            element.press("ArrowRight" if wanted>old else "ArrowLeft",timeout=1500)
        page.wait_for_timeout(230)
        after=same_state()
    finally:
        element.dispose()
    current=after["range_"]["value"]
    if current!=(old if control else wanted) or (after["shown"]==before["shown"])!=control:
        raise Rejected("live_numeric_native_state_not_observed")
    if not control and probe==PROBES[0]:
        contrast=_target(after["range_"])
        LINEAGE[page]=(_snapshot(page,after),contrast)
    elif not control:
        LINEAGE.pop(page,None)
    x,y,w,h=r["box"]
    return dict(op=OP,key=before["key"],phase=probe,probe=probe,control=control,sameDocument=True,
                beforeValue=_render(old),afterValue=_render(current),targetValue=_render(wanted),
                beforeResult=before["shown"],afterResult=after["shown"],resultKey=after["result"]["key"],at=at,
                point=[(x+w/2)/W,(y+h/2)/H])
