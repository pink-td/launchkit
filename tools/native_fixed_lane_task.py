
"""Offline fixed-destination board probe: native task creation, inferred target, retained cards."""
import hashlib
import json
import time
from tools import native_local_record_proof as contract
from tools import native_task_lanes as optics

SAMPLE=('Review cedar ridge plan','Keep the rollout notes together')
SLOT=68136
TAG='fixed-lane-task'
KIND='native-fixed-lane-task'
SCOPE='native-original-fixed-task-lane/v1'
OP='fixed_lane_task_create'
PROBE='board:add-in-place'


class Rejected(Exception):
    pass


_OBSERVE=r"""() => {
 const clean=s=>String(s??'').trim().replace(/\s+/g,' ');
 const zones=[/^(to do|todo|backlog)$/i,/^(in progress|doing)$/i,/^(done|complete|completed)$/i];
 const bounds=e=>{
   if(!e||e.closest('[hidden],[inert],[aria-hidden=true]'))return null;
   const r=e.getBoundingClientRect(),s=getComputedStyle(e);
   return s.visibility==='visible'&&s.display!=='none'&&r.width>7&&r.height>7&&r.x>=0&&r.y>=0&&r.right<=innerWidth&&r.bottom<=innerHeight
     ?[r.x,r.y,r.width,r.height]:null;
 };
 const name=b=>clean(b.getAttribute('aria-label')||b.innerText);
 const id=e=>/^[a-zA-Z][a-zA-Z0-9_-]{0,59}$/.test(e?.id||'')&&document.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1;
 const mains=[...document.querySelectorAll('main,[role=main]')].filter(bounds);
 if(mains.length!==1)return null;
 const main=mains[0],headings=[...main.querySelectorAll('div,span,strong,h1,h2,h3,h4,[role=heading]')];
 if(headings.length>1200)return null;
 const cells=zones.map(q=>headings.filter(e=>bounds(e)&&!(e.closest('button,[draggable=true]')||e.children.length)&&q.test(clean(e.innerText))));
 if(cells.some(a=>a.length!==1))return null;
 let parent=cells[0][0].parentElement, lanes=null;
 while(parent&&main.contains(parent)){
   const columns=cells.map(([hit])=>[...parent.children].find(e=>e.contains(hit)));
   if(columns.every(x=>x&&bounds(x))&&new Set(columns).size===3){
      if(parent.children.length!==3||parent.querySelector('form,iframe'))return null;
      lanes=columns;break;
   }
   parent=parent.parentElement;
 }
 if(!lanes)return null;
 const group=[];
 for(let i=0;i<lanes.length;i++){
   const lane=lanes[i],cards=[...lane.querySelectorAll('[draggable=true]')];
   if(cards.length>80)return null;
   const records=[];
   for(const card of cards){
     const heads=[...card.querySelectorAll('h2,h3,h4,[role=heading]')].filter(bounds);
     const body=[...card.querySelectorAll('p')].filter(bounds);
     if(heads.length!==1||body.length>1||!clean(heads[0].innerText))return null;
     const range=document.createRange();range.selectNodeContents(heads[0]);const rb=range.getBoundingClientRect();
     if(rb.width<8||rb.height<8||rb.x<0||rb.y<0||rb.right>innerWidth||rb.bottom>innerHeight)return null;
     records.push({text:clean(heads[0].innerText),description:body.length?clean(body[0].innerText):'',glyph:[rb.x,rb.y,rb.width,rb.height]});
   }
   const head=document.createRange();head.selectNodeContents(cells[i][0]);const hb=head.getBoundingClientRect();
   group.push({name:clean(cells[i][0].innerText),headingBox:[hb.x,hb.y,hb.width,hb.height],records});
 }
 const buttons=[...new Set([...main.querySelectorAll('button'),...document.querySelectorAll('body > header button')])].filter(b=>
   id(b)&&bounds(b)&&!b.disabled&&!b.form&&!b.hasAttribute('formaction')&&/^(?:\+\s*)?(?:add(?: new)?|new|create) task$/i.test(name(b))&&!b.closest('[draggable=true]'));
 if(buttons.length!==1)return null;
 const aliases=e=>[clean(e.getAttribute('aria-label')),clean(e.getAttribute('placeholder')),...[...e.labels||[]].map(l=>clean(l.innerText))];
 const modals=[...document.querySelectorAll('dialog,[role=dialog],.modal')].filter(bounds);
 const dialogs=[];
 for(const m of modals){
   if(m.closest('form')||m.querySelector('form,select,iframe,[contenteditable]'))continue;
   const f=[...m.querySelectorAll('input,textarea')].filter(bounds);
   if(f.length!==2)continue;
   const title=f.find(e=>e.matches('input[type=text]')&&aliases(e).some(x=>/^(?:task )?(?:title|name)$/i.test(x)));
   const description=f.find(e=>e.matches('textarea')&&aliases(e).some(x=>/^(?:task )?description$/i.test(x)));
   const save=[...m.querySelectorAll('button')].filter(b=>bounds(b)&&id(b)&&!b.disabled&&!b.form&&!b.hasAttribute('formaction')&&/^(?:add|create) task$/i.test(name(b)));
   const cancel=[...m.querySelectorAll('button')].filter(b=>bounds(b)&&id(b)&&!b.disabled&&!b.form&&/^cancel$/i.test(name(b)));
   if(!id(title)||!id(description)||title.disabled||description.disabled||title.readOnly||description.readOnly||save.length!==1||cancel.length>1)continue;
   dialogs.push({title:title.id,description:description.id,button:save[0].id,cancel:cancel[0]?.id||null,
                 text:title.value,body:description.value,titleBox:bounds(title),descriptionBox:bounds(description),commitBox:bounds(save[0])});
 }
 if(dialogs.length>1)return null;
 return {stamp:performance.timeOrigin,opener:buttons[0].id,openerBox:bounds(buttons[0]),label:name(buttons[0]),group,dialog:dialogs[0]||null};
}"""


def observe(page):
    if not optics._local_entry(page.url):
        return None
    return page.evaluate(_OBSERVE)


def scope(s):
    return (s['opener'],tuple(z['name'] for z in s['group']))


def canonical(url,s):
    return contract.State(url,s['stamp'],tuple((z['name'],tuple((r['text'],r['description']) for r in z['records']))
                                               for z in s['group']))


def candidates(page):
    s=observe(page)
    if not s or s['dialog'] or any(r['text']==SAMPLE[0] for z in s['group'] for r in z['records']):
        return []
    return [dict(i=SLOT,tag=TAG,type='button',id=s['opener'],box=s['openerBox'],label=s['label'],hint='',form=False,
                 fixedBoardKey=':'.join((s['opener'],*(z['name'] for z in s['group']))))]


def _target(base,after):
    prior=dict(base.groups);new=dict(after.groups)
    if tuple(prior)!=tuple(new):return None
    changed=[key for key in prior if prior[key]!=new[key]]
    if len(changed)!=1:return None
    key=changed[0]
    if new[key].count(SAMPLE)!=1:return None
    i=new[key].index(SAMPLE)
    return key if new[key][:i]+new[key][i+1:]==prior[key] else None


def prove(negative,one,two):
    try:
        runs=(negative,one,two)
        replay=[contract.Replay(*(canonical(r['url'],r[k]) for k in ('before','after','reopened'))) for r in runs]
        if any(r['control'] is not (i==0) for i,r in enumerate(runs)):return None
        if any(scope(r[phase])!=scope(one['before']) for r in runs for phase in ('before','after','reopened')):return None
        key=_target(replay[1].before,replay[1].after)
        if key and contract.prove(replay[0],replay[1:],zone=key,item=SAMPLE):
            return key
    except (TypeError,KeyError,ValueError,AttributeError):
        return None
    return None


def perform(page,row,*,control,checkpoint=None,retain_result=True):
    pre=observe(page)
    if not pre or pre['dialog'] or row not in candidates(page):
        raise Rejected('fixed_task_board_identity_changed')
    url=page.url
    def same():
        raw=observe(page)
        if not raw or page.url!=url or scope(raw)!=scope(pre) or raw['stamp']!=pre['stamp']:
            raise Rejected('fixed_task_board_document_changed')
        return raw
    bad=[]
    def req(request):
        from urllib.parse import urlsplit
        u=urlsplit(request.url)
        if request.method!='GET' or (u.scheme,u.netloc)!=('https','preview.invalid'):
            bad.append(True)
    page.on('request',req)
    try:
        opened=time.monotonic()
        page.locator('#'+pre['opener']).click(timeout=1600)
        page.wait_for_timeout(340)
        f=same()['dialog']
        if not f or f['text'] or f['body']:raise Rejected('fixed_task_board_native_editor_not_blank')
        if checkpoint:checkpoint()
        at_title=time.monotonic()
        page.locator('#'+f['title']).fill(SAMPLE[0],timeout=1500)
        page.wait_for_timeout(210)
        if checkpoint:checkpoint()
        at_body=time.monotonic()
        page.locator('#'+f['description']).fill(SAMPLE[1],timeout=1500)
        page.wait_for_timeout(260)
        if checkpoint:checkpoint()
        ready=same()['dialog']
        if (not ready or tuple(ready[k] for k in ('title','description','button','cancel'))!=tuple(f[k] for k in ('title','description','button','cancel'))
            or (ready['text'],ready['body'])!=SAMPLE):
            raise Rejected('fixed_task_board_entry_not_confirmed')
        commit=time.monotonic()
        button=page.locator('#'+ready['button'])
        if control:
            button.hover(timeout=1400)
            if ready['cancel']:page.locator('#'+ready['cancel']).click(timeout=1400)
        else:button.click(timeout=1400)
        page.wait_for_timeout(500)
        a=same()
        if not control and (a['dialog'] or not _target(canonical(url,pre),canonical(url,a))):
            raise Rejected('fixed_task_board_result_missing')
        if control and canonical(url,a).groups!=canonical(url,pre).groups:
            raise Rejected('fixed_task_board_hover_changed_records')
        if bad:raise Rejected('fixed_task_board_attempted_service_request')
        action=dict(url=url,before=pre,after=a,control=control,commit=commit,commitBox=ready['commitBox'],
                    steps=[('click','Open task editor','',opened,pre['openerBox']),
                           ('fill','Write task title',SAMPLE[0],at_title,f['titleBox']),
                           ('fill','Write task description',SAMPLE[1],at_body,f['descriptionBox'])],
                    afterShot=optics._shot(page))
        return retain(page,action) if retain_result else action
    finally:page.remove_listener('request',req)


def retain(page,receipt):
    url=receipt['url'];pre=receipt['before'];a=receipt['after']
    reopen=getattr(page,'_studio_check_retained_state',None)
    if not callable(reopen):raise Rejected('fixed_task_board_reopen_unavailable')
    reopen()
    page.wait_for_timeout(425)
    post=observe(page)
    if (not post or post['dialog'] or page.url!=url or scope(post)!=scope(pre) or post['stamp']==pre['stamp']
        or canonical(url,post).groups!=canonical(url,a).groups):
        raise Rejected('fixed_task_board_original_state_not_retained')
    return dict(receipt,reopened=post,reopenedShot=optics._shot(page))


def _identity(s):
    return ':'.join((s['opener'],*(z['name'] for z in s['group'])))


def _sig(s):
    return hashlib.sha256(json.dumps(s.groups,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()


def final_match(r,surface):
    try:
        l=_target(canonical(r['url'],r['before']),canonical(r['url'],r['after']))
        return (not r['control'] and _identity(r['before'])==surface['key'] and l==surface['lane'] and
                _sig(canonical(r['url'],r['after']))==surface['afterSig'] and
                canonical(r['url'],r['after']).groups==canonical(r['url'],r['reopened']).groups)
    except (KeyError,TypeError,ValueError):
        return False


def _boxes(r,phase,target):
    zone=next(z for z in r[phase]['group'] if z['name']==target)
    glyph=next(c['glyph'] for c in zone['records'] if (c['text'],c['description'])==SAMPLE)
    return glyph,zone['headingBox']


def verify(negative,one,two,plan):
    try:
        if len(plan)!=1 or (plan[0]['op'],plan[0]['value'])!=(OP,PROBE):return None,0
        identity=_identity(one['before'])
        if plan[0]['row'].get('fixedBoardKey')!=identity:return None,0
        lane=prove(negative,one,two)
        if not lane:return None,0
        glyph,heading=_boxes(one,'after',lane)
        base=optics._patch(negative['reopenedShot'],glyph)
        ref=optics._patch(one['afterShot'],glyph)
        quality=[]
        for r in (one,two):
            for phase,buf in (('after','afterShot'),('reopened','reopenedShot')):
                g,h=_boxes(r,phase,lane)
                if any(abs(a-b)>2 for a,b in zip(g,glyph)) or any(abs(a-b)>2 for a,b in zip(h,heading)):return None,0
                crop=optics._patch(r[buf],glyph)
                if optics._px(crop,ref)>65:return None,0
                text=optics._patch(r[buf],heading)
                if text is None or text.getextrema()[1]-text.getextrema()[0]<32:return None,0
                quality.append(optics._px(crop,base))
        pixels=min(quality)
        if pixels<65:return None,0
        def roi(x):
            a,b,w,h=x
            return [(a+w/2)/1600,(b+h/2)/1000,w/1600,h/1000]
        result=roi(glyph)
        return dict(matched=[SAMPLE[0]],region=result,resultROI=result,targetROI=result,pixels=pixels,surface=dict(
            kind=KIND,scope=SCOPE,key=identity,lane=lane,laneROI=roi(heading),value=SAMPLE[0],description=SAMPLE[1],probe=PROBE,
            beforeSig=_sig(canonical(one['url'],one['before'])),afterSig=_sig(canonical(one['url'],one['after'])),
            resultROI=result,literalText=True,destinationInferred=True,independentPositiveReplays=2,independentPositiveReloads=2)),pixels
    except (AttributeError,KeyError,IndexError,TypeError,ValueError,OSError,StopIteration):
        return None,0
