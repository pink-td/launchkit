"""An empty, same-pane Markdown editor with explicit native Edit/View modes."""
from __future__ import annotations

import hashlib
import io
import math
import re
import time
from urllib.parse import urlsplit

OP = "markdown_heading_preview"
KIND = "native-markdown-heading-preview"
SCOPE = KIND + "/v1"
PROBE = "markdown:formatted-heading"
SAMPLE = "Cedar Ridge Field Notes"
SOURCE = "# " + SAMPLE
INDEX = 68121
TAG = "local-markdown-modes"
KEY = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,62}\Z")
_SCAN = r"""
() => {
 const prohibited='form,dialog,[role=dialog],[inert],[aria-hidden=true],[hidden],iframe';
 if(window!==top || location.origin!=='https://preview.invalid' || location.search || location.hash ||
    visualViewport?.scale!==1 || innerWidth!==1600 || innerHeight!==1000 ||
    document.querySelector('input[type=password],input[autocomplete="one-time-code"],input[autocomplete^="cc-"]'))
   return null;
 const allowedKey = /^[A-Za-z][A-Za-z0-9_-]{0,62}$/;
 const validId = e => allowedKey.test(e?.id || '') &&
   document.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1;
 const label=s=>s.trim().replace(/^[^\p{L}\p{N}]+/u,'').trim().replace(/\s+/g,' ').toLowerCase();
 const rect=(e,hit=false)=>{
   if(!e || !e.isConnected || e.closest(prohibited))return null;
   const b=e.getBoundingClientRect(); const s=getComputedStyle(e);
   if (s.visibility!=='visible'||s.display==='none'||Number(s.opacity)<.8||
       b.x<0||b.y<0||b.right>innerWidth+.25||b.bottom>innerHeight+.25||b.width<12||b.height<12) return null;
   if(hit&&!e.contains(document.elementFromPoint(b.x+b.width*.5,b.y+b.height*.5)))return null;
   return [b.x,b.y,b.width,b.height];
 };
 const editors=[...document.querySelectorAll('[contenteditable]')].filter(e=>
   !e.parentElement?.closest('[contenteditable]')&&rect(e,true));
 if(editors.length!==1)return null;
 const ed=editors[0], eb=rect(ed,true);
 if(!validId(ed)||ed.hasAttribute('data-private')||eb[2]<260||eb[3]<105||
    !['true','false','plaintext-only'].includes(ed.getAttribute('contenteditable')))return null;
 const selects=[];
 for(const e of document.querySelectorAll('select')){
   if(!validId(e)||!rect(e,true)||e.form||e.disabled||e.multiple||
      !/^(?:(?:editor|document|display|reading|markdown) )?mode$/i.test((e.getAttribute('aria-label')||e.title||'').trim()))continue;
   const opts=[...e.options];
   if(opts.length<2||opts.length>3||opts.some(o=>o.disabled||!/^[a-z][a-z0-9_-]{0,25}$/i.test(o.value)))continue;
   const by={};
   for(const o of opts){
     const name=label(o.label);
     const kind=/^(?:edit|write)(?: mode)?$/.test(name)?'edit':
       /^(?:view|preview|read(?:ing)?)(?: mode)?$/.test(name)?'view':
       /^source(?: mode)?$/.test(name)?'source':'';
     if(!kind||kind in by){by.invalid=true;break;}
     by[kind]=o.value;
   }
   if(!by.invalid&&by.edit&&by.view&&new Set(Object.values(by)).size===opts.length)
     selects.push([e,by.edit,by.view,by.source||null]);
 }
 if(selects.length!==1)return null;
 const [ctrl,edit,view,source]=selects[0], cb=rect(ctrl,true);
 if (cb[1]+cb[3]>eb[1]+1||eb[1]-cb[1]-cb[3]>180||
     cb[0]+cb[2]<eb[0]-30||cb[0]>eb[0]+eb[2]+30) return null;
 let owner=ed.parentElement, depth=0;
 while(owner&&owner!==document.body&&!owner.contains(ctrl)&&depth++<5)owner=owner.parentElement;
 if(!owner||owner===document.body||!owner.contains(ctrl)||owner.closest(prohibited))return null;
 if(ctrl.value!==edit&&ctrl.value!==view&&ctrl.value!==source)return null;
 const text=ed.innerText.replace(/\u200b/g,'').replace(/\u00a0/g,' ').trim();
 if(text.length>180||ed.querySelector('iframe,object,embed,input,select,textarea,[contenteditable],video,audio,img'))return null;
 const headings=[...ed.querySelectorAll('h1,h2,h3,h4,h5,h6,[role=heading]')];
 if(headings.length>1)return null;
 let heading=null;
 if(headings.length){
   const h=headings[0], b=rect(h,false);
   if(!b||h.tagName!=='H1'||h.hasAttribute('aria-hidden')||h.querySelector('a,button,input'))return null;
   const range=document.createRange();range.selectNodeContents(h);
   const g=range.getBoundingClientRect();
   if(g.width<32||g.height<13||g.x<eb[0]||g.y<eb[1]||
      g.right>eb[0]+eb[2]||g.bottom>eb[1]+eb[3]||
      !h.contains(document.elementFromPoint(g.x+g.width*.5,g.y+g.height*.5)))return null;
   heading={text:h.innerText.trim(),box:[g.x,g.y,g.width,g.height]};
 }
 return {id:ed.id,modeId:ctrl.id,edit,view,source,value:ctrl.value,editable:ed.isContentEditable,
         box:eb,modeBox:cb,text,heading,stamp:performance.timeOrigin};
}
"""


class Rejected(ValueError):
    pass


def _preview(url):
    try:
        u = urlsplit(url)
        return u.scheme == "https" and u.netloc == "preview.invalid" and bool(u.path.endswith(".html")) and not (u.query or u.fragment)
    except (ValueError, TypeError):
        return False


def _rect(b):
    return (isinstance(b,list) and len(b)==4 and
            all(type(v) in (int,float) and math.isfinite(v) for v in b) and
            0<=b[0]<b[0]+b[2]<=1600.25 and 0<=b[1]<b[1]+b[3]<=1000.25)


def _record(x):
    if not isinstance(x,dict) or not all(isinstance(x.get(k),str) and KEY.fullmatch(x[k]) for k in ('id','modeId','edit','view')):
        return None
    source=x.get('source')
    if source is not None and (not isinstance(source,str) or not KEY.fullmatch(source) or source in (x['edit'],x['view'])):
        return None
    legal={x['edit'],x['view']} | ({source} if source else set())
    if (x['id']==x['modeId'] or x['edit']==x['view'] or x.get('value') not in legal or
        type(x.get('editable')) is not bool or not isinstance(x.get('text'),str) or len(x['text'])>180 or
        type(x.get('stamp')) not in (int,float) or not math.isfinite(x['stamp']) or x['stamp']<=0 or
        not _rect(x.get('box')) or not _rect(x.get('modeBox'))):
        return None
    h=x.get('heading')
    if h is not None:
        if not isinstance(h,dict) or h.get('text')!=SAMPLE or not _rect(h.get('box')):
            return None
        a,b,w,z=x['box']; p,q,u,v=h['box']
        if not (a<=p<p+u<=a+w and b<=q<q+v<=b+z):
            return None
    return x


def observe(page):
    if not _preview(page.url):
        return None
    return _record(page.evaluate(_SCAN))


def _baseline(x):
    return bool(x and x['editable'] and x['value']==x['edit'] and not x['text'] and x.get('heading') is None)


def _scope(a,b,*,new_document=False):
    if not (a and b and (a['stamp']!=b['stamp'])==new_document and
            all(a.get(k)==b.get(k) for k in ('id','modeId','edit','view','source')) and
            all(all(abs(x-y)<=3 for x,y in zip(a[k],b[k])) for k in ('box','modeBox'))):
        return False
    return True


def candidate_rows(page):
    s=observe(page)
    if not _baseline(s):
        return []
    return [dict(i=INDEX,id=s['modeId'],tag=TAG,type='select',form=False,
                box=s['modeBox'],label='View formatted Markdown',hint='Edit and view Markdown text',markdownEditorId=s['id'])]


def _viewer(s,control=False):
    return (not s['editable'] and s['value']==s['view'] and s['text']==SAMPLE and
            ((s['heading'] is None) if control else (s['heading'] is not None and s['heading']['text']==SAMPLE)))


def _shot(page):
    return (time.monotonic(),page.screenshot(type='jpeg',quality=92,caret='hide',timeout=2800))


def perform(page,row,probe,*,control=False,checkpoint=None):
    if probe!=PROBE or type(control) is not bool or not isinstance(row,dict):
        raise Rejected('markdown_bad_request')
    before=observe(page)
    if not _baseline(before) or row.get('id')!=before['modeId'] or row.get('markdownEditorId')!=before['id']:
        raise Rejected('markdown_not_bound_to_empty_editor')
    original=page.url
    editor=page.locator('#'+before['id'])
    mode=page.locator('#'+before['modeId'])
    stamped=page.evaluate_handle('document')
    widget=editor.element_handle(timeout=1200)
    chooser=mode.element_handle(timeout=1200)
    if widget is None or chooser is None:
        raise Rejected('markdown_native_controls_gone')
    def same():
        if page.url!=original or not page.evaluate(
                'q=>q[0]===document && document.getElementById(q[3])===q[1] && document.getElementById(q[4])===q[2]',
                [stamped,widget,chooser,before['id'],before['modeId']]):
            raise Rejected('markdown_browsing_context_changed')
        s=observe(page)
        if not _scope(before,s):
            raise Rejected('markdown_native_scope_changed')
        return s
    start=_shot(page)
    entered=SOURCE if not control else SAMPLE
    try:
        editor.click(timeout=1600)
        same()
        typed_at=time.monotonic()
        page.keyboard.insert_text(entered)
        page.wait_for_timeout(360)
        typed=same()
        if not typed['editable'] or typed['value']!=typed['edit'] or typed['text']!=entered or typed.get('heading') is not None:
            raise Rejected('markdown_literal_not_visible')
        input_box=editor.evaluate(r"""(ed)=>{
            const walk=document.createTreeWalker(ed,NodeFilter.SHOW_TEXT);
            let node;
            while(node=walk.nextNode()){
              if(!node.textContent.trim())continue;
              const r=document.createRange();r.selectNode(node);
              const q=r.getBoundingClientRect();
              if(q.width>=15&&q.height>=12&&q.top>=0&&q.bottom<=1000&&q.left>=0&&q.right<=1600)
                 return [q.x,q.y,q.width,q.height];
            }
            return null;
        }""")
        if not _rect(input_box):
            raise Rejected('markdown_typed_region_not_visible')
        before_select=_shot(page)
        if checkpoint:
            checkpoint()
        at=time.monotonic()
        mode.select_option(value=before['view'],timeout=1600)
        page.wait_for_timeout(480)
        viewed=same()
        if not _viewer(viewed,control):
            raise Rejected('markdown_original_view_outcome_missing')
        early=_shot(page)
        page.wait_for_timeout(320)
        settled=same()
        if not _viewer(settled,control):
            raise Rejected('markdown_view_outcome_not_stable')
        end=_shot(page)
    finally:
        for h in (stamped,widget,chooser):
            h.dispose()
    return dict(control=control,before=before,typed=typed,viewed=viewed,settled=settled,
                screenshots=(start,before_select,early,end),at=at,typedAt=typed_at,original=original,inputBox=input_box)


def check_retained(page,receipt):
    """Optional; open only through the caller's existing one-use document gate."""
    reopen=getattr(page,'_studio_check_retained_state',None)
    if not callable(reopen) or page.url!=receipt.get('original'):
        return None
    before=receipt.get('settled')
    if not before or not _viewer(before,receipt['control']):
        return None
    reopen()
    if page.url!=receipt.get('original'):
        return None
    page.wait_for_timeout(800)
    st=observe(page)
    expected=SAMPLE if receipt['control'] else SOURCE
    if not _scope(before,st,new_document=True) or st['editable'] or st['value']!=st['view']:
        return None
    mode=page.locator('#'+st['modeId'])
    initially_rendered=_viewer(st,receipt['control']) if not receipt['control'] else False
    if st['text']==expected and st['heading'] is None:
        raw=st
    elif initially_rendered and st.get('source'):
        mode.select_option(value=st['source'],timeout=1500)
        page.wait_for_timeout(550)
        raw=observe(page)
        if not _scope(st,raw) or raw['value']!=st['source'] or not raw['editable'] or raw['text']!=expected or raw['heading'] is not None:
            return None
    else:
        return None
    mode.select_option(value=st['edit'],timeout=1500)
    page.wait_for_timeout(430)
    reopened=observe(page)
    if not _scope(st,reopened) or reopened['value']!=st['edit'] or not reopened['editable']:
        return None
    mode.select_option(value=st['view'],timeout=1500)
    page.wait_for_timeout(630)
    final=observe(page)
    return {'reopened':st,'retainedSource':raw,'restoredView':final,'initiallyRendered':initially_rendered,
            'shot':_shot(page)} if _scope(st,final) and _viewer(final,receipt['control']) else None


def verify_retained(negative,one,two,retentions):
    """Prove retained source and explicit re-render, not immediate-format durability."""
    if not isinstance(retentions,(tuple,list)) or len(retentions)!=3:
        return None
    try:
        original=[_proof_receipt(r,i==0) for i,r in enumerate((negative,one,two))]
        if not all(original) or len({r[0]['stamp'] for r in original})!=3:
            return None
        reopens=set()
        for i,(seq,witness) in enumerate(zip(original,retentions)):
            if not isinstance(witness,dict):
                return None
            initial,raw,result=(_record(witness.get(k)) for k in ('reopened','retainedSource','restoredView'))
            if (not _scope(seq[-1],initial,new_document=True) or not _scope(initial,raw) or not _scope(initial,result) or
                    initial['stamp'] in reopens or initial['stamp'] in {r[0]['stamp'] for r in original} or
                    initial['value']!=initial['view'] or initial['editable'] or
                    raw['text']!=(SAMPLE if i==0 else SOURCE) or raw['heading'] is not None or
                    (raw['editable'] and raw['value']!=raw.get('source')) or
                    (not raw['editable'] and raw['value']!=raw['view']) or not _viewer(result,i==0)):
                return None
            reopens.add(initial['stamp'])
            if i>0:
                roi=seq[-1]['heading']['box']
                if any(abs(x-y)>2 for x,y in zip(result['heading']['box'],roi)):
                    return None
                replay=_image(witness.get('shot'),roi)
                base=_image((one,two)[i-1]['screenshots'][-1],roi)
                if _contrast(replay,base)>65:
                    return None
        return dict(sameOriginalSourceAfterReload=True,explicitNativeRerenderAfterReload=True,
                    independentPositiveReloads=2,automaticHeadingPersistenceClaimed=False)
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):
        return None


def _image(shot,roi):
    from PIL import Image
    if not isinstance(shot,(tuple,list)) or len(shot)!=2 or type(shot[0]) not in (int,float) or not isinstance(shot[1],bytes) or len(shot[1])>3_500_000:
        return None
    with Image.open(io.BytesIO(shot[1])) as im:
        if im.size!=(1600,1000):
            return None
        x,y,w,h=roi
        return im.convert('L').crop((max(0,int(x)-2),max(0,int(y)-2),
                                    min(1600,math.ceil(x+w)+2),min(1000,math.ceil(y+h)+2)))


def _contrast(a,b):
    from PIL import ImageChops
    if a is None or b is None or a.size!=b.size:
        raise ValueError('unbound screenshot')
    return sum(ImageChops.difference(a,b).histogram()[35:])


def _proof_receipt(r,control):
    if not isinstance(r,dict) or r.get('control') is not control or not _preview(r.get('original')):
        return None
    start,t,v,s=(_record(r.get(k)) for k in ('before','typed','viewed','settled'))
    want=SAMPLE if control else SOURCE
    if (not _baseline(start) or not all(_scope(start,q) for q in (t,v,s)) or
        not t['editable'] or t['value']!=t['edit'] or t['text']!=want or t.get('heading') is not None or
        not all(_viewer(q,control) for q in (v,s))):
        return None
    shots=r.get('screenshots')
    if not isinstance(shots,(list,tuple)) or len(shots)!=4:
        return None
    if not all(isinstance(k,(list,tuple)) and len(k)==2 and type(k[0]) in (int,float) and math.isfinite(k[0]) for k in shots):
        return None
    if not all(type(r.get(k)) in (int,float) and math.isfinite(r[k]) for k in ('typedAt','at')):
        return None
    if not shots[0][0]<r['typedAt']<shots[1][0]<r['at']<shots[2][0]<shots[3][0]:
        return None
    return start,t,v,s


def _sig(editor,mode,value):
    return hashlib.sha256((SCOPE+'|'+editor+'|'+mode+'|'+value).encode()).hexdigest()


def state_at(state,surface):
    s=_record(state)
    if not s or not isinstance(surface,dict) or surface.get("scope")!=SCOPE or s["id"]!=surface.get("key") or s["modeId"]!=surface.get("modeKey"):
        return None
    if _viewer(s):return _sig(s["id"],s["modeId"],SAMPLE)
    if _baseline(s):return _sig(s["id"],s["modeId"],'')
    return None


def verify(negative,one,two,plan):
    if not isinstance(plan,list) or len(plan)!=1 or (plan[0].get('op'),plan[0].get('value'))!=(OP,PROBE):
        return None,0
    try:
        n,a,b=(_proof_receipt(r,i==0) for i,r in enumerate((negative,one,two)))
        if not all((n,a,b)) or len({n[0]['stamp'],a[0]['stamp'],b[0]['stamp']})!=3:
            return None,0
        row=plan[0].get('row',{})
        if row.get('id')!=a[0]['modeId'] or row.get('markdownEditorId')!=a[0]['id'] or not _rect(row.get('box')):
            return None,0
        if not all(_scope(a[0],q[0],new_document=True) for q in (n,b)) or len({r['original'] for r in (negative,one,two)})!=1:
            return None,0
        roi=a[-1]['heading']['box']
        if any(abs(x-y)>2 for st in (a[2],b[2],b[3]) for x,y in zip(roi,st['heading']['box'])):
            return None,0
        c,f,g=([_image(s,roi) for s in r['screenshots']] for r in (negative,one,two))
        d=min(_contrast(c[-1],f[-1]),_contrast(c[-1],g[-1]),_contrast(f[1],f[-1]),_contrast(g[1],g[-1]))
        if d<90 or max(_contrast(f[-1],g[-1]),_contrast(f[-2],f[-1]),_contrast(g[-2],g[-1]))>max(40,.28*d):
            return None,0
        x,y,w,h=roi
        norm=[(x+w/2)/1600,(y+h/2)/1000,w/1600,h/1000]
        sig=_sig(a[0]['id'],a[0]['modeId'],SAMPLE)
        return dict(matched=[SAMPLE],resultROI=norm,region=norm,targetROI=norm,pixels=d,
                    surface=dict(kind=KIND,scope=SCOPE,key=a[0]['id'],modeKey=a[0]['modeId'],probe=PROBE,
                                 value=SAMPLE,resultROI=norm,readOnly=True,literalText=True,plainTextControlUnformatted=True,
                                 beforeSig=_sig(a[0]['id'],a[0]['modeId'],''),
                                 independentPositiveReplays=2,afterSig=sig,persistenceProved=False)),d
    except (ValueError,TypeError,AttributeError,KeyError,IndexError,OSError):
        return None,0
