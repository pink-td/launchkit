"""Native local quiz progression, without solving or grading answers."""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import weakref
from urllib.parse import urlsplit

W,H=1600,1000
SCOPE='native-local-quiz-v1'
OP='quiz_step'
TAG='native-quiz-control'
PROBES=('quiz:start','quiz:choose','quiz:save','quiz:next')
LABELS=('Start quiz','Choose first visible option','Save selection','Next question')
_ANCHORS=weakref.WeakKeyDictionary()
_WATCHED=weakref.WeakSet()
SCAN=r"""
(anchor)=>{
 if(location.origin!=='https://preview.invalid'||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||Math.abs(scrollX)>.35||Math.abs(scrollY)>.35)return null;
 const disallowed='form,a[href],dialog,[role=dialog],iframe,object,embed,nav,[role=menu],[hidden],[inert],[aria-hidden=true],[contenteditable]:not([contenteditable=false])';
 const hazard=/(?:\b(?:exam(?:ination)?|proctor(?:ed|ing)?|assessment for credit|student id|password|login|log in|sign in|sign up|register|credential|payment|submit to server|school account|grading portal)\b|登录|注册|监考|考试|密码|付款)/i;
 const clean=x=>String(x||'').trim().replace(/\s+/g,' ');
 const safeText=(x,max=220)=>x.length>0&&x.length<=max&&!hazard.test(x)&&!/https?:\/\/|[\w+.%-]+@[\w.-]+\.[a-z]{2,}/i.test(x);
 const blocked=el=>!el||el.closest(disallowed);
 function box(el,hit=false){
   if(blocked(el))return null;
   const b=el.getBoundingClientRect();
   if(![b.x,b.y,b.width,b.height].every(Number.isFinite)||b.width<5||b.height<5||
      b.x<-.35||b.y<-.35||b.right>innerWidth+.35||b.bottom>innerHeight+.35)return null;
   for(let e=el;e&&e!==document.documentElement;e=e.parentElement){
     const s=getComputedStyle(e);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.4)return null;
   }
   const x=Math.max(0,b.x),y=Math.max(0,b.y),w=Math.min(innerWidth,b.right)-x,h=Math.min(innerHeight,b.bottom)-y;
   if(hit){const z=document.elementFromPoint(x+w/2,y+h/2);if(!z||!(z===el||el.contains(z))||z.closest('form,a[href],dialog,[role=dialog],iframe,[inert],[hidden]'))return null;}
   return [x,y,w,h];
 }
 function textBox(el,text){
   const b=box(el);if(!b)return null;
   const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
   let n, r=null,count=0;
   while((n=walker.nextNode())&&count++<32){
     const v=clean(n.nodeValue);if(v!==text||blocked(n.parentElement))continue;
     const range=document.createRange();range.selectNodeContents(n);
     if(range.getClientRects().length!==1)continue;
     const q=range.getBoundingClientRect();
     if(q.width>=5&&q.height>=5&&q.left>=b[0]-.35&&q.top>=b[1]-.35&&q.right<=b[0]+b[2]+.35&&q.bottom<=b[1]+b[3]+.35){
       if(r)return null;r=[q.x,q.y,q.width,q.height];
     }
   }
   return r||b;
 }
 function union(rs){
   const x=Math.min(...rs.map(q=>q[0])),y=Math.min(...rs.map(q=>q[1]));
   return [x,y,Math.max(...rs.map(q=>q[0]+q[2]))-x,Math.max(...rs.map(q=>q[1]+q[3]))-y];
 }
 const orient=/\b(?:quiz(?:zes)?|trivia|knowledge challenge)\b|(?:答题|问答|小测)/i;
 const heads=Array.from(document.querySelectorAll('h1,h2,[role=heading]')).slice(0,70).filter(e=>box(e));
 const bodyTitle=clean(document.title);
 const anchored=anchor&&anchor.path===location.pathname&&Number.isFinite(anchor.stamp)&&anchor.stamp===performance.timeOrigin;
 const fresh=safeText(bodyTitle)&&orient.test(bodyTitle)||heads.some(e=>safeText(clean(e.innerText))&&orient.test(clean(e.innerText)));
 if(hazard.test(bodyTitle)||heads.some(e=>hazard.test(clean(e.innerText)))||!(fresh||anchored))return null;
 if(Array.from(document.querySelectorAll('input[type=password],input[type=email],input[autocomplete=username]')).some(e=>box(e)))return null;
 const disabled=c=>!!c.disabled||c.getAttribute('aria-disabled')==='true';
 const buttons=[];
 for(const e of Array.from(document.querySelectorAll('button,input[type=button]')).slice(0,140)){
   if(e.form||e.closest('form')||e.hasAttribute('formaction')||e.hasAttribute('formtarget')||e.hasAttribute('formmethod'))continue;
   const t=clean(e.getAttribute('aria-label')||e.innerText||e.value),b=box(e,true);
   if(b&&safeText(t,80))buttons.push({t,b,disabled:disabled(e)});
 }
 const start=buttons.filter(x=>/^(?:start(?: (?:the|this|a))? quizz?|begin(?: (?:the|this|a))? quizz?|play quizz?|start trivia|begin trivia|开始(?:答题|问答|小测)|開始(?:答題|問答|小測))[! .…»›→]*$/i.test(x.t));
 const href=location.pathname;
 if(!/^\/[A-Za-z0-9_./%~-]{0,170}$/.test(href))return null;
 const ctx={kind:'native-quiz',key:href,stamp:performance.timeOrigin};
 const radios=[];
 const visibleInputs=Array.from(document.querySelectorAll('input[type=radio]')).slice(0,140).filter(e=>{
   if(blocked(e))return false;
   return !!box(e)||Array.from(e.labels||[]).some(l=>l.control===e&&l.contains(e)&&box(l,true));
 });
 if(visibleInputs.length===0){
   if(!fresh||start.length!==1||start[0].disabled)return null;
   return {...ctx,stage:'intro',box:start[0].b,startBox:start[0].b};
 }
 if(start.length>0||visibleInputs.length<3||visibleInputs.length>6)return null;
 for(const e of visibleInputs){
   if(e.form||e.closest('form')||disabled(e)||!e.name||!Array.from(e.labels||[]).length)return null;
   const ls=Array.from(e.labels||[]).filter(l=>box(l));
   if(ls.length!==1||ls[0].control!==e)return null;
   const label=ls[0], inside=label.contains(e), t=clean(label.innerText);
   const b=box(e,true)||(inside?box(label,true):null),lb=textBox(label,t);
   if(!e.matches('input[type=radio]')||e.hidden||!b)return null;
   if(!b||!lb||!safeText(t,145)||Math.abs(lb[0]-b[0])>500||Math.abs(lb[1]-b[1])>55)return null;
   radios.push({name:e.name,t,b,lb,checked:!!e.checked});
 }
 if(new Set(radios.map(r=>r.name)).size!==1||new Set(radios.map(r=>r.t.toLowerCase())).size!==radios.length||
    radios.filter(r=>r.checked).length>1)return null;
 radios.sort((a,b)=>a.b[1]-b.b[1]||a.b[0]-b.b[0]);
 const rb=union(radios.flatMap(r=>[r.b,r.lb]));
 if(rb[2]>960||rb[3]>580)return null;
 const lineElems=Array.from(document.querySelectorAll('h1,h2,h3,h4,p,span,div,legend,[role=status]')).slice(0,1400);
 const ords=[];
 const questions=[];
 for(const e of lineElems){
   if(!box(e)||Array.from(e.children).some(c=>clean(c.innerText)===clean(e.innerText)&&box(c)))continue;
   const t=clean(e.innerText);
   if(!safeText(t))continue;
   const b=textBox(e,t);
   if(!b||b[1]>rb[1]+20||b[1]<rb[1]-340||Math.abs(b[0]-rb[0])>800)continue;
   const m=t.match(/^(?:question\s+(\d{1,3})(?:\s*(?:of|\/)\s*(\d{1,3}))?|第\s*(\d{1,3})\s*题)(?:\s*[:.\-–]\s*(.+))?$/i)||
           t.match(/^(?:question\s+)?(\d{1,3})\s*(?:of|\/)\s*(\d{1,3})$/i)||
           (e.matches('h1,h2,h3,h4,legend,[role=heading]')?t.match(/^(\d{1,3})[.)]\s+()(?:())(.{8,180})$/):null);
   if(m){
      const n=Number(m[1]||m[3]),total=m[2]?Number(m[2]):null;
      if(n>0&&n<=100&&(!total||n<=total))ords.push({n,total,b});
      if(m[4]&&safeText(m[4],180))questions.push({t:m[4],b,rank:0});
      continue;
   }
   if(t.length<8||t.length>180||orient.test(t)&&!/[?？]$/.test(t))continue;
   if(/[?？]$/.test(t)||e.matches('h2,h3,h4,legend,[role=heading]'))
      questions.push({t,b,rank:/[?？]$/.test(t)?1:2});
 }
 const uniq=(a,key)=>a.filter((x,i)=>a.findIndex(y=>key(x)===key(y))===i);
 const nn=uniq(ords,x=>String(x.n)+':'+String(x.total));
 if(nn.length!==1)return null;
 questions.sort((a,b)=>a.rank-b.rank||b.b[1]-a.b[1]);
 const qs=uniq(questions,x=>x.t.toLowerCase());
 if(!qs.length||qs.length>1&&qs[0].rank===qs[1].rank&&Math.abs(qs[0].b[1]-qs[1].b[1])<45)return null;
 const n=nn[0],q=qs[0];
 const next=buttons.filter(x=>/^(?:next(?: question)?|下一题|下一題)[ .…»›→]*$/i.test(x.t));
 const saves=buttons.filter(x=>/^(?:save(?: (?:answer|selection|response))?|保存(?:答案|选择)?)[ .…]*$/i.test(x.t));
 const local=x=>Math.abs(x.b[0]-rb[0])<=860&&x.b[1]>=q.b[1]&&x.b[1]<=rb[1]+rb[3]+280;
 if(next.length!==1||!local(next[0])||saves.length>1||saves.length===1&&!local(saves[0]))return null;
 const result=union([n.b,q.b,...radios.map(r=>r.lb)]);
 if(result[2]>1250||result[3]>750)return null;
 return {...ctx,stage:'question',n:n.n,total:n.total,question:q.t,box:result,questionBox:q.b,
   options:radios.map(r=>({text:r.t,box:r.b,checked:r.checked})),
   saveBox:saves[0]?.b||null,saveDisabled:saves[0]?.disabled??true,nextBox:next[0].b,nextDisabled:next[0].disabled};
}
"""

SOURCE=SCAN

class QuizRejected(ValueError):
    pass

def _box(x):
    return (isinstance(x,(list,tuple)) and len(x)==4 and
            all(type(v) in (int,float) and math.isfinite(v) for v in x) and
            x[0]>=0 and x[1]>=0 and min(x[2:])>=5 and x[0]+x[2]<=W+.35 and x[1]+x[3]<=H+.35)

def _valid(r):
    if (type(r) is not dict or r.get('kind')!='native-quiz' or not _box(r.get('box')) or
        not isinstance(r.get('key'),str) or not re.fullmatch(r'/[A-Za-z0-9_./%~\-]{0,170}',r['key']) or
        type(r.get('stamp')) not in (int,float) or not math.isfinite(r['stamp'])):return False
    if r.get('stage')=='intro':return _box(r.get('startBox'))
    opt=r.get('options')
    return (r.get('stage')=='question' and type(r.get('n')) is int and 0<r['n']<=100 and
            (r.get('total') is None or type(r['total']) is int and r['n']<=r['total']<=999) and
            isinstance(r.get('question'),str) and 8<=len(r['question'])<=180 and _box(r.get('questionBox')) and
            isinstance(opt,list) and 3<=len(opt)<=6 and all(type(v) is dict and isinstance(v.get('text'),str) and
            1<=len(v['text'])<=145 and _box(v.get('box')) and type(v.get('checked')) is bool for v in opt) and
            len({v['text'].casefold() for v in opt})==len(opt) and sum(v['checked'] for v in opt)<=1 and
            (r.get('saveBox') is None or _box(r['saveBox'])) and _box(r.get('nextBox')) and
            type(r.get('saveDisabled')) is bool and type(r.get('nextDisabled')) is bool)

def _navigation_watch(page):
    if page in _WATCHED:return
    ref=weakref.ref(page)
    def changed(frame):
        live=ref()
        if live is not None and frame==live.main_frame:
            _ANCHORS.pop(live,None)
    page.on('framenavigated',changed)
    _WATCHED.add(page)

def observe(page):
    url=str(page.url); parts=urlsplit(url)
    if parts.scheme!='https' or parts.netloc!='preview.invalid':
        _ANCHORS.pop(page,None)
        return None
    path=parts.path or '/'
    old=_ANCHORS.get(page)
    if old and (old['url']!=url or old['path']!=path):
        _ANCHORS.pop(page,None)
        old=None
    # Only the Python-held result of a genuinely eligible intro may serve
    # as prior orientation. Same-URL navigation also clears it.
    arg={'path':old['path'],'stamp':old['stamp']} if old else None
    r=page.evaluate(SCAN,arg)
    if not _valid(r) or r['key']!=path:return None
    if old and r['stamp']!=old['stamp']:_ANCHORS.pop(page,None)
    if r['stage']=='intro':
        _navigation_watch(page)
        _ANCHORS[page]={'url':url,'path':path,'stamp':r['stamp']}
    return r

def _rows(r):
    if not r:return []
    first=lambda j,b:dict(i=47000+j,id=r['key']+':'+PROBES[j],quizKey=r['key'],quizSlot=j,quizPhase=PROBES[j],
                          tag=TAG,type=TAG,label=LABELS[j],box=b,point=[b[0]+b[2]/2,b[1]+b[3]/2],form=False,hint='')
    if r['stage']=='intro':return [first(0,r['startBox'])]
    if r['n']!=1:return []
    return [first(1,r['options'][0]['box']),first(3,r['nextBox'])]

def candidate_rows(page):
    return _rows(observe(page))

def plans(rows):
    q={r.get('quizPhase'):r for r in rows if isinstance(r,dict) and r.get('tag')==TAG}
    if PROBES[0] in q and len(q)==1:seq=(PROBES[0],)
    elif PROBES[1] in q and PROBES[3] in q and PROBES[0] not in q:seq=(PROBES[1],PROBES[3])
    else:return []
    if len({q[v].get('quizKey') for v in seq})!=1:return []
    return [[dict(row=q[v],op=OP,value=v) for v in seq]]

def route(page):
    return plans(candidate_rows(page))

def _near(a,b,t=8):
    return bool(_box(a) and _box(b) and max(abs(i-j) for i,j in zip(a,b))<=t)

def _apply(page,row,value,hover):
    if value not in (PROBES[0],PROBES[1],PROBES[3]) or type(row) is not dict:raise QuizRejected('native_quiz_action_invalid')
    before=observe(page)
    live=next((x for x in _rows(before) if x['quizPhase']==value),None)
    if not live or any(live[k]!=row.get(k) for k in ('i','id','quizKey','quizSlot','quizPhase','tag')) or not _near(live['box'],row.get('box')):
        raise QuizRejected('native_quiz_control_changed')
    if value==PROBES[3] and before['nextDisabled']:
        raise QuizRejected('native_quiz_control_not_ready')
    if value==PROBES[3] and any(x['checked'] for x in before['options'][1:]):
        raise QuizRejected('native_quiz_selected_different_option')
    x,y=live['point'];url=page.url
    if hover:page.mouse.move(x,y)
    else:page.mouse.click(x,y)
    if page.url!=url:raise QuizRejected('native_quiz_navigation_not_allowed')
    if not hover and value==PROBES[1]:
        now=observe(page)
        if not now or now['stamp']!=before['stamp'] or _sig(now)!=_sig(before) or not now['options'][0]['checked']:
            raise QuizRejected('native_quiz_choice_not_checked')
    return True

def apply(page,row,value):
    return _apply(page,row,value,False)

def hover(page,row,value):
    return _apply(page,row,value,True)

def _from(rows,key):
    rows=[rows] if isinstance(rows,dict) else rows
    if not isinstance(rows,(list,tuple)):return None
    found=[r for r in rows if type(r) is dict and r.get('kind')=='native-quiz' and r.get('key')==key]
    return found[0] if len(found)==1 and _valid(found[0]) else None

def _sig(r):
    core=[SCOPE,r['key'],r['stage']]
    if r['stage']=='question':core.extend((r['n'],r.get('total'),r['question'],[v['text'] for v in r['options']]))
    return hashlib.sha256(json.dumps(core,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()

def state_at(records,evidence):
    s=(evidence or {}).get('surface',evidence or {})
    if s.get('kind')!='native-quiz' or s.get('scope')!=SCOPE:return None
    r=_from(records,s.get('key'))
    return _sig(r) if r else None

def shows(run,index,surface):
    target=(surface or {}).get('surface',surface or {})
    states=run.get('surfaces') or []
    if not -len(states)<=index<len(states):return False
    return bool(target.get('afterSig') and state_at(states[index],target)==target['afterSig'])

def linked(run,prior,surface):
    a=(prior or {}).get('surface',prior or {});b=(surface or {}).get('surface',surface or {})
    states=run.get('surfaces') or []
    return bool(states and a.get('phase')==PROBES[0] and b.get('phase')==PROBES[3] and
                a.get('afterSig') and a['afterSig']==b.get('beforeSig')==state_at(states[0],a) and shows(run,-1,b))

def _frames(run):
    from PIL import Image
    arr=run.get('surfaceFrames')
    if arr is None:
        seq=run.get('frames')
        if not isinstance(seq,(list,tuple)) or len(seq)<3:return None
        arr=(seq[0],seq[-2],seq[-1])
    if not isinstance(arr,(tuple,list)) or len(arr)!=3:return None
    output=[];prev=-float('inf')
    for item in arr:
        if (not isinstance(item,(tuple,list)) or len(item)!=2 or type(item[0]) not in (int,float) or
            not math.isfinite(item[0]) or item[0]<=prev or not isinstance(item[1],bytes) or not 80<=len(item[1])<=5_000_000):return None
        prev=item[0]
        with Image.open(io.BytesIO(item[1])) as img:
            if img.size!=(W,H) or img.format not in ('JPEG','PNG'):return None
            output.append(img.convert('RGB'))
    return output

def _delta(a,b):
    from PIL import ImageChops
    r,g,b=ImageChops.difference(a,b).split()
    return sum(ImageChops.lighter(ImageChops.lighter(r,g),b).histogram()[28:])

def _crop(img,b):
    x,y,w,h=b
    return img.crop((math.floor(x),math.floor(y),math.ceil(x+w),math.ceil(y+h)))

def _roi(b):
    x,y,w,h=b
    return [(x+w/2)/W,(y+h/2)/H,w/W,h/H]

def verify(n,a,b,plan,*,prior=None):
    if not isinstance(plan,list) or len(plan) not in (1,2) or any(type(x) is not dict or x.get('op')!=OP for x in plan):return None,0
    seq=tuple(x.get('value') for x in plan)
    start=seq==(PROBES[0],)
    if not start and seq!=(PROBES[1],PROBES[3]):return None,0
    key=(plan[0].get('row') or {}).get('quizKey');groups=[]
    if not isinstance(key,str) or any((x.get('row') or {}).get('quizKey')!=key for x in plan):return None,0
    for k,run in enumerate((n,a,b)):
        src=run.get('surfaces') if isinstance(run,dict) else None
        if not isinstance(src,list) or len(src)!=3:return None,0
        rs=[_from(x,key) for x in src]
        if not all(rs) or len({r['stamp'] for r in rs})!=1:return None,0
        before,early,after=rs
        want=plans(_rows(before))
        if not want or tuple(x['value'] for x in want[0])!=seq:return None,0
        if any(not _near(x['row']['box'],(y.get('row') or {}).get('box')) for x,y in zip(want[0],plan)):return None,0
        if groups and _sig(groups[0][0])!=_sig(before):return None,0
        if k==0:
            if _sig(before)!=_sig(early) or _sig(before)!=_sig(after):return None,0
        else:
            if early['stage']!='question' or after['stage']!='question' or _sig(early)!=_sig(after):return None,0
            if start and after['n']!=1:return None,0
            if not start and (after['n']!=before['n']+1 or after['question'].casefold()==before['question'].casefold() or
                after['total']!=before['total']):return None,0
            if k==2 and (_sig(after)!=_sig(groups[1][-1]) or not _near(after['box'],groups[1][-1]['box'])):return None,0
            if not _near(early['box'],after['box']):return None,0
        groups.append(rs)
    old=(prior or {}).get('surface',prior or {})
    if not start and prior is not None and (old.get('phase')!=PROBES[0] or old.get('afterSig')!=_sig(groups[1][0])):return None,0
    basis=groups[1][-1]; box=basis['questionBox']
    try:
        fr=[_frames(r) for r in (n,a,b)]
        if not all(fr):return None,0
        def changes(x,region):
            bef,mid,aft=(_crop(im,region) for im in x)
            return _delta(bef,mid),_delta(bef,aft),_delta(mid,aft)
        control=max(changes(fr[0],box))
        nums=[]
        for idx in (1,2):
            d,e,j=changes(fr[idx],groups[idx][-1]['questionBox'])
            if min(d,e)<max(25,control*2+10,j*2+10):return None,0
            nums.append(min(d,e))
    except (OSError,TypeError,ValueError):return None,0
    roi=_roi(basis['questionBox']);caption='First quiz question shown' if start else 'Next quiz question shown'
    proof=dict(kind='native-quiz',key=key,scope=SCOPE,phase=seq[-1],ordinal=basis['n'],
               beforeSig=_sig(groups[1][0]),afterSig=_sig(basis),correctnessEvaluated=False)
    return dict(matched=[caption],visibleResult=caption,resultIsLiteralText=False,surface=proof,region=roi,
                effect=roi,targetROI=roi,resultROI=roi,pixels=min(nums),independentReplays=2,hoverUnchanged=True),min(nums)
