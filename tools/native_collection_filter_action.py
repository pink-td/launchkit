"""Operate one declared local, sample-data category filter; keep true per-session baseline."""
from __future__ import annotations

import math
import re
import time
import weakref

KINDS=('filter:first','filter:contrast')
TAG='native-filter-action'
OP='filter_step'
URL=re.compile(r'https://preview\.invalid/(?!/)[^?#]{0,500}')
LINEAGE=weakref.WeakKeyDictionary()
CHECK=r"""(e,p)=>{
 if(location.href!==p.url||performance.timeOrigin!==p.stamp||!e.isConnected||
    e.form||e.matches(':disabled')||e.readOnly||!e.validity.valid||
    e.closest('form,nav,dialog,[role=dialog],a[href],[inert],[hidden],[aria-hidden=true]')||
    ['form','formaction','formmethod','formtarget','formnovalidate','popovertarget','commandfor','href'].some(k=>e.hasAttribute(k)))return false;
 if(!(p.tag==='select'&&e instanceof HTMLSelectElement&&!e.multiple||
      p.tag==='input'&&e instanceof HTMLInputElement&&e.type===p.type&&['search','text'].includes(e.type)))return false;
 const r=e.getBoundingClientRect(),v=[r.x,r.y,r.width,r.height];
 return e.value===p.value&&v.every((n,i)=>Number.isFinite(n)&&Math.abs(n-p.box[i])<=3)&&
    e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
}"""

class Rejected(ValueError):
    pass


def observe(page):
    from tools.native_collection_filter_widgets import observe as original
    return original(page) if isinstance(page.url,str) and URL.fullmatch(page.url) else None


def _identity(d):
    f,c=d['field'],d['collection']
    return (d['key'],d['stamp'],f['key'],f['tag'],f['type'],f['label'],c['key'],c['column'],
            tuple(h['text'] for h in c['headers']))


def _candidate(page,d):
    from tools.native_collection_filter_proof import probes
    identity=_identity(d);old=LINEAGE.get(page);f=d['field']
    if old:
        if (old['url']!=page.url or old['identity']!=identity or old['phase']!=KINDS[0] or f['value']!=old['value']):
            return None
        base=old['baseline'];phase=1
    else:
        if f['value']!='':return None
        base=d;phase=0
    variants=probes(base)
    if not isinstance(variants,(list,tuple)) or len(variants)!=2:return None
    q=variants[phase]
    if (not isinstance(q,dict) or not isinstance(q.get('value'),str) or not q['value'] or
        not isinstance(q.get('label'),str) or not q['label'] or q['value']==f['value']):
        return None
    row=dict(i=64000+phase,id=f['key'],tag=TAG,type=TAG,label=f['label'],box=f['box'],form=False,
             filterKey=d['key'],filterPhase=KINDS[phase])
    return row,q,base


def candidate_rows(page):
    d=observe(page)
    if not d:return []
    out=_candidate(page,d)
    return [out[0]] if out else []


def perform(page,row,probe,*,control):
    if probe not in KINDS or type(control) is not bool:raise Rejected('filter_invalid_probe')
    d=observe(page)
    if not d:raise Rejected('native_filter_workspace_disappeared')
    c=_candidate(page,d)
    if not c or c[0]['filterPhase']!=probe or any(row.get(k)!=c[0].get(k) for k in ('id','tag','type','filterKey','filterPhase')):
        raise Rejected('native_filter_control_not_reconfirmed')
    packed=row.get('box')
    if (not isinstance(packed,(list,tuple)) or len(packed)!=4 or
        any(type(v) not in (float,int) or not math.isfinite(v) for v in packed) or
        any(abs(x-y)>3 for x,y in zip(packed,c[0]['box']))):
        raise Rejected('native_filter_control_moved')
    from tools.native_collection_filter_widgets import selector
    f=d['field'];url=page.url;identity=_identity(d)
    loc=page.locator(selector(f['key']))
    if loc.count()!=1:raise Rejected('native_filter_control_ambiguous')
    el=loc.element_handle(timeout=1100)
    if not el:raise Rejected('native_filter_control_unavailable')
    _,q,base=c;expected=f['value'] if control else q['value']
    try:
        if not el.evaluate(CHECK,dict(f,url=url,stamp=d['stamp'])):
            raise Rejected('native_filter_control_identity_changed')
        at=time.monotonic()
        if control:el.hover(timeout=1250)
        elif f['tag']=='select':el.select_option(value=q['value'],timeout=1400)
        else:el.fill(q['value'],timeout=1400)
        page.wait_for_timeout(205)
        after=observe(page)
        if (not after or page.url!=url or _identity(after)!=identity or after['field']['value']!=expected):
            raise Rejected('native_filter_same_document_result_missing')
        if not control:
            LINEAGE[page]=dict(url=url,identity=identity,phase=probe,value=expected,baseline=base)
        return dict(sameDocument=True,control=control,stamp=d['stamp'],key=d['key'],phase=probe,
                    valueBefore=f['value'],valueAfter=expected,probeValue=q['value'],probeLabel=q['label'],
                    baseline=base,at=at)
    finally:
        el.dispose()
