"""Native transport for two safe probes of an isolated text transformer."""
from __future__ import annotations

import math
import time
import weakref

from tools.native_palette_action import H, W, URL, _box, _element, _key, _near
from tools.numeric_panel_transport import Rejected

OP = "live_text_step"
TAG = "native-live-text-action"
PROBES = ("live-text:first", "live-text:contrast")
SAMPLES = ("Amber stone, Cedar leaf!", "Violet paper, Indigo shell!")
LINEAGE = weakref.WeakKeyDictionary()

_CHECK = r"""(e,p)=>{
 if(location.href!==p.url||performance.timeOrigin!==p.stamp||!e.isConnected||
    e.form||e.readOnly||e.matches(':disabled')||!e.validity.valid||
    e.closest('form,nav,dialog,[role=dialog],[inert],[hidden],[aria-hidden=true],a[href]')||
    ['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','contenteditable'].some(k=>e.hasAttribute(k))||
    (p.tag==='textarea'?!(e instanceof HTMLTextAreaElement):!(e instanceof HTMLInputElement)||e.type!=='text')||
    e.value!==p.value)return false;
 const b=e.getBoundingClientRect(),v=[b.x,b.y,b.width,b.height];
 if(v.some((n,i)=>!Number.isFinite(n)||Math.abs(n-p.box[i])>3))return false;
 const h=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
 return !!h&&e.contains(h);
}"""


def _observe(page):
    from tools.live_text_widgets import observe
    return observe(page)


def _state(page):
    if not isinstance(page.url,str) or not URL.fullmatch(page.url):
        return None
    d=_observe(page)
    if not isinstance(d,dict) or d.get("kind")!="native-live-text" or not _key(d.get("key")) or not _box(d.get("box")):
        return None
    stamp=d.get("stamp")
    if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0:
        return None
    a,b=d.get("input"),d.get("result")
    if any(not isinstance(v,dict) or not _key(v.get("key")) or
           not isinstance(v.get("label"),str) or not v["label"].strip() or len(v["label"])>110 for v in (a,b)):
        return None
    tag=a.get("tag")
    if not _box(a.get("box")) or "box" not in b:
        return None
    if (len({d["key"],a["key"],b["key"]})!=3 or not isinstance(tag,str) or
        tag.lower() not in ("input","textarea") or a.get("value") not in ("",*SAMPLES) or
        not _key(b.get("labelKey")) or not _box(b.get("labelBox")) or
        not isinstance(b.get("value"),str) or len(b["value"])>400 or
        (b["box"] is not None if b["value"]=="" else not _box(b["box"]))):
        return None
    return dict(d,input=dict(a,tag=tag.lower()))


def _identity(d):
    a,b=d["input"],d["result"]
    return d["key"],d["stamp"],a["key"],a["label"],a["tag"],b["key"],b["labelKey"],b["label"]


def _snapshot(page,d):
    return page.url,_identity(d),d["input"]["value"],d["result"]["value"]


def _candidates(page,d):
    a=d["input"]
    if a["value"]=="":
        i=0
    elif a["value"]==SAMPLES[0] and LINEAGE.get(page)==_snapshot(page,d):
        i=1
    else:
        return []
    return [dict(i=60000+i,id=a["key"],liveTextKey=d["key"],liveTextPhase=PROBES[i],
                 tag=TAG,type=TAG,label=("Enter example text" if not i else "Compare second example"),
                 box=a["box"],form=False,liveTextTarget=SAMPLES[i])]


def candidate_rows(page):
    d=_state(page)
    return _candidates(page,d) if d else []


def perform(page,row,probe,control=False):
    if probe not in PROBES or not isinstance(row,dict) or type(control) is not bool:
        raise Rejected("live_text_probe_not_permitted")
    before=_state(page)
    cand=next((x for x in _candidates(page,before) if x["liveTextPhase"]==probe),None) if before else None
    if (not cand or any(cand[k]!=row.get(k) for k in
          ("id","liveTextKey","liveTextPhase","tag","type")) or
        not _near(cand["box"],row.get("box")) or
        ("liveTextTarget" in row and row["liveTextTarget"]!=cand["liveTextTarget"])):
        raise Rejected("live_text_candidate_identity_changed")
    a=before["input"]
    old,wanted=a["value"],cand["liveTextTarget"]
    url,ident=page.url,_identity(before)

    def current():
        d=_state(page)
        if (page.url!=url or not d or _identity(d)!=ident or
            not _near(d["input"]["box"],a["box"]) or
            not _near(d["result"]["labelBox"],before["result"]["labelBox"])):
            raise Rejected("live_text_left_original_scope")
        return d

    element=_element(page,a["key"])
    try:
        if (_snapshot(page,current())!=_snapshot(page,before) or not element.evaluate(
              _CHECK,dict(url=url,stamp=before["stamp"],box=a["box"],tag=a["tag"],value=old))):
            raise Rejected("live_text_native_input_changed")
        at=time.monotonic()
        if control:
            element.hover(timeout=1500)
        else:
            element.fill(wanted,timeout=1500)
        page.wait_for_timeout(230)
        after=current()
    finally:
        element.dispose()
    after_input=after["input"]["value"]
    shown=after["result"]["value"]
    if after_input!=(old if control else wanted):
        raise Rejected("live_text_native_input_did_not_hold")
    if control:
        if shown!=before["result"]["value"]:
            raise Rejected("live_text_hover_changed_result")
    elif not shown.strip() or shown==before["result"]["value"] or shown.strip()==wanted:
        raise Rejected("live_text_no_changed_passive_result")
    elif probe==PROBES[0]:
        LINEAGE[page]=_snapshot(page,after)
    else:
        LINEAGE.pop(page,None)
    x,y,w,h=a["box"]
    return dict(op=OP,key=before["key"],phase=probe,probe=probe,control=control,sameDocument=True,
                beforeValue=old,afterValue=after_input,targetValue=wanted,inputKey=a["key"],
                resultKey=after["result"]["key"],at=at,point=[(x+w/2)/W,(y+h/2)/H])
