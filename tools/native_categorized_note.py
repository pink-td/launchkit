
"""Native categorized, same-page note entry with independently retained record proof."""
import hashlib
import json
import time
from tools import native_local_record_proof as contract
from tools import native_task_lanes as optics

OP='local_categorized_note'
PROBE='local-categorized-note'
SCOPE='native-local-categorized-note/v1'
TAG='local-categorized-note'
SLOT=68135
KIND='native-local-categorized-note'
SAMPLE='Cedar Ridge field notes'


class Rejected(Exception):
    pass


_OBSERVE=r"""() => {
 const n=s=>String(s??'').trim().replace(/\s+/g,' ');
 const box=e=>{
   if(!e||e.closest('[hidden],[inert],[aria-hidden=true]'))return null;
   const r=e.getBoundingClientRect(),s=getComputedStyle(e);
   return s.visibility==='visible'&&s.display!=='none'&&r.width>7&&r.height>7&&r.x>=0&&r.y>=0&&r.right<=innerWidth&&r.bottom<=innerHeight
     ?[r.x,r.y,r.width,r.height]:null;
 };
 const id=e=>/^[a-zA-Z][a-zA-Z0-9_-]{0,59}$/.test(e?.id||'')&&document.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1;
 const label=e=>n(e.labels?.length===1?e.labels[0].innerText:'');
 const main=[...document.querySelectorAll('main')].filter(box);
 if(main.length!==1)return null;
 const forms=[...main[0].querySelectorAll('form')].filter(box);
 if(forms.length!==1)return null;
 const f=forms[0];
 if(!id(f)||f.hasAttribute('action')||f.hasAttribute('target')||f.hasAttribute('method'))return null;
 const controls=[...f.querySelectorAll('input,textarea,select')].filter(box);
 const input=controls.find(e=>e.matches('input[type=text]')&&/^note(?: text)?$/i.test(label(e)));
 const select=controls.find(e=>e.matches('select:not([multiple])')&&/^category$/i.test(label(e)));
 const btn=[...f.querySelectorAll('button[type=submit]')].filter(e=>box(e)&&/^(add|save|create) note$/i.test(n(e.innerText)));
 if(controls.length!==2||!id(input)||!id(select)||input.disabled||input.readOnly||select.disabled||
    btn.length!==1||btn[0].disabled||[...btn[0].attributes].some(a=>/^form/i.test(a.name)))return null;
 const opt=[...select.options].map(e=>[e.value,n(e.text),e.disabled||Boolean(e.closest('optgroup[disabled]'))]);
 if(opt.length<2||opt.length>8||opt.some(o=>!/^[a-zA-Z][a-zA-Z0-9 _-]{0,39}$/.test(o[0])||o[2]||!/^[a-zA-Z][a-zA-Z0-9 _-]{0,30}$/.test(o[1]))||
     new Set(opt.map(o=>o[1].toLowerCase())).size!==opt.length||new Set(opt.map(o=>o[0])).size!==opt.length)return null;
 const sections=[...main[0].querySelectorAll('section[aria-labelledby]')].filter(e=>{
   const h=document.getElementById(e.getAttribute('aria-labelledby'));
   return h&&e.contains(h)&&box(h)&&/^(?:your |saved |all )?notes$/i.test(n(h.innerText))&&!e.contains(f);
 });
 if(sections.length!==1)return null;
 const lists=[...sections[0].querySelectorAll('ul,ol')].filter(e=>!f.contains(e)&&!e.parentElement.closest('ul,ol'));
 if(lists.length!==1||!id(lists[0]))return null;
 const records=[];
 for(const li of lists[0].children){
   if(li.tagName!=='LI'||!box(li))return null;
   const parts=[...li.children];
   if(parts.length===0&&/^(?:you have no notes(?: yet)?|no notes(?: yet)?)[.!]?$/i.test(n(li.innerText))&&lists[0].children.length===1)continue;
   const ps=parts.filter(e=>e.matches('p')&&box(e)&&!e.children.length);
   const chips=[...li.querySelectorAll('span')].filter(e=>!e.children.length&&box(e)&&opt.some(o=>o[1].toLowerCase()===n(e.innerText).toLowerCase()));
   if(ps.length!==1||chips.length!==1||!n(ps[0].innerText))return null;
   const r=document.createRange();r.selectNodeContents(ps[0]);
   const rb=r.getBoundingClientRect();
   if(rb.width<8||rb.height<8||rb.x<0||rb.y<0||rb.right>innerWidth||rb.bottom>innerHeight)return null;
   records.push({text:n(ps[0].innerText),category:n(chips[0].innerText).toLowerCase(),textBox:[rb.x,rb.y,rb.width,rb.height],categoryBox:box(chips[0])});
 }
 const b=btn[0];
 return {stamp:performance.timeOrigin,form:f.id,input:input.id,select:select.id,list:lists[0].id,option:select.value,
         options:opt.map(o=>o.slice(0,2)),records,text:input.value,button:n(b.innerText),box:box(b),inputBox:box(input),selectBox:box(select)};
}"""


def observe(page):
    if not optics._local_entry(page.url):
        return None
    return page.evaluate(_OBSERVE)


def key(s):
    return ':'.join(s[k] for k in ('form','input','select','list'))


def _target(s):
    if not s or s['text'] or any(r['text']==SAMPLE for r in s['records']):
        return None
    return next(((v,l) for v,l in s['options'] if v!=s['option']),None)


def candidate_rows(page):
    s=observe(page)
    if not _target(s):
        return []
    return [dict(i=SLOT,tag=TAG,type='button',id=s['form'],label=s['button'],hint='',box=s['box'],form=False,localRecordKey=key(s))]


def state(url,s):
    return contract.State(url,s['stamp'],((s['list'],tuple((r['text'],r['category']) for r in s['records'])),))


def perform(page,row,probe,*,control,checkpoint=None,retain_result=True):
    base=observe(page)
    target=_target(base)
    if probe!=PROBE or not target or row.get('localRecordKey')!=key(base) or row.get('id')!=base['form']:
        raise Rejected('categorized_note_context_unverified')
    origin=page.url
    def get():
        s=observe(page)
        if not s or page.url!=origin or key(s)!=key(base) or s['stamp']!=base['stamp'] or s['options']!=base['options']:
            raise Rejected('categorized_note_document_changed')
        return s
    attempted=[]
    def monitor(req):
        from urllib.parse import urlsplit
        u=urlsplit(req.url)
        if req.method!='GET' or (u.scheme,u.netloc)!=('https','preview.invalid'):
            attempted.append(True)
    page.on('request',monitor)
    try:
        start=optics._shot(page)
        if checkpoint:checkpoint()
        typed=time.monotonic()
        page.locator('#'+base['input']).fill(SAMPLE,timeout=1500)
        page.wait_for_timeout(330)
        if checkpoint:checkpoint()
        chose=time.monotonic()
        page.locator('#'+base['select']).select_option(value=target[0],timeout=1500)
        page.wait_for_timeout(330)
        if checkpoint:checkpoint()
        ready=get()
        if ready['text']!=SAMPLE or ready['option']!=target[0] or state(origin,ready)!=state(origin,base):
            raise Rejected('categorized_note_setup_not_confirmed')
        button=page.locator('#'+base['form']+' button[type=submit]')
        act=time.monotonic()
        if control:button.hover(timeout=1500)
        else:button.click(timeout=1500)
        page.wait_for_timeout(560)
        live=get()
        if len(live['records'])!=len(base['records'])+int(not control):
            raise Rejected('categorized_note_native_delta_not_observed')
        receipt=dict(origin=origin,base=base,live=live,target=target,control=control,
                     actionAt=act,submitBox=ready['box'],startShot=start,liveShot=optics._shot(page),
                     steps=[('fill','Write a note',SAMPLE,typed,base['inputBox']),
                            ('select','Choose '+target[1],target[0],chose,base['selectBox'])])
        if retain_result:receipt=retain(page,receipt)
        if attempted:raise Rejected('categorized_note_attempted_service_request')
        return receipt
    finally:
        page.remove_listener('request',monitor)


def retain(page,r):
    check=getattr(page,'_studio_check_retained_state',None)
    if not callable(check):raise Rejected('categorized_note_reopen_unavailable')
    check()
    page.wait_for_timeout(425)
    s=observe(page)
    if (not s or page.url!=r['origin'] or key(s)!=key(r['base']) or s['options']!=r['base']['options'] or
        s['stamp']==r['live']['stamp'] or state(page.url,s).groups!=state(page.url,r['live']).groups):
        raise Rejected('categorized_note_not_retained')
    return dict(r,reopened=s,reopenedShot=optics._shot(page))


def _native(r,phase):
    return next(x for x in r[phase]['records'] if x['text']==SAMPLE and x['category']==r['target'][1].lower())


def _pair(r):
    return contract.Replay(*(state(r['origin'],r[k]) for k in ('base','live','reopened')))


def _sig(state):
    return hashlib.sha256(json.dumps(state.groups,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()


def final_match(r,surface):
    try:
        record=_native(r,'live')
        return (r['target']==(surface['categoryKey'],surface['category']) and _native(r,'reopened')['category']==record['category']
                and key(r['base'])==surface['key'] and _sig(_pair(r).after)==surface['afterSig']
                and _pair(r).after.groups==_pair(r).reopened.groups)
    except (KeyError,TypeError,StopIteration):
        return False


def verify(negative,one,two,plan):
    try:
        if len(plan)!=1 or (plan[0]['op'],plan[0]['value'])!=(OP,PROBE):return None,0
        identity=key(one['base'])
        target=one['target']
        if plan[0]['row'].get('localRecordKey')!=identity:return None,0
        for r,control in ((negative,True),(one,False),(two,False)):
            if (r['control'] is not control or r['target']!=target or _target(r['base'])!=target or
                any(key(r[k])!=identity for k in ('base','live','reopened'))):
                return None,0
        if not contract.prove(_pair(negative),(_pair(one),_pair(two)),zone=one['base']['list'],item=(SAMPLE,target[1].lower())):
            return None,0
        boxes=_native(one,'live')
        counts=[]
        for loc in ('textBox','categoryBox'):
            box=boxes[loc]; baseline=optics._patch(negative['reopenedShot'],box)
            reference=None
            for r in (one,two):
                for phase,shot in (('live','liveShot'),('reopened','reopenedShot')):
                    if any(abs(a-b)>2 for a,b in zip(box,_native(r,phase)[loc])):return None,0
                    shot=optics._patch(r[shot],box)
                    if reference is None:reference=shot
                    if optics._px(shot,reference)>65:return None,0
                    counts.append(optics._px(shot,baseline))
        pixels=min(counts)
        if pixels<50:return None,0
        def roi(box):
            x,y,w,h=box
            return [(x+w/2)/1600,(y+h/2)/1000,w/1600,h/1000]
        rc=roi(boxes['textBox'])
        return dict(matched=[SAMPLE],region=rc,resultROI=rc,targetROI=rc,pixels=pixels,surface=dict(
            kind=KIND,scope=SCOPE,key=identity,value=SAMPLE,category=target[1],categoryKey=target[0],categoryROI=roi(boxes['categoryBox']),
            resultROI=rc,probe=PROBE,literalText=True,beforeSig=_sig(_pair(one).before),afterSig=_sig(_pair(one).after),independentPositiveReplays=2,independentPositiveReloads=2)),pixels
    except (AttributeError,KeyError,IndexError,TypeError,ValueError,OSError,StopIteration):
        return None,0
