"""Drive the bounded native horizontal slider of a declared CSS shadow generator."""
from __future__ import annotations
import math
import re
import time
import weakref

OP='shadow_step'
TAG='native-shadow-action'
PROBES=('shadow:first','shadow:contrast')
URL=re.compile(r'https://preview\.invalid/(?!/)[^?#]{0,500}')
LINEAGE=weakref.WeakKeyDictionary()
CHECK=r"""(e,p)=>{
 if(location.href!==p.url||performance.timeOrigin!==p.stamp||!(e instanceof HTMLInputElement)||
    e.type!=='range'||!e.isConnected||e.form||e.matches(':disabled')||e.readOnly||!e.validity.valid||
    e.closest('form,nav,dialog,[role=dialog],a[href],[inert],[hidden],[aria-hidden=true]')||
    ['form','formaction','formmethod','formtarget','popovertarget','commandfor'].some(k=>e.hasAttribute(k)))return false;
 const r=e.getBoundingClientRect(),v=[r.x,r.y,r.width,r.height];
 return !v.some((n,i)=>!Number.isFinite(n)||Math.abs(n-p.box[i])>3)&&e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))&&
        e.min.trim()!==''&&e.max.trim()!==''&&Number(e.min)===p.min&&Number(e.max)===p.max&&
        Number(e.step||'1')===p.step&&e.valueAsNumber===p.value;
}"""

class Rejected(ValueError):
    pass

def observe(page):
    from tools.native_shadow_widgets import observe as original
    return original(page) if isinstance(page.url,str) and URL.fullmatch(page.url) else None

def _identity(record):
    g=record['range'];t=record['target'];q=record['result']
    return (record['key'],record['stamp'],g['key'],t['key'],q['key'],g['min'],g['max'],g['step'])

def _position(record,previous=False):
    g=record['range'];x=g['value'];lo=g['min'];hi=g['max']
    if not all(type(n) is int for n in (x,lo,hi,g['step'])) or not -96<=lo<=x<=hi<=96 or hi-lo<24:return None
    if previous:
        if x==lo:return hi,'End'
        if x==hi:return lo,'Home'
        return None
    # Start by moving toward the far end; contrast reverses it on the same slider.
    return (lo,'Home') if x-lo>=hi-x else (hi,'End')

def candidate_rows(page):
    current=observe(page)
    if not current:return []
    identity=_identity(current);x=current['range']['value']
    prior=LINEAGE.get(page)
    if prior and prior!=(page.url,identity,x,'shadow:first'):return []
    target=_position(current,bool(prior))
    if not target or abs(target[0]-x)<12:return []
    phase=PROBES[1 if prior else 0];g=current['range']
    return [dict(i=63001 if prior else 63000,id=g['key'],tag=TAG,type=TAG,label=g['label'],box=g['box'],
                 shadowKey=current['key'],shadowPhase=phase,form=False)]

def perform(page,row,probe,*,control):
    if probe not in PROBES or type(control) is not bool:
        raise Rejected('shadow_invalid_probe')
    c=candidate_rows(page)
    if len(c)!=1 or c[0]['shadowPhase']!=probe or any(row.get(k)!=c[0][k] for k in ('id','tag','type','shadowKey','shadowPhase')):
        raise Rejected('shadow_native_target_not_reconfirmed')
    packed=row.get('box')
    if not isinstance(packed,(list,tuple)) or len(packed)!=4 or not all(type(v) in (int,float) and math.isfinite(v) for v in packed):
        raise Rejected('shadow_native_target_invalid_box')
    if any(abs(x-y)>3 for x,y in zip(packed,c[0]['box'])):
        raise Rejected('shadow_native_target_moved')
    from tools.native_shadow_widgets import selector
    before=observe(page)
    if not before:raise Rejected('shadow_native_preview_disappeared')
    g=before['range'];x=g['value'];identity=_identity(before);url=page.url
    target,button=_position(before,probe==PROBES[1])
    loc=page.locator(selector(g['key']))
    if loc.count()!=1:raise Rejected('shadow_native_target_not_unique')
    el=loc.element_handle(timeout=1200)
    if not el:raise Rejected('shadow_native_slider_absent')
    try:
        if not el.evaluate(CHECK,dict(g,url=url,stamp=before['stamp'])):
            raise Rejected('shadow_native_slider_identity_changed')
        at=time.monotonic()
        if control:el.hover(timeout=1350)
        else:el.press(button,timeout=1550)
        page.wait_for_timeout(200)
        after=observe(page)
        expected=x if control else target
        if page.url!=url or not after or _identity(after)!=identity or after['range']['value']!=expected:
            raise Rejected('shadow_native_result_not_observed')
        if not control:
            LINEAGE[page]=(url,identity,expected,probe)
        return dict(sameDocument=True,control=control,stamp=before['stamp'],key=before['key'],
                    phase=probe,oldX=x,newX=expected,wantedX=target,at=at)
    finally:
        el.dispose()
