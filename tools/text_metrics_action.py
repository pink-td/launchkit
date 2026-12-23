"""Native transport for two safe probes of an isolated native text counter."""
from __future__ import annotations

import math
import re
import time
import weakref

from tools.native_palette_action import H, W, URL, _box, _element, _key, _near
from tools.numeric_panel_transport import Rejected

OP = "text_metrics_step"
TAG = "native-text-metrics-action"
PROBES = ("text-metrics:first", "text-metrics:contrast")
SAMPLES = ("Amber stone, Cedar leaf!", "Violet paper sits beside the Indigo shell.")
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
    from tools.text_metrics_widgets import observe
    return observe(page)


def _metric(value):
    if type(value) is int and 0<=value<=9999:
        return value
    if isinstance(value,str) and re.fullmatch(r"[0-9]{1,4}",value):
        return int(value)
    return None


def _metric_identity(item):
    return item["key"],item["labelKey"],item["label"]


def _state(page):
    if not isinstance(page.url,str) or not URL.fullmatch(page.url):
        return None
    d=_observe(page)
    if not isinstance(d,dict) or d.get("kind")!="native-text-metrics" or not _key(d.get("key")) or not _box(d.get("box")):
        return None
    stamp=d.get("stamp")
    if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0:
        return None
    field,primary,metrics=d.get("input"),d.get("result"),d.get("metrics")
    if (not isinstance(field,dict) or not isinstance(primary,dict) or
        not isinstance(metrics,list) or len(metrics)!=2 or not isinstance(metrics[0],dict) or any(
            primary.get(k)!=metrics[0].get(k) for k in ("key","box","labelKey","label","labelBox","value"))):
        return None
    if any(not isinstance(v,dict) or not _key(v.get("key")) or not _box(v.get("box")) or
           not isinstance(v.get("label"),str) or not v["label"].strip() or len(v["label"])>110
           for v in (field,*metrics)):
        return None
    tag=field.get("tag")
    if (len({d["key"],field["key"],*(m["key"] for m in metrics)})!=4 or
        not isinstance(tag,str) or tag.lower() not in ("input","textarea") or
        field.get("value") not in ("",*SAMPLES) or
        any(not _key(m.get("labelKey")) or not _box(m.get("labelBox")) for m in metrics) or
        len({m["labelKey"] for m in metrics})!=2):
        return None
    counts=tuple(_metric(m.get("value")) for m in metrics)
    if None in counts:
        return None
    return dict(d,input=dict(field,tag=tag.lower()),counts=counts)


def _identity(d):
    a=d["input"]
    return d["key"],d["stamp"],a["key"],a["label"],a["tag"],tuple(map(_metric_identity,d["metrics"]))


def _snapshot(page,d):
    return page.url,_identity(d),d["input"]["value"],d["counts"]


def _candidates(page,d):
    a=d["input"]
    if a["value"]=="" and d["counts"]==(0,0):
        i=0
    elif a["value"]==SAMPLES[0] and LINEAGE.get(page)==_snapshot(page,d):
        i=1
    else:
        return []
    return [dict(i=61000+i,id=a["key"],textMetricsKey=d["key"],textMetricsPhase=PROBES[i],
                 tag=TAG,type=TAG,label=("Count an example" if not i else "Count a second example"),
                 box=a["box"],form=False,textMetricsTarget=SAMPLES[i])]


def candidate_rows(page):
    d=_state(page)
    return _candidates(page,d) if d else []


def perform(page,row,probe,control=False):
    if probe not in PROBES or not isinstance(row,dict) or type(control) is not bool:
        raise Rejected("text_metrics_probe_not_permitted")
    before=_state(page)
    cand=next((x for x in _candidates(page,before) if x["textMetricsPhase"]==probe),None) if before else None
    if (not cand or any(cand[k]!=row.get(k) for k in
          ("id","textMetricsKey","textMetricsPhase","tag","type")) or
        not _near(cand["box"],row.get("box")) or
        ("textMetricsTarget" in row and row["textMetricsTarget"]!=cand["textMetricsTarget"])):
        raise Rejected("text_metrics_candidate_identity_changed")
    a=before["input"]
    old,wanted=a["value"],cand["textMetricsTarget"]
    url,ident=page.url,_identity(before)

    def current():
        d=_state(page)
        if (page.url!=url or not d or _identity(d)!=ident or
            not _near(d["input"]["box"],a["box"]) or
            any(not _near(u["labelBox"],v["labelBox"]) for u,v in zip(d["metrics"],before["metrics"]))):
            raise Rejected("text_metrics_left_original_scope")
        return d

    element=_element(page,a["key"])
    try:
        if (_snapshot(page,current())!=_snapshot(page,before) or not element.evaluate(
              _CHECK,dict(url=url,stamp=before["stamp"],box=a["box"],tag=a["tag"],value=old))):
            raise Rejected("text_metrics_native_input_changed")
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
    counts=after["counts"]
    if after_input!=(old if control else wanted):
        raise Rejected("text_metrics_native_input_did_not_hold")
    if control:
        if counts!=before["counts"]:
            raise Rejected("text_metrics_hover_changed_result")
    elif any(new==old or new<=0 for new,old in zip(counts,before["counts"])):
        raise Rejected("text_metrics_no_changed_passive_result")
    elif probe==PROBES[0]:
        LINEAGE[page]=_snapshot(page,after)
    else:
        LINEAGE.pop(page,None)
    x,y,w,h=a["box"]
    return dict(op=OP,key=before["key"],phase=probe,probe=probe,control=control,sameDocument=True,
                beforeValue=old,afterValue=after_input,targetValue=wanted,inputKey=a["key"],
                resultKey=after["result"]["key"],metricsKeys=[m["key"] for m in after["metrics"]],at=at,point=[(x+w/2)/W,(y+h/2)/H])
