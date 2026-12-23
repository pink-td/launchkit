"""Native input transport for verified, isolated palette controls."""
from __future__ import annotations

import json
import math
import re
import time
import weakref

from tools.numeric_panel_transport import Rejected

OP = "palette_step"
PROBES = ("palette:generate", "palette:resize")
TAG = "native-palette-action"
URL = re.compile(r"https://preview\.invalid/(?!/)[^?#]{0,500}")
KEY = re.compile(r"(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,9})")
HEX = re.compile(r"#[0-9a-f]{6}", re.I)
W, H = 1600, 1000
LINEAGE = weakref.WeakKeyDictionary()

_CHECK = r"""(e,p)=>{
 if(location.href!==p.url||performance.timeOrigin!==p.stamp||!e.isConnected||
    e.form||e.matches(':disabled')||e.closest('form,nav,dialog,[role=dialog],[inert],[hidden],[aria-hidden=true],a[href]')||
    ['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','commandfor'].some(k=>e.hasAttribute(k)))return false;
 const b=e.getBoundingClientRect(),v=[b.x,b.y,b.width,b.height];
 if(v.some((n,i)=>!Number.isFinite(n)||Math.abs(n-p.box[i])>3))return false;
 const h=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
 if(!h||!e.contains(h))return false;
 if(p.phase==='palette:generate')return e instanceof HTMLButtonElement;
 return e instanceof HTMLInputElement&&e.type==='range'&&!e.readOnly&&e.validity.valid&&
        e.hasAttribute('min')&&e.hasAttribute('max')&&e.min.trim()!==''&&e.max.trim()!==''&&
        Number(e.min)===p.min&&Number(e.max)===p.max&&(!e.hasAttribute('step')||e.step==='1')&&e.valueAsNumber===p.value;
}"""


def _box(value):
    return (isinstance(value,(list,tuple)) and len(value)==4 and
            all(type(v) in (int,float) and math.isfinite(v) for v in value) and
            min(value[:2])>=0 and min(value[2:])>=4 and
            value[0]+value[2]<=W and value[1]+value[3]<=H)


def _near(a,b):
    return _box(a) and _box(b) and max(abs(x-y) for x,y in zip(a,b))<=3


def _key(value):
    return isinstance(value,str) and bool(KEY.fullmatch(value))


def _observe(page):
    from tools.native_palette_widgets import observe
    return observe(page)


def _whole(value):
    if type(value) in (float,int) and math.isfinite(value) and value==int(value):
        return int(value)
    if isinstance(value,str) and re.fullmatch(r"[0-9]",value):
        return int(value)
    return None


def _state(page):
    if not isinstance(page.url,str) or not URL.fullmatch(page.url):
        return None
    p=_observe(page)
    if not isinstance(p,dict) or p.get("kind")!="native-palette" or not _key(p.get("key")) or not _box(p.get("box")):
        return None
    stamp=p.get("stamp")
    if type(stamp) not in (float,int) or not math.isfinite(stamp) or stamp<=0:
        return None
    g,s=p.get("generate"),p.get("size")
    if any(not isinstance(v,dict) or not _key(v.get("key")) or not _box(v.get("box")) for v in (g,s)):
        return None
    keys={p["key"],g["key"],s["key"]}
    mode=s.get("mode")
    lo,hi,value=(_whole(s.get(k)) for k in ("min","max","value"))
    step=1 if s.get("step") is None else _whole(s.get("step"))
    if mode=="observed-fixed-count":
        if (any(type(s.get(k)) is not int for k in ("min","max","step","value")) or
            None in (lo,hi,value) or not 3<=lo==value==hi<=8 or step!=1 or len(keys)!=2 or
            s["key"]!=p["key"] or s["box"]!=p["box"] or s.get("label")!="Observed swatch count"):
            return None
    elif mode is not None or len(keys)!=3 or None in (lo,hi,value) or not 2<=lo<hi<=8 or not lo<=value<=hi or step!=1:
        return None
    entries=p.get("entries")
    if not isinstance(entries,list) or len(entries)!=value:
        return None
    if any(not isinstance(e,dict) or not _key(e.get("key")) or
           not isinstance(e.get("hex"),str) or not HEX.fullmatch(e["hex"]) for e in entries):
        return None
    if len({e["key"] for e in entries})!=len(entries):
        return None
    return dict(p,size=dict(s,min=lo,max=hi,value=value,step=step))


def _colors(state):
    return tuple(e["hex"].lower() for e in state["entries"])


def _identity(state):
    g,s=state["generate"],state["size"]
    return (state["key"],state["stamp"],g["key"],g.get("label"),s["key"],s.get("label"),s["min"],s["max"],s["step"],s.get("mode"))


def _candidates(page,state):
    def row(i,phase,control,label):
        return dict(i=i,id=control["key"],paletteKey=state["key"],palettePhase=phase,
                    tag=TAG,type=TAG,label=label,box=control["box"],form=False)
    result=[row(58000,PROBES[0],state["generate"],"Generate palette")]
    if state["size"].get("mode") is None and LINEAGE.get(page)==(page.url,_identity(state),_colors(state)):
        result.append(row(58001,PROBES[1],state["size"],"Resize palette"))
    return result


def candidate_rows(page):
    state=_state(page)
    return _candidates(page,state) if state else []


def _element(page,key):
    if not _key(key):
        raise Rejected("palette_target_key_rejected")
    if key.startswith("id:"):
        sel="[id="+json.dumps(key[3:])+"]"
    else:
        sel="body"+"".join(f" > :nth-child({int(i)+1})" for i in key[4:].split("/"))
    loc=page.locator(sel)
    if loc.count()!=1:
        raise Rejected("palette_target_identity_changed")
    handle=loc.element_handle(timeout=1200)
    if handle is None:
        raise Rejected("palette_target_not_native")
    return handle


def perform(page,row,probe,control=False):
    """Play one scoped native gesture; proof of original pixels is a separate step."""
    if probe not in PROBES or not isinstance(row,dict) or type(control) is not bool:
        raise Rejected("palette_probe_not_permitted")
    before=_state(page)
    current=next((r for r in _candidates(page,before) if r["palettePhase"]==probe),None) if before else None
    if (not current or any(current[k]!=row.get(k) for k in
           ("id","paletteKey","palettePhase","tag","type")) or not _near(current["box"],row.get("box"))):
        raise Rejected("palette_candidate_identity_changed")
    old=before["size"]["value"]
    is_resize=probe==PROBES[1]
    wanted=old+(-1 if old==before["size"]["max"] else 1) if is_resize else old
    url=page.url
    original=_identity(before)
    element=_element(page,current["id"])
    def same_state():
        now=_state(page)
        if (page.url!=url or not now or _identity(now)!=original or
            any(not _near(now[k]["box"],before[k]["box"]) for k in ("generate","size"))):
            raise Rejected("palette_left_original_document_or_controls")
        return now
    again=same_state()
    if again["size"]["value"]!=old or _colors(again)!=_colors(before):
        raise Rejected("palette_changed_before_native_action")
    try:
        if not element.evaluate(_CHECK,dict(url=url,stamp=before["stamp"],box=current["box"],phase=probe,
                                            min=before["size"]["min"],max=before["size"]["max"],value=old)):
            raise Rejected("palette_native_target_rejected")
        at=time.monotonic()
        if control:
            element.hover(timeout=1500)
        elif is_resize:
            element.press("ArrowRight" if wanted>old else "ArrowLeft",timeout=1500)
        else:
            element.click(timeout=1500)
        page.wait_for_timeout(130)
        after=same_state()
    finally:
        element.dispose()
    if after["size"]["value"]!=(old if control else wanted):
        raise Rejected("palette_native_count_did_not_match")
    pre,post=_colors(before),_colors(after)
    if control and pre!=post:
        raise Rejected("palette_hover_changed_output")
    if not control and not is_resize:
        if sum(a!=b for a,b in zip(pre,post))<2 or set(pre)==set(post):
            raise Rejected("palette_generation_not_observed")
        if before["size"].get("mode") is None:
            LINEAGE[page]=(url,original,post)
        else:
            LINEAGE.pop(page,None)
    x,y,w,h=current["box"]
    return dict(op=OP,key=before["key"],phase=probe,probe=probe,control=control,sameDocument=True,
                beforeCount=old,afterCount=after["size"]["value"],wantedCount=wanted,at=at,
                point=[(x+w/2)/W,(y+h/2)/H])
