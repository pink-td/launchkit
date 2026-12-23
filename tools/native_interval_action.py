"""Native transport for two bounded actions on one local interval chart."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_FLOOR
import math
import json
import re
import time
import weakref

from tools.numeric_panel_transport import Rejected

OP='interval_task'
PROBES=('interval:create','interval:extend')
TAG='native-interval-action'
NAME='Studio design review'
URL=re.compile(r'https://preview\.invalid/(?!/)[^?#]{0,500}')
KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,9})')
LINEAGE=weakref.WeakKeyDictionary()
W,H=1600,1000

_FIELD=r"""(e,p)=>{
 if(!(e instanceof HTMLInputElement)||e.form||e.readOnly||e.matches(':disabled')||
    e.closest('form,dialog,[role=dialog],[hidden],[inert],[aria-hidden=true]'))return false;
 return e.type===p.type&&(p.value==null||e.value===p.value&&e.validity.valid);
}"""


def _key(s):
    return isinstance(s,str) and bool(KEY.fullmatch(s))


def _row_key(s):
    return isinstance(s,str) and 0<len(s)<=140 and not any(c in s for c in '\r\n\x00')


def _box(b):
    return (isinstance(b,(list,tuple)) and len(b)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in b)
            and b[0]>=0 and b[1]>=0 and b[2]>=4 and b[3]>=4 and b[0]+b[2]<=W and b[1]+b[3]<=H)


def _layout_box(b):
    return (isinstance(b,(list,tuple)) and len(b)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in b)
            and min(b[2:])>=4 and -20000<=b[0] and b[0]+b[2]<=20000
            and -2000<=b[1] and b[1]+b[3]<=3000)


def _visible_own(r):
    bar=r.get('bar')
    if (not isinstance(bar,dict) or bar.get('visible') is not True or not _box(bar.get('box')) or
        not _box(bar.get('labelBox')) or r.get('barLabel')!=r.get('name')):return False
    x,y,w,h=bar['box'];a,b,c,d=bar['labelBox']
    return abs(y+h/2-b-d/2)<=max(h,d,40) and not (a+c<x-200 or x+w<a-200)


def _locator(page,key):
    if not _key(key):raise Rejected('interval_native_key_changed')
    if key.startswith('id:'):selector='[id='+json.dumps(key[3:])+']'
    else:selector='body'+''.join(f' > :nth-child({int(i)+1})' for i in key[4:].split('/'))
    loc=page.locator(selector)
    if loc.count()!=1:raise Rejected('interval_native_key_ambiguous')
    return loc


def _near(a,b):
    return _box(a) and _box(b) and max(abs(i-j) for i,j in zip(a,b))<=3


def _point(box):
    x,y,w,h=box
    return [(x+w/2)/W,(y+h/2)/H]


def _control(d):
    return isinstance(d,dict) and _key(d.get('key')) and _box(d.get('box'))


def _number(v):
    if isinstance(v,bool):return None
    try:
        d=Decimal(str(v))
        if d.is_finite() and Decimal(0)<=d<=Decimal(10000):return d
    except (InvalidOperation,ValueError):pass
    return None


def _observe(page,allow_draft=False):
    from tools import native_interval_widgets
    return native_interval_widgets.observe(page,allow_draft=True) if allow_draft else native_interval_widgets.observe(page)


def _state(page,allow_draft=False):
    if not URL.fullmatch(str(page.url)):return None
    x=_observe(page,allow_draft)
    if isinstance(x,list):
        if len(x)!=1:return None
        x=x[0]
    if (not isinstance(x,dict) or x.get('kind')!='native-interval-chart' or not _row_key(x.get('key')) or
        type(x.get('stamp')) not in (int,float) or not math.isfinite(x['stamp']) or x['stamp']<=0 or
        not _box(x.get('box')) or not _control(x.get('add')) or not isinstance(x.get('rows'),list) or len(x['rows'])>36):return None
    keys=[]
    for r in x['rows']:
        if (not isinstance(r,dict) or not _row_key(r.get('key')) or r['key'] in keys or
            not isinstance(r.get('name'),str) or len(r['name'])>160 or not _control(r.get('nameControl')) or
            not _control(r.get('durationControl')) or _number(r.get('duration')) is None or
            not isinstance(r.get('start'),dict) or type(r['start'].get('index')) is not int or
            not isinstance(r.get('bar'),dict) or type(r['bar'].get('visible')) is not bool or
            not _layout_box(r['bar'].get('box')) or not _layout_box(r['bar'].get('labelBox')) or
            (r['bar']['visible'] and not _visible_own(r))):return None
        keys.append(r['key'])
    draft=x.get('draft')
    if draft is not None and (not allow_draft or not isinstance(draft,dict) or
        not _row_key(draft.get('key')) or draft['key'] in keys or draft.get('name')!='' or
        not _control(draft.get('nameControl')) or not _control(draft.get('durationControl')) or
        not isinstance(draft.get('start'),dict) or type(draft['start'].get('index')) is not int or
        (draft.get('duration') is not None and _number(draft['duration']) is None)):return None
    return x


def _semantic(r):
    return (r['key'],r['name'],r['start']['index'],_number(r['duration']))


def _candidates(page,chart):
    c=[]
    seen=[r for r in chart['rows'] if r['name']==NAME]
    if not seen:
        a=chart['add']
        c.append(dict(i=57000,id=a['key'],intervalKey=chart['key'],intervalChartKey=chart['key'],intervalPhase=PROBES[0],
                      intervalRowKey=None,label='Add local task',tag=TAG,type=TAG,box=a['box'],form=False))
    elif len(seen)==1:
        r=seen[0];d=r['durationControl']
        if LINEAGE.get(page)==(chart['stamp'],chart['key'],r['key']) and _visible_own(r) and _next_duration(r) is not None:
            c.append(dict(i=57001,id=d['key'],intervalKey=chart['key'],intervalChartKey=chart['key'],intervalPhase=PROBES[1],
                          intervalRowKey=r['key'],label='Extend local task',tag=TAG,type=TAG,box=d['box'],form=False))
    return c


def candidate_rows(page):
    x=_state(page)
    return _candidates(page,x) if x else []


def _next_duration(r):
    d=r['durationControl'];current=_number(r['duration'])
    mn,mx=(_number(d.get(k)) for k in ('min','max'))
    step=Decimal(1) if d.get('step') is None else _number(d['step'])
    if None in (current,mn,mx,step) or not 0<step<=100 or not mn<=current<mx or (current-mn)%step!=0:return None
    for n in (1,2):
        nxt=current+step*n
        if nxt<=mx:return nxt
    return None


def _different_only(before,after,rowkey):
    return ([_semantic(x) for x in before if x['key']!=rowkey]==
            [_semantic(x) for x in after if x['key']!=rowkey])


def _field(page,control,typ,value=None):
    if not _control(control):raise Rejected('interval_native_field_missing')
    el=_locator(page,control['key'])
    if not el.evaluate(_FIELD,dict(type=typ,value=value)):raise Rejected('interval_native_field_changed')
    return el


def _value(v):
    return format(v.normalize(),'f')


def perform(page,row,probe,control=False):
    if probe not in PROBES or not isinstance(row,dict):raise Rejected('interval_probe_not_permitted')
    before=_state(page)
    candidate=next((r for r in _candidates(page,before) if r['intervalPhase']==probe),None) if before else None
    if (not candidate or any(candidate[k]!=row.get(k) for k in
        ('id','intervalKey','intervalChartKey','intervalPhase','intervalRowKey','tag','type')) or not _near(candidate['box'],row.get('box'))):
        raise Rejected('interval_candidate_identity_changed')
    url,stamp,chart=page.url,before['stamp'],before['key']
    intent=dict(name=NAME)
    setup=[]; rowkey=None; old=None; new=None; fields={'action':candidate['box']}
    def current(allow_draft=False):
        x=_state(page,allow_draft)
        if (not x or page.url!=url or x['stamp']!=stamp or x['key']!=chart or max(abs(a-b) for a,b in zip(x['box'][:2],before['box'][:2]))>3 or
            not _near(x['add']['box'],before['add']['box'])):
            raise Rejected('interval_original_document_or_chart_changed')
        prior={r['key']:r for r in before['rows']}
        for r in x['rows']:
            old=prior.get(r['key'])
            if not old:continue
            if any(abs(r[k]['box'][0]-old[k]['box'][0])>3 for k in ('nameControl','durationControl')):
                raise Rejected('interval_original_horizontal_layout_shifted')
        return x
    def member(state,k):
        r=[q for q in state['rows'] if q['key']==k]
        if len(r)!=1:raise Rejected('interval_owned_row_changed')
        return r[0]
    def verify_unchanged(seed,now,key):
        if not _different_only(seed['rows'],now['rows'],key):raise Rejected('interval_other_rows_changed')
    def at_op(el,hover=False):
        at=time.monotonic()
        if hover:el.hover(timeout=1450)
        else:el.click(timeout=1500)
        return at

    if probe==PROBES[0]:
        fresh=current()
        if fresh['add']['key']!=candidate['id'] or not _near(fresh['add']['box'],candidate['box']):
            raise Rejected('interval_add_changed')
        b=_locator(page,fresh['add']['key'])
        if not b.evaluate("""e=>e instanceof HTMLButtonElement&&!e.form&&!e.matches(':disabled')&&
                                  !e.closest('form,dialog,[role=dialog],a[href]')"""):
            raise Rejected('interval_add_not_safe_native_button')
        at=at_op(b,control)
        page.wait_for_timeout(125)
        latest=current(not control)
        if control:
            verify_unchanged(before,latest,None)
        else:
            prev={q['key'] for q in before['rows']}
            shown=latest['rows'] + ([latest['draft']] if latest.get('draft') else [])
            news=[q for q in shown if q['key'] not in prev]
            if len(news)!=1 or len(shown)!=len(prev)+1:raise Rejected('interval_add_not_exactly_one_row')
            r=news[0];rowkey=r['key'];verify_unchanged(before,latest,rowkey)
            fields['name']=r['nameControl']['box']
            el=_field(page,r['nameControl'],'text')
            write_at=time.monotonic()
            el.fill(NAME,timeout=1500)
            if not el.evaluate(_FIELD,dict(type='text',value=NAME)):raise Rejected('interval_new_name_rejected')
            el.press('Tab',timeout=1500)
            setup.append(dict(label='New task name',probe=NAME,at=write_at,box=fields['name']))
            end=current();q=member(end,rowkey);verify_unchanged(before,end,rowkey)
            if (q['name']!=NAME or not _visible_own(q) or q['start']['index']!=r['start']['index'] or
                r.get('duration') is not None and _number(q['duration'])!=_number(r['duration'])):
                raise Rejected('interval_new_name_not_native_result')
            fields['bar']=q['bar']['box']
            LINEAGE[page]=(stamp,chart,rowkey)
            new=_value(_number(q['duration']))
    else:
        rowkey=candidate['intervalRowKey']
        fresh=current();r=member(fresh,rowkey)
        if r['name']!=NAME or not _visible_own(r) or LINEAGE.get(page)!=(stamp,chart,rowkey):raise Rejected('interval_no_prior_native_create')
        d=r['durationControl']
        if d['key']!=candidate['id'] or not _near(d['box'],candidate['box']):raise Rejected('interval_duration_control_changed')
        target=_next_duration(r)
        if target is None:raise Rejected('interval_duration_outside_native_bounds')
        old=_value(_number(r['duration']));desired=_value(target)
        intent.update(beforeDuration=old,targetDuration=desired)
        fields['duration']=d['box'];fields['bar']=r['bar']['box']
        el=_field(page,d,'number')
        at=time.monotonic()
        if control:el.hover(timeout=1450)
        else:
            el.fill(desired,timeout=1500)
            if not el.evaluate(_FIELD,dict(type='number',value=desired)):raise Rejected('interval_duration_native_rejected')
            el.press('Tab',timeout=1500)
        end=current();q=member(end,rowkey);verify_unchanged(before,end,rowkey)
        if q['name']!=NAME or not _visible_own(q) or q['start']['index']!=r['start']['index'] or _number(q['duration'])!=_number(old if control else desired):
            raise Rejected('interval_duration_did_not_hold_same_row')
        new=_value(_number(q['duration']))
    return dict(key=chart,sectionKey=chart,rowKey=rowkey,probe=probe,phase=probe,intent=intent,
                name=NAME,beforeDuration=old,afterDuration=new,
                fieldBoxes=fields,point=_point(candidate['box']),setup=setup,
                setupAt=[r['at'] for r in setup],at=at,control=bool(control),sameDocument=True)
