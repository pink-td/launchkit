"""Browser-native drag and drop for two owned synthetic Markdown files.

Use only within the caller's audited offline Chromium context and disposable
browser profile. Success of Input.dispatchDragEvent alone is not product proof.
"""
from __future__ import annotations

import hashlib
import math
import re
import weakref
from pathlib import Path

from tools import job_storage, markup_proof, media_workspace

ROOT=Path(__file__).resolve().parents[1]
ORIGIN='https://preview.invalid'
TAG='markdown-drop'
LABEL='Markdown file drop'
FILENAMES={'markup:heading':'studio-field-notes.md','markup:list':'studio-next-steps.md'}
_ANCHORS=weakref.WeakKeyDictionary()
_WATCHED=weakref.WeakSet()

OBSERVE_JS=r"""
(arg)=>{
 if(location.origin!=='https://preview.invalid'||!Number.isFinite(performance.timeOrigin)||window.visualViewport?.scale!==1)return null;
 const eps=.35;
 const bad='form,button,a[href],input,textarea,select,dialog,[role=dialog],[role=tooltip],iframe,object,embed,[contenteditable]:not([contenteditable=false]),[hidden],[inert],[aria-hidden=true],nav,header,footer';
 const risky=/\b(?:upload|send|share|publish|permission|login|sign[\s-]?in|password|account|credential|secret|token|payment|billing|private|e-mail|email)\b|上传|上傳|分享|发送|發送|发布|發布|登录|登入|密码|密碼|帳號|账号|付款|支付|隐私|隱私/i;
 const clean=v=>typeof v==='string'?v.trim().replace(/\s+/g,' ').slice(0,185):'';
 const text=e=>clean(e.innerText||e.getAttribute('aria-label'));
 const cue=v=>v.length>=6&&!risky.test(v)&&
       (/\b(?:drag(?:ging)?(?:\s+(?:and|&))?\s+drop|drop|drag)\b|拖放|拖拽|拖曳|arrastr(?:a|ar)|suelt(?:a|e)|seret|jatuhkan/i.test(v)) &&
       (/\bmarkdown\b|(?:^|\s|[("'）])\.md(?:\b|$)/i.test(v));
 function readingRank(e){
   const name=clean(e.getAttribute('aria-label'));
   if(e.matches('[role="document"]')||/(?:\b(?:preview|reader|rendered|reading|vista previa|pratinjau)\b|预览|預覽|阅读|閱讀)/i.test(name))return 3;
   const own=e.getAttribute('class')||'';
   const tokens=[e.id||'',...String(own).slice(0,240).split(/\s+/).slice(0,16)];
   if(tokens.some(v=>/^(?:reader|read(?:er|ing)[-_]?view|document[-_]?view|markdown[-_]?(?:preview|reader))$/i.test(v)))return 2;
   return e.matches('article,section,[role="region"]')?1:0;
 }
 function key(e){
   if(e.id&&/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&!risky.test(e.id)&&document.getElementById(e.id)===e)return 'id:'+e.id;
   const seq=[];
   for(let n=e;n&&n!==document.body&&seq.length<7;n=n.parentElement){
      if(!n.parentElement||n.parentElement.children.length>9999)return null;
      const k=Array.prototype.indexOf.call(n.parentElement.children,n);if(k<0)return null;
      seq.unshift(k);
      if(n.parentElement===document.body)return 'dom:'+seq.join('/');
   }
   return null;
 }
 function visible(e,reader=false){
   if(!e||e.closest(bad))return null;
   const b=e.getBoundingClientRect();
   // An empty-state wrapper may extend a real reading panel just below the
   // screen. Only that explicit, mostly visible native reader may be clipped;
   // our pointer and every evidence rectangle stay inside its visible portion.
   const down=reader&&b.y>=-eps&&Math.abs(window.scrollY)<=eps&&
                 b.height<=innerHeight*1.05&&b.bottom<=innerHeight*1.05+eps;
   if(!Number.isFinite(b.x)||!Number.isFinite(b.y)||b.width<10||b.height<10||
      b.x < -eps||b.y < -eps||b.right>innerWidth+eps||(b.bottom>innerHeight+eps&&!down))return null;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
       const s=getComputedStyle(n);
       if(s.visibility!=='visible'||s.display==='none'||Number(s.opacity)<.22)return null;
   }
   return b;
 }

 const feedbackBad='form,button,a,input,textarea,select,option,label,iframe,object,embed,dialog,details,summary,ul,ol,li,[role="list"],[role="listbox"],[role="button"],[role="link"],[role="dialog"],[role="menu"],[role="menuitem"],[role="textbox"],[contenteditable],[tabindex]:not([tabindex="-1"])';
 function hitOwn(e,z){
   if(!z||!(z===e||e.contains(z))||z.closest(bad))return false;
   // A fixed intercepting child is a transient layer, not the ordinary reader.
   for(let n=z;n&&n!==e;n=n.parentElement)if(getComputedStyle(n).position==='fixed')return false;
   return true;
 }
 function dragFeedback(z,e){
   for(let n=z,depth=0;n&&n!==document.body&&n!==document.documentElement&&depth<8;n=n.parentElement,depth++){
     if(n===e||n.contains(e))return false;
     if(getComputedStyle(n).position!=='fixed')continue;
     const b=visible(n),s=typeof n.innerText==='string'?n.innerText.trim():'';
     if(!b||Math.abs(b.x)>eps||Math.abs(b.y)>eps||Math.abs(b.right-innerWidth)>eps||
        Math.abs(b.bottom-innerHeight)>eps||n.matches(feedbackBad)||n.querySelector(feedbackBad)||
        n.querySelectorAll('*').length>36||s.length>150||!cue(clean(s)))return false;
     return true;
   }
   return false;
 }
 function region(e,inflight=null,allowFeedback=false){
   if(!e||!e.matches('main,article,section,div,[role="region"],[role="document"]')||
      risky.test(clean(e.getAttribute('aria-label')))||
      e.querySelector('form,iframe,object,embed,input[type=password],input[type=email]'))return null;
   const raw=visible(e,readingRank(e)>=2);if(!raw)return null;
   // Claim only measured, direct-hit visible geometry, never the scroll region.
   const x=Math.max(0,raw.x),y=Math.max(0,raw.y),right=Math.min(innerWidth,raw.right),bottom=Math.min(innerHeight,raw.bottom);
   const w=right-x,h=bottom-y;if(w<155||h<96)return null;
   let hit;
   if(inflight!==null){
      if(!Array.isArray(inflight)||inflight.length!==2||!inflight.every(Number.isFinite)||
         !(x<inflight[0]&&inflight[0]<right&&y<inflight[1]&&inflight[1]<bottom))return null;
      const n=document.elementFromPoint(...inflight);
      if(!hitOwn(e,n)&&!(allowFeedback&&dragFeedback(n,e)))return null;
      hit=inflight;
   }else{
      const positions=[[.51,.55],[.42,.65],[.62,.45]];
      hit=positions.map(([u,v])=>[x+w*u,y+h*v]).find(p=>hitOwn(e,document.elementFromPoint(...p)));
      if(!hit)return null;
   }
   const k=key(e);
   if(!k)return null;
   return {key:k,box:[x,y,w,h],point:hit,stamp:performance.timeOrigin,viewport:[innerWidth,innerHeight]};
 }
 function fromKey(k){
   if(typeof k!=='string')return null;
   if(/^id:[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(k))return document.getElementById(k.slice(3));
   if(!/^dom:[0-9]{1,4}(?:\/[0-9]{1,4}){0,6}$/.test(k))return null;
   let e=document.body;
   for(const part of k.slice(4).split('/')){e=e.children[Number(part)];if(!e)return null;}
   return e;
 }
 if(arg&&arg.key){
   const e=fromKey(arg.key),r=region(e,arg.during===true||arg.direct===true?arg.point:null,arg.during===true);
   return r&&r.key===arg.key?r:null;
 }
 const clues=Array.from(document.querySelectorAll('p,span,small,label,div,h1,h2,h3,[aria-label]')).slice(0,500);
 const picked=new Map();
 for(const e of clues){
    const s=text(e);if(!cue(s)||!visible(e))continue;
    const bb=e.getBoundingClientRect();
    const t=document.elementFromPoint(bb.x+bb.width/2,bb.y+bb.height/2);
    if(!t||!(t===e||e.contains(t)))continue;
    // Parents whose whole innerText happens to contain a descendant's visible
    // cue do not compete with the actual observed smallest announcement.
    if(Array.from(e.children).slice(0,12).some(c=>cue(text(c))&&visible(c)))continue;
    let best=null,bestRank=-1;
    for(let n=e,depth=0;n&&n!==document.body&&depth<6;n=n.parentElement,depth++){
      const r=region(n);if(!r)continue;
      const rank=readingRank(n);
      if(rank>bestRank){best=r;bestRank=rank;}
      if(rank===3)break;
    }
    if(best)picked.set(best.key,best);
    if(picked.size>1)return null;
 }
 return picked.size===1?[...picked.values()][0]:null;
}
"""


class DropRejected(ValueError):
    """The exact trusted local Markdown action was not available."""


def _path_url(page):
    from urllib.parse import urlsplit
    try:
        url=page.url
        info=urlsplit(url)
        if info.scheme=='https' and info.netloc=='preview.invalid' and not info.username and not info.password:
            return url
    except (AttributeError,ValueError,TypeError):pass
    return None


def _shape(r):
    if not isinstance(r,dict) or not isinstance(r.get('key'),str) or not markup_proof.KEY.fullmatch(r['key']):
        return False
    b,p,v=(r.get(k) for k in ('box','point','viewport'))
    if (not isinstance(b,list) or len(b)!=4 or not isinstance(p,list) or len(p)!=2 or not isinstance(v,list)
        or len(v)!=2 or any(type(t) is not int or not 640<=t<=2560 for t in v)
        or any(type(x) not in (int,float) or not math.isfinite(x) for x in [*b,*p,r.get('stamp')])):
        return False
    x,y,w,h=b
    return 155<=w<=v[0] and 96<=h<=v[1] and 0<=x<=v[0]-w and 0<=y<=v[1]-h and x<p[0]<x+w and y<p[1]<y+h


def _same(a,b):
    return (_shape(a) and _shape(b) and a['key']==b['key'] and a['stamp']==b['stamp'] and a['viewport']==b['viewport']
            and all(abs(x-y)<=5 for x,y in zip(a['box'],b['box'])))


def _eval(page,key=None,*,during_point=None,direct_point=None):
    args={'key':key} if key else None
    if key and during_point is not None:args.update(during=True,point=list(during_point))
    if key and direct_point is not None:args.update(direct=True,point=list(direct_point))
    try:r=page.evaluate(OBSERVE_JS,args)
    except Exception:return None
    return r if _shape(r) else None


def _current(page):
    # URL and timeOrigin both matter: same-URL reloads do not inherit an anchor.
    url=_path_url(page)
    rec=_ANCHORS.get(page)
    if not url or not rec or rec['url']!=url:
        _ANCHORS.pop(page,None);return None,None
    if rec.get('invalidated'):return None,None
    now=_eval(page,rec['first']['key'])
    if now and now['stamp']!=rec['first']['stamp']:
        _ANCHORS.pop(page,None);return None,None
    if not _same(rec['first'],now):
        rec['invalidated']=True;return None,None
    return rec,now


def _watch_navigation(page):
    if page in _WATCHED:return
    pointer=weakref.ref(page)
    def changed(frame):
        p=pointer()
        if p is not None and frame==p.main_frame:_ANCHORS.pop(p,None)
    page.on('framenavigated',changed)
    _WATCHED.add(page)


def _during_drag(page,key,point):
    """For the already-started native action only; never enroll or re-anchor."""
    rec=_ANCHORS.get(page)
    if (not rec or rec.get('invalidated') or rec['url']!=_path_url(page) or rec['first']['key']!=key):
        return False
    now=_eval(page,key,during_point=point)
    if not _same(rec['first'],now) or any(abs(x-y)>1 for x,y in zip(now['point'],point)):
        rec['invalidated']=True
        return False
    return True


def _settled(page,key,point):
    """Require the original, directly hittable reader after actual Drop."""
    rec=_ANCHORS.get(page)
    if not rec or rec.get('invalidated') or rec['first']['key']!=key:return None
    for attempt in range(6):
        if _ANCHORS.get(page) is not rec or _path_url(page)!=rec['url']:return None
        now=_eval(page,key,direct_point=point)
        if _same(rec['first'],now):return rec
        if now and now['stamp']!=rec['first']['stamp']:break
        if attempt<5:page.wait_for_timeout(35)
    rec['invalidated']=True
    return None


def anchor_key(page):
    """Return only the already enrolled, same live preview region."""
    rec,now=_current(page)
    return now['key'] if rec else None


def candidate_rows(page):
    url=_path_url(page)
    if not url:return []
    last,now=_current(page)
    if (_ANCHORS.get(page) or {}).get('invalidated'):return []
    if last and last['applied']:r=now
    else:
        r=_eval(page)
        if not r:
            _ANCHORS.pop(page,None);return []
        if not last or not _same(last['first'],r):
            _watch_navigation(page)
            _ANCHORS[page]={'url':url,'first':r,'applied':False}
    return [{'i':40000,'id':r['key'],'dropKey':r['key'],'label':LABEL,'tag':TAG,'type':TAG,
             'box':r['box'],'point':r['point'],'form':False,'hint':''}]


def _target(page,row,value):
    if not isinstance(value,str) or value not in FILENAMES or value not in markup_proof.SAMPLES:raise DropRejected('unsupported_builtin_markdown_sample')
    if (not isinstance(row,dict) or row.get('i')!=40000 or row.get('tag')!=TAG
        or row.get('dropKey',row.get('id'))!=row.get('id')):raise DropRejected('invalid_markdown_drop_target')
    got=candidate_rows(page)
    if not got or got[0]['id']!=row.get('id'):raise DropRejected('same_visible_markdown_reader_missing')
    before=row.get('box')
    if (not isinstance(before,(list,tuple)) or len(before)!=4
        or any(type(x) not in (int,float) or not math.isfinite(x) for x in before)
        or any(abs(x-y)>5 for x,y in zip(before,got[0]['box']))):
        raise DropRejected('markdown_drop_region_moved')
    return got[0]['point']


def _owned_sample(scratch,value):
    p=Path(scratch)
    # The caller already allocated this profile; do not allocate arbitrary
    # temporary folders or accept host files, even if they have suffix .md.
    if (not p.is_absolute() or not p.is_relative_to(ROOT) or p.resolve()!=p or not p.is_dir()
        or not re.fullmatch(r'capture-[a-z0-9_]+',p.name) or not job_storage.writable_media(p.parent)):
        raise DropRejected('markdown_drop_profile_not_owned')
    for n in (p,*p.parents):
        if n.is_symlink() or getattr(n,'is_junction',lambda:False)():raise DropRejected('markdown_drop_profile_is_linked')
        if n==ROOT:break
    mark=p/'.studio-profile-owned'
    if (mark.resolve()!=mark or not mark.is_file() or not 1<=mark.stat().st_size<=100
        or mark.read_text('ascii')!=p.parent.name):
        raise DropRejected('markdown_drop_profile_marker_mismatch')
    body=markup_proof.SAMPLES[value].encode('utf8')
    if not 1<=len(body)<=256:raise DropRejected('unexpected_markdown_sample_size')
    dst=p/FILENAMES[value]
    if dst.resolve()!=dst or dst.is_symlink():raise DropRejected('markdown_drop_target_is_linked')
    media_workspace.enough_for(p,4096)
    try:
        with dst.open('xb') as f:f.write(body)
    except FileExistsError:
        if not dst.is_file() or dst.stat().st_size!=len(body) or dst.read_bytes()!=body:
            raise DropRejected('markdown_drop_sample_already_conflicted') from None
    if dst.stat().st_nlink!=1:raise DropRejected('markdown_drop_sample_is_linked')
    return dst


def hover_drop(page,row,value):
    """A hover control never creates/attaches any data or sends drag events."""
    x,y=_target(page,row,value)
    page.mouse.move(x,y)
    return True


def apply_drop(page,row,value,scratch):
    """Dispatch one owned file with Chromium's trusted native input protocol."""
    x,y=_target(page,row,value)
    try:p=_owned_sample(scratch,value)
    except (OSError,ValueError,TypeError) as exc:
        if isinstance(exc,DropRejected):raise
        raise DropRejected('could_not_prepare_owned_markdown') from None
    session=None
    done=False
    started=False
    drag={'x':float(x),'y':float(y),'data':{'items':[],'files':[str(p)],'dragOperationsMask':1}}
    try:
        session=page.context.new_cdp_session(page)
        session.send('Input.dispatchDragEvent',{**drag,'type':'dragEnter'})
        started=True
        for phase in ('dragOver','drop'):
            page.wait_for_timeout(25)
            if not _during_drag(page,row['id'],(x,y)):
                raise DropRejected('markdown_drop_target_changed_during_drag')
            session.send('Input.dispatchDragEvent',{**drag,'type':phase})
        done=True
        rec=_settled(page,row['id'],(x,y))
        if not rec:raise DropRejected('markdown_drop_reader_not_visible_after_drop')
        rec['applied']=True
        return {'dropKey':row['id'],'sample':value,'delivery':'chromium-trusted-local-file-drop',
                'sha256':hashlib.sha256(markup_proof.SAMPLES[value].encode('utf8')).hexdigest()}
    except DropRejected:raise
    except Exception:raise DropRejected('native_file_drag_protocol_unavailable') from None
    finally:
        if session:
            if started and not done:
                try:session.send('Input.dispatchDragEvent',{**drag,'type':'dragCancel'})
                except Exception:pass
            try:session.detach()
            except Exception:pass
