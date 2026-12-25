"""Identify and confirm one offline task card in the original board lane."""
import hashlib
import io
import json
import math
import re
import time
from urllib.parse import urlsplit

OP='local_task_card_create'
PROBE='board:add-card'
KIND='native-local-task-card'
SCOPE=KIND+'/v1'
SAMPLE='Review color sample'
SLOT=68130
TAG='local-task-board'
_TOKEN=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,59}\Z')

_SCAN=r"""
() => {
 if(window!==top||location.origin!=='https://preview.invalid'||location.search||location.hash||
    innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1||
    document.querySelector('input[type=password],input[autocomplete="one-time-code"],input[autocomplete^="cc-"]')) return null;
 const norm=s=>(s||'').replace(/\s+/g,' ').trim();
 const id=e=> /^[A-Za-z][A-Za-z0-9_-]{0,59}$/.test(e?.id||'')&&document.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1;
 const safe='a[href],iframe,nav,aside,[inert],[hidden],[aria-hidden=true]';
 const rect=(e,hit=false)=>{
   if(!e||e.closest(safe))return null;
   const v=e.getBoundingClientRect(),s=getComputedStyle(e);
   if(v.width<8||v.height<8||v.left<0||v.top<0||v.right>innerWidth+.25||v.bottom>innerHeight+.25||
      Number(s.opacity)<.85||s.visibility!=='visible'||s.display==='none')return null;
   if(hit&&!e.contains(document.elementFromPoint(v.x+v.width*.5,v.y+v.height*.5)))return null;
   return [v.x,v.y,v.width,v.height];
 };
 const mains=[...document.querySelectorAll('main,[role=main]')].filter(e=>rect(e));
 if(mains.length!==1)return null;
 const main=mains[0];
 const elements=[...main.querySelectorAll('[data-status]')].filter(c=>rect(c)&&!c.parentElement.closest('[data-status]'));
 if(elements.length<2||elements.length>6||new Set(elements.map(e=>e.parentElement)).size!==1)return null;
 const lanes=[];
 for(const lane of elements){
   const token=lane.getAttribute('data-status');
   const heads=[...lane.querySelectorAll('h2,[role=heading][aria-level="2"]')].filter(e=>rect(e));
   const laneHeader=heads[0]?.parentElement;
   if(!/^[A-Za-z0-9][A-Za-z0-9_-]{0,28}$/.test(token)||heads.length!==1||!laneHeader)return null;
   const options=[...laneHeader.children].filter(x=>x!==heads[0]&&rect(x)&&/^[0-9]{1,2}$/.test(norm(x.innerText)));
   if(options.length!==1)return null;
   const cards=[];
   for(const card of lane.querySelectorAll('[draggable=true]')){
     if(!rect(card)||card.parentElement.closest('[draggable=true]'))return null;
     const hs=[...card.querySelectorAll('h3,[role=heading][aria-level="3"]')].filter(e=>rect(e));
     if(hs.length!==1||hs[0].querySelector('a,button,input'))return null;
     const h=hs[0], t=norm(h.innerText);
     if(!t||t.length>75||h.closest('a,button'))return null;
     const range=document.createRange();range.selectNodeContents(h);
     const b=range.getBoundingClientRect();
     if(b.width<19||b.height<10||b.left<0||b.top<0||b.right>1600||b.bottom>1000)return null;
     cards.push({text:t,box:[b.x,b.y,b.width,b.height]});
   }
   if(cards.length!==Number(options[0].innerText)||cards.length>12||
      new Set(cards.map(c=>c.text)).size!==cards.length)return null;
   const name=norm(heads[0].innerText);
   if(!name||name.length>40)return null;
   const headText=document.createRange();headText.selectNodeContents(heads[0]);
   const hb=headText.getBoundingClientRect();
   if(hb.width<18||hb.height<10||hb.left<0||hb.right>1600||hb.top<0||hb.bottom>1000)return null;
   lanes.push({token,name,box:rect(lane),headingBox:[hb.left,hb.top,hb.width,hb.height],cards});
 }
 if(new Set(lanes.map(c=>c.token)).size!==lanes.length||new Set(lanes.map(c=>c.name)).size!==lanes.length||
    lanes.reduce((n,c)=>n+c.cards.length,0)<1)return null;
 const openerAll=[...document.querySelectorAll('header button,main button')].filter(e=>
   id(e)&&!e.form&&!e.disabled&&!e.hasAttribute('popovertarget')&&rect(e)&&/^\+?\s*(?:add|new) task$/i.test(norm(e.innerText))&&!e.closest('[draggable=true]'));
 if(openerAll.length!==1)return null;
 const opener=openerAll[0];
 const forms=[...document.querySelectorAll('form')].filter(e=>rect(e,true));
 let dialog=null;
 if(forms.length){
   if(forms.length!==1)return null;
   const form=forms[0], outer=form.parentElement;
   if(!id(form)||!outer||['action','target','method','enctype','novalidate'].some(k=>form.hasAttribute(k))||
      form.querySelector('a[href],iframe,input[type=file],input[type=hidden],input[type=email],input[type=url]'))return null;
   const titles=[...outer.querySelectorAll('h2,[role=heading]')].filter(e=>rect(e)&&/^(?:add|new) task$/i.test(norm(e.innerText)));
   if(titles.length!==1)return null;
   const label=e=>norm([...e.labels||[]].map(l=>l.innerText).join(' ')||e.getAttribute('aria-label'));
   const field=[...form.querySelectorAll('input[type=text]')].filter(e=>
      id(e)&&rect(e,true)&&!e.disabled&&!e.readOnly&&/^(?:task )?title$/i.test(label(e)));
   const dest=[...form.querySelectorAll('select')].filter(e=>
      id(e)&&rect(e,true)&&!e.disabled&&!e.multiple&&/^(?:status|column|lane)$/i.test(label(e))&&
      e.options.length===lanes.length&&[...e.options].every(o=>!o.disabled&&lanes.some(c=>norm(o.label)===c.name&&o.value===c.token)));
   const commit=[...form.querySelectorAll('button[type=submit]')].filter(e=>
      id(e)&&rect(e,true)&&!e.disabled&&/^(?:add task|create task)$/i.test(norm(e.innerText))&&
      !['formaction','formtarget','formmethod','formenctype','command','popovertarget'].some(k=>e.hasAttribute(k)));
   const cancel=[...form.querySelectorAll('button[type=button]')].filter(e=>
      id(e)&&rect(e,true)&&!e.disabled&&/^cancel$/i.test(norm(e.innerText))&&!e.hasAttribute('popovertarget'));
   if([field,dest,commit,cancel].some(xs=>xs.length!==1))return null;
   dialog={form:form.id,input:field[0].id,select:dest[0].id,submit:commit[0].id,cancel:cancel[0].id,
      value:dest[0].value,text:field[0].value,box:rect(commit[0],true),fieldBox:rect(field[0],true),selectBox:rect(dest[0],true)};
 }
 return {stamp:performance.timeOrigin,lanes,opener:opener.id,box:rect(opener),dialog};
}
"""

class Rejected(ValueError):
    pass

def _local_entry(address):
    try:
        url=urlsplit(address)
        return (url.scheme=='https' and url.netloc=='preview.invalid' and not url.query and not url.fragment
                and url.path.endswith('.html') and not url.path.startswith('//'))
    except (TypeError,ValueError):
        return False


def observe(page):
    if not _local_entry(page.url):return None
    return page.evaluate(_SCAN)

def _state(r):
    return [(x['token'],x['name'],[c['text'] for c in x['cards']]) for x in r['lanes']]

def _plan(r):
    if not r or r['dialog'] or not (lanes:=_state(r)) or any(SAMPLE in x[2] for x in lanes):
        return None
    progress=[x[0] for x in lanes if x[1].casefold() in ('in progress','doing')]
    return progress[0] if len(progress)==1 else lanes[1][0]

def candidate_rows(page):
    o=observe(page)
    target=_plan(o)
    return [] if not target else [dict(i=SLOT,id=o['opener'],tag=TAG,type='button',hint='local task board',
                       label='Add task to board',form=False,box=o['box'],taskLaneKey=target)]

def _scope(a,b,reloaded=False):
    return (a and b and a['opener']==b['opener'] and (a['stamp']!=b['stamp'])==reloaded and
            [(c['token'],c['name']) for c in a['lanes']]==[(c['token'],c['name']) for c in b['lanes']])

def _delta(o,v,target,control):
    if not _scope(o,v) or v['dialog']:
        return False
    if control:return _state(v)==_state(o)
    for (k,n,old),(_,_,new) in zip(_state(o),_state(v)):
        if k==target:
            if new.count(SAMPLE)!=1 or [t for t in new if t!=SAMPLE]!=old:return False
        elif new!=old:return False
    return True

def _shot(page):
    return page.screenshot(type='jpeg',quality=92,caret='hide',timeout=2900)

def _action(page,row,probe,*,control,checkpoint):
    base=observe(page);target=_plan(base)
    if probe!=PROBE or type(control) is not bool or not isinstance(row,dict) or not target or row.get('taskLaneKey')!=target or row.get('id')!=base['opener']:
        raise Rejected('task_board_identity_not_bound')
    origin=page.url
    def get():
        s=observe(page)
        if page.url!=origin or not _scope(base,s):
            raise Rejected('task_board_context_changed')
        return s
    start=_shot(page)
    opened_at=time.monotonic()
    page.locator('#'+base['opener']).click(timeout=1700)
    page.wait_for_timeout(480)
    setup=get()['dialog']
    if not setup or setup['text']:
        raise Rejected('task_board_form_not_empty')
    field=page.locator('#'+setup['input'])
    if checkpoint:checkpoint()
    typed_at=time.monotonic()
    field.fill(SAMPLE,timeout=1500)
    page.wait_for_timeout(280)
    if checkpoint:checkpoint()
    chose_at=time.monotonic()
    page.locator('#'+setup['select']).select_option(value=target,timeout=1500)
    page.wait_for_timeout(290)
    if checkpoint:checkpoint()
    ready=get()['dialog']
    if not ready or any(ready[k]!=setup[k] for k in ('form','input','select','submit','cancel')) or ready['text']!=SAMPLE or ready['value']!=target:
        raise Rejected('task_board_input_or_destination_unconfirmed')
    before=time.monotonic()
    button=page.locator('#'+ready['submit'])
    if control:
        button.hover(timeout=1500)
        page.wait_for_timeout(240)
        if not get()['dialog']:
            raise Rejected('task_board_hover_closed_form')
        page.locator('#'+ready['cancel']).click(timeout=1500)
    else:button.click(timeout=1500)
    page.wait_for_timeout(600)
    live=get()
    if not _delta(base,live,target,control):
        raise Rejected('task_board_original_lane_outcome_mismatch')
    final=_shot(page)
    return dict(origin=origin,base=base,live=live,target=target,control=control,actionAt=before,
                startShot=start,liveShot=final,submitBox=ready['box'],steps=(
                   ('click','Open task form','',opened_at,base['box']),
                   ('fill','Write task title',SAMPLE,typed_at,setup['fieldBox']),
                   ('select','Choose board column',target,chose_at,setup['selectBox'])))


def retain(page,note):
    origin=note['origin']; live=note['live']
    reopen=getattr(page,'_studio_check_retained_state',None)
    if not callable(reopen):
        raise Rejected('task_board_reopen_unavailable')
    reopen()
    page.wait_for_timeout(425)
    after=observe(page)
    if page.url!=origin or not _scope(live,after,True) or after['dialog'] or _state(live)!=_state(after):
        raise Rejected('task_board_original_lane_not_retained')
    return dict(note,reopened=after,reopenedShot=_shot(page))

def perform(page,row,probe,*,control=False,checkpoint=None,retain_result=True):
    attempted=False
    def listener(request):
        nonlocal attempted
        origin=urlsplit(request.url)
        if request.method!='GET' or origin.scheme!='https' or origin.netloc!='preview.invalid':
            attempted=True
    page.on('request',listener)
    try:
        proof=_action(page,row,probe,control=control,checkpoint=checkpoint)
        if retain_result:proof=retain(page,proof)
        if attempted:raise Rejected('task_board_attempted_service_request')
        return proof
    finally:
        page.remove_listener('request',listener)


def _patch(buf,roi):
    if (not isinstance(buf,bytes) or not 100<=len(buf)<=3_500_000 or not isinstance(roi,list) or len(roi)!=4 or
            not all(type(q) in (int,float) and math.isfinite(q) for q in roi)):
        return None
    a,b,w,h=roi
    if not (0<=a<a+w<=1600 and 0<=b<b+h<=1000 and 10<=w<=900 and 8<=h<=150):return None
    from PIL import Image
    with Image.open(io.BytesIO(buf)) as im:
        if im.size!=(1600,1000):return None
        return im.convert('L').crop((int(a),int(b),min(1600,math.ceil(a+w)),min(1000,math.ceil(b+h))))

def _px(a,b):
    from PIL import ImageChops
    if a is None or b is None or a.size!=b.size:raise ValueError
    return sum(ImageChops.difference(a,b).histogram()[34:])

def verify(negative,one,two,plan):
    try:
        if len(plan)!=1 or (plan[0]['op'],plan[0]['value'])!=(OP,PROBE):return None,0
        target=one['target'];row=plan[0]['row']
        if not _local_entry(one['origin']) or row.get('taskLaneKey')!=target or row.get('id')!=one['base']['opener']:return None,0
        runs=(negative,one,two)
        stamps=set()
        for i,r in enumerate(runs):
            for state in ('base','reopened'):
                mark=r[state]['stamp']
                if type(mark) not in (int,float) or not math.isfinite(mark) or mark<=0 or mark in stamps:return None,0
                stamps.add(mark)
            if (r['origin']!=one['origin'] or r['control'] is not (i==0) or target!=_plan(r['base']) or
                _state(r['base'])!=_state(one['base']) or not _delta(r['base'],r['live'],target,i==0) or
                not _scope(r['live'],r['reopened'],True) or r['reopened']['dialog'] or _state(r['live'])!=_state(r['reopened'])):return None,0
        lane=next(x for x in one['live']['lanes'] if x['token']==target)
        box=next(c['box'] for c in lane['cards'] if c['text']==SAMPLE)
        valid=[];normal=None
        for r in (one,two):
            for phase,buf in (('live','liveShot'),('reopened','reopenedShot')):
                same=next(c['box'] for x in r[phase]['lanes'] if x['token']==target for c in x['cards'] if c['text']==SAMPLE)
                if any(abs(a-b)>2 for a,b in zip(box,same)):return None,0
                region=_patch(r[buf],box)
                if normal is None:normal=region
                if _px(region,normal)>65:return None,0
                valid.append(_px(region,_patch(negative['reopenedShot'],box)))
        count=min(valid)
        if count<65:return None,0
        x,y,w,h=box
        roi=[(x+w/2)/1600,(y+h/2)/1000,w/1600,h/1000]
        lane_box=lane['headingBox']
        for r in (one,two):
            for phase,buf in (('live','liveShot'),('reopened','reopenedShot')):
                record=next(l for l in r[phase]['lanes'] if l['token']==target)
                if any(abs(a-b)>2 for a,b in zip(lane_box,record['headingBox'])):return None,0
                image=_patch(r[buf],lane_box)
                if image is None or image.getextrema()[1]-image.getextrema()[0]<32:return None,0
        x,y,w,h=lane_box
        lane_roi=[(x+w/2)/1600,(y+h/2)/1000,w/1600,h/1000]
        digest=lambda s:hashlib.sha256(json.dumps(_state(s),ensure_ascii=True,separators=(',',':')).encode()).hexdigest()
        return dict(matched=[SAMPLE],region=roi,resultROI=roi,targetROI=roi,pixels=count,surface=dict(kind=KIND,scope=SCOPE,key=target,value=SAMPLE,
                   lane=lane['name'],laneKey=target,laneROI=lane_roi,probe=PROBE,beforeSig=digest(one['base']),afterSig=digest(one['live']),resultROI=roi,
                   literalText=True,independentPositiveReplays=2,independentPositiveReloads=2)),count
    except (AttributeError,KeyError,IndexError,TypeError,ValueError,OSError,StopIteration):
        return None,0
