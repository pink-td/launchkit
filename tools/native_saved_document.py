"""One scoped anonymous document Save, verified through a separate routed reopen."""
from __future__ import annotations
import hashlib, json, math, re, time
from tools.numeric_panel_transport import Rejected, _locator

OP="save_document_local"
PROBE="document:save"
KIND="native-saved-document"
SCOPE="native-title-body-local-save-reopened/v1"
SLOT=74501
TITLE="Field journal"
BODY="Map the cedar path before dusk."
URL=re.compile(r"https://preview\.invalid/(?!/)[^?#\x00-\x20]{1,500}\Z")
KEY=re.compile(r"(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,8})\Z")

_FACTS=r"""() => {
 const d=document,b=d.body;
 if(!b||window!==top||location.origin!=='https://preview.invalid'||location.search||location.hash||
    innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1)return null;
 const clean=s=>String(s||'').trim().replace(/\s+/g,' ');
 const ban='form,aside,nav,a[href],dialog,[role=dialog],[role=alert],[role=status],[contenteditable=false],[hidden],[inert],[aria-hidden=true],[aria-disabled=true]';
 const risk=/\b(?:account|login|log in|sign in|password|token|remote|upload|publish|share|send|sync|export|download|billing|credential)\b/i;
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&
      d.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1)return 'id:'+e.id;
   const path=[];
   for(let p=e;p&&p!==b&&path.length<9;p=p.parentElement){
     if(!p.parentElement)return null;
     const i=Array.prototype.indexOf.call(p.parentElement.children,p);
     if(i<0||i>999)return null;
     path.unshift(i);if(p.parentElement===b)return 'dom:'+path.join('/');
   }
   return null;
 }
 function shown(e,hit=false){
   if(!e||e.closest(ban))return null;
   const q=e.getBoundingClientRect();
   if(q.x<0||q.y<0||q.right>1600.1||q.bottom>1000.1||q.width<12||q.height<12)return null;
   for(let p=e;p&&p!==d.documentElement;p=p.parentElement){
     const s=getComputedStyle(p);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.7||s.contentVisibility==='hidden')return null;
     if(p!==e&&/(hidden|clip|auto|scroll)/.test(s.overflowX+' '+s.overflowY)){
       const r=p.getBoundingClientRect(),x=r.x+p.clientLeft,y=r.y+p.clientTop;
       if(q.left<x-1||q.top<y-1||q.right>x+p.clientWidth+1||q.bottom>y+p.clientHeight+1)return null;
     }
   }
   if(hit&&!e.contains(d.elementFromPoint(q.x+q.width/2,q.y+q.height/2)))return null;
   return [q.x,q.y,q.width,q.height];
 }
 function permitted(e){
   return !e.form&&!e.disabled&&!e.readOnly&&
      !['form','formaction','formmethod','formtarget','formnovalidate','href','target','command','commandfor','popovertarget','download','data-url'].some(x=>e.hasAttribute(x));
 }
 const all=d.querySelectorAll('input,textarea,[contenteditable],button');
 if(all.length>240||[...d.querySelectorAll('input[type=password],input[type=email],input[autocomplete=one-time-code]')].some(e=>shown(e)))return null;
 const title=[], body=[], save=[];
 for(const e of all){
   if(!shown(e,true)||!permitted(e)||!key(e))continue;
   const aria=clean(e.getAttribute('aria-label'));
   if(e instanceof HTMLInputElement&&e.type==='text'){
      const labels=[...e.labels].filter(l=>shown(l)).map(l=>clean(l.innerText)).filter(Boolean);
      if(labels.length>1||labels.length&&aria&&aria.toLowerCase()!==labels[0].toLowerCase())continue;
      const name=aria||labels[0]||clean(e.placeholder);
      if(/^(?:(?:note|document|page) )?title(?:\.{3}|…)?$/i.test(name))title.push(e);
   } else if(e instanceof HTMLTextAreaElement||
      ['true','plaintext-only',''].includes(e.getAttribute('contenteditable'))&&e.isContentEditable&&
       !e.parentElement?.isContentEditable&&!e.querySelector('textarea,input,button,a[href],[contenteditable]')){
      const name=aria||clean(e.placeholder)||clean(e.getAttribute('data-placeholder'));
      if(!risk.test(name)&&(!name||/^(?:note|document|page|body|content|editor|text|write|type|start writing)(?:[ .…:].*)?$/i.test(name)))body.push(e);
   } else if(e instanceof HTMLButtonElement){
      const name=aria||clean(e.innerText)||clean(e.title);
      if(/^(?:save(?: (?:note|document|page|locally))?)$/i.test(name)&&!risk.test(clean(e.title)))save.push(e);
   }
 }
 if(title.length!==1||body.length!==1||save.length!==1)return null;
 const [t]=title,[e]=body,[s]=save;
 let owner=t.parentElement;
 while(owner&&owner!==b&&!owner.contains(e))owner=owner.parentElement;
 if(!owner||owner===b||!key(owner)||owner.querySelectorAll('[contenteditable=true],[contenteditable=plaintext-only],textarea').length!==1)return null;
 // Ordinary single-editor tools often place Save in a shared top toolbar.
 // Do not cross an independently named application main or a second editor.
 const sm=s.closest('main,[role=main]'), tm=t.closest('main,[role=main]');
 if(sm&&sm!==tm)return null;
 const tb=shown(t,true),eb=shown(e,true),sb=shown(s,true);
 if(!tb||!eb||!sb||tb[1]+tb[3]>eb[1]+2||Math.min(tb[0]+tb[2],eb[0]+eb[2])-Math.max(tb[0],eb[0])<80||eb[1]-tb[1]>220)return null;
 const output=e instanceof HTMLTextAreaElement?e.value:e.innerText;
 const tt=clean(t.value),whole=clean(output);
 // Only classify exact synthetic data; never copy pre-existing content into receipts.
 let complete=tt==='Field journal'&&whole==='Map the cedar path before dusk.';
 let glyph=null;
 if(complete&&!(e instanceof HTMLTextAreaElement)){
   const walk=d.createTreeWalker(e,NodeFilter.SHOW_TEXT);
   for(let i=0,n;(n=walk.nextNode())&&i<35;i++){
     if(clean(n.nodeValue)!==whole)continue;
     const p=n.nodeValue.indexOf(whole);if(p<0)continue;
     const range=d.createRange();range.setStart(n,p);range.setEnd(n,p+whole.length);
     const rs=range.getClientRects();if(rs.length!==1)continue;
     const g=rs[0];
     if(g.width<50||g.height<8||g.x<eb[0]||g.y<eb[1]||g.right>eb[0]+eb[2]||g.bottom>eb[1]+eb[3]||
        !e.contains(d.elementFromPoint(g.x+g.width/2,g.y+g.height/2)))continue;
     if(glyph)return null;
     glyph=[g.x,g.y,g.width,g.height];
   }
 }
 if(complete&&e instanceof HTMLTextAreaElement){
   const c=getComputedStyle(e);const px=parseFloat(c.paddingLeft)+parseFloat(c.borderLeftWidth);
   const py=parseFloat(c.paddingTop)+parseFloat(c.borderTopWidth), fh=parseFloat(c.fontSize);
   if(e.scrollTop===0&&e.scrollLeft===0&&Number.isFinite(px+py+fh)&&fh>=11&&e.clientWidth>=450)
     glyph=[eb[0]+px,eb[1]+py,Math.min(420,eb[2]-px-6),Math.min(fh*1.6,eb[3]-py-2)];
 }
 return {kind:'native-saved-document',owner:key(owner),title:key(t),body:key(e),button:key(s),
   stamp:performance.timeOrigin,boxes:[tb,eb,sb],glyph,
   state:complete&&glyph?'expected':!tt&&!whole?'blank':tt==='Field journal'&&!whole?'title-only':'other'};
}"""


def _box(v):
    return (isinstance(v,list) and len(v)==4 and all(type(x) in (float,int) and math.isfinite(x) for x in v)
            and min(v)>=0 and v[2]>=8 and v[3]>=8 and v[0]+v[2]<=1600.1 and v[1]+v[3]<=1000.1)


def _fields(d):
    return tuple(d[k] for k in ("owner","title","body","button"))


def observe(page):
    if not isinstance(getattr(page,"url",None),str) or not URL.fullmatch(page.url):
        return None
    d=page.evaluate(_FACTS)
    if (not isinstance(d,dict) or d.get("kind")!=KIND or
        not all(isinstance(d.get(k),str) and KEY.fullmatch(d[k]) for k in ("owner","title","body","button")) or
        not isinstance(d.get("boxes"),list) or len(d["boxes"])!=3 or not all(_box(b) for b in d["boxes"]) or
        type(d.get("stamp")) not in (float,int) or not math.isfinite(d["stamp"]) or d["stamp"]<=0 or
        d.get("state") not in ("expected","blank","title-only","other") or
        d["state"]=="expected" and not _box(d.get("glyph"))):
        return None
    return d


def candidate_rows(page):
    d=observe(page)
    if not d or d["state"]!="blank" or len(set(_fields(d)))!=4:return []
    return [dict(i=SLOT,tag=KIND,type=KIND,id=d["button"],savedDocumentKey=d["owner"],
                 box=d["boxes"][2],label="Save document",hint="",form=False)]


def perform(page,row,*,control,checkpoint=None):
    from playwright.sync_api import Error
    original=observe(page)
    options=candidate_rows(page)
    if (not original or len(options)!=1 or type(control) is not bool or
        not isinstance(row,dict) or any(row.get(k)!=options[0][k] for k in ("i","id","tag","type","savedDocumentKey"))):
        raise Rejected("saved_document_no_unambiguous_blank_editor")
    url=page.url
    fields=_fields(original)
    attempt=[]
    steps=[]
    def req(r):
        if r.method!="GET" or not r.url.startswith("https://preview.invalid/") or r.resource_type in ("document","fetch","xhr","websocket","eventsource"):
            if not attempt:attempt.append(True)
    def extra(_):
        if not attempt:attempt.append(True)
    def current(expected):
        z=observe(page)
        if attempt or not z or page.url!=url or z["stamp"]!=original["stamp"] or _fields(z)!=fields or z["state"]!=expected:
            raise Rejected("saved_document_live_editor_or_document_changed")
        return z
    for event,handle in (("request",req),("popup",extra),("download",extra)):
        page.on(event,handle)
    try:
        for i,(phase,value,before,after,label) in enumerate((
            ("title",TITLE,"blank","title-only","Enter document title"),("body",BODY,"title-only","expected","Enter document text"))):
            z=current(before);el=_locator(page,fields[i+1]);at=time.monotonic()
            el.fill(value,timeout=1300)
            if i==1:filled=time.monotonic()
            current(after)
            steps.append(dict(phase=phase,op="fill",at=at,box=z["boxes"][i],label=label,probe=value))
            if checkpoint is not None:checkpoint()
        z=current("expected"); btn=_locator(page,fields[3]);btn.hover(timeout=1100)
        current("expected"); at=time.monotonic()
        if not control:btn.click(timeout=1000)
        steps.append(dict(phase="save",op="click",at=at,box=z["boxes"][2],label="Save document",probe=""))
        current("expected")
        return dict(control=control,probe=PROBE,fields=list(fields),owner=fields[0],stamp=original["stamp"],
                    url=url,filledAt=filled,at=at,box=z["boxes"][2],steps=steps,setup=steps[:2],
                    before="blank",draft="expected",draftGlyph=z["glyph"])
    except Error as e:raise Rejected("saved_document_native_action_failed") from e
    finally:
        for event,handle in (("request",req),("popup",extra),("download",extra)):
            page.remove_listener(event,handle)


def retained(page,receipt):
    """Arm only the caller-installed same-entry reopen, never a page action."""
    if not isinstance(receipt,dict) or page.url!=receipt.get("url") or not callable(getattr(page,"_studio_check_retained_state",None)):
        return None
    z=observe(page)
    if not z or z["stamp"]!=receipt.get("stamp") or list(_fields(z))!=receipt.get("fields") or z["state"]!="expected":
        return None
    age=time.monotonic()-receipt.get("filledAt",0)
    if not 0<=age<=2.45:return None
    from collections import Counter
    from urllib.parse import urlsplit
    route=[];paper=Counter();denied=Counter()
    def passive_style(r):
        return (r.resource_type=="stylesheet" and r.method=="GET" and not r.is_navigation_request() and
                urlsplit(r.url).scheme=="https" and not r.url.startswith("https://preview.invalid/"))
    def request(r):
        if r.resource_type=="document" and r.method=="GET" and r.url==receipt["url"] and r.is_navigation_request():
            route.append("original")
        elif passive_style(r):
            # CSP can report a stylesheet attempt without issuing it. This
            # is not a second app route. It must be *confirmed denied* below.
            paper[r.url]+=1
        elif (r.method!="GET" or r.resource_type in ("document","fetch","xhr","websocket","eventsource") or not r.url.startswith("https://preview.invalid/")):
            route.append("blocked")
    def failed(r):
        if passive_style(r) and r.failure=="csp":
            denied[r.url]+=1
    def response(r):
        if passive_style(r.request):route.append("blocked")
    def side_effect(_):
        route.append("blocked")
    events=(("request",request),("requestfailed",failed),("response",response),("popup",side_effect),("download",side_effect))
    for event,handler in events:page.on(event,handler)
    try:
        page._studio_check_retained_state()
        z=observe(page)
        if (route!=["original"] or sum(paper.values())>4 or paper!=denied or not z or page.url!=receipt.get("url") or
            z["stamp"]==receipt.get("stamp") or list(_fields(z))!=receipt.get("fields")):
            return None
    finally:
        for event,handler in events:page.remove_listener(event,handler)
    expected="blank" if receipt.get("control") is True else "expected"
    if z["state"]!=expected:return None
    return dict(stamp=z["stamp"],previous=receipt["stamp"],state=z["state"],owner=z["owner"],
                glyph=z["glyph"],titleBox=z["boxes"][0],sameEntry=True)


def stable_after_reopen(page,result):
    if not isinstance(result,dict):return False
    z=observe(page)
    return bool(z and z["stamp"]==result.get("stamp") and z["owner"]==result.get("owner") and
                z["state"]==result.get("state") and z.get("glyph")==result.get("glyph"))


def shows(run,index,proof):
    result=run.get("savedDocumentRetained")
    receipt=run.get("savedDocumentReceipt")
    return (index!=0 and isinstance(result,dict) and isinstance(receipt,dict) and
            proof.get("kind")==KIND and proof.get("scope")==SCOPE and
            result.get("state")=="expected" and result.get("owner")==proof.get("key") and
            receipt.get("control") is False and result.get("previous")==receipt.get("stamp") and
            result.get("stamp")!=result.get("previous") and result.get("sameEntry") is True)


def _norm(q):
    x,y,w,h=q;return [(x+w/2)/1600,(y+h/2)/1000,w/1600,h/1000]


def verify(negative,one,two,plan):
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    step=plan[0];row=step.get("row")
    if (step.get("op")!=OP or step.get("value")!=PROBE or not isinstance(row,dict) or
        not isinstance(row.get("savedDocumentKey"),str)):return None,0
    tests=(negative,one,two);stamps=set();retained_rows=[];drafts=[]
    for i,r in enumerate(tests):
        if not isinstance(r,dict):return None,0
        a,b=r.get("savedDocumentReceipt"),r.get("savedDocumentRetained")
        if not isinstance(a,dict) or not isinstance(b,dict):return None,0
        if (a.get("control") is not (i==0) or a.get("probe")!=PROBE or a.get("before")!="blank" or a.get("draft")!="expected"
            or a.get("owner")!=row["savedDocumentKey"] or a.get("owner")!=b.get("owner") or
            b.get("sameEntry") is not True or a.get("stamp")!=b.get("previous") or
            b.get("state")!=("blank" if i==0 else "expected") or not _box(a.get("draftGlyph")) or
            i and (not _box(b.get("glyph")) or not _box(b.get("titleBox")))):
            return None,0
        for s in (a.get("stamp"),b.get("stamp")):
            if type(s) not in (float,int) or not math.isfinite(s) or s<=0 or s in stamps:return None,0
            stamps.add(s)
        if i:retained_rows.append(b)
        drafts.append(a)
    if any(abs(x-y)>5 for x,y in zip(retained_rows[0]["glyph"],retained_rows[1]["glyph"])):return None,0
    if any(any(abs(x-y)>5 for x,y in zip(z["draftGlyph"],retained_rows[0]["glyph"])) for z in drafts):return None,0
    glyph=retained_rows[0]["glyph"]
    # Bind the body to the footage: two positive late frames must have
    # the same native glyph patch, and the original frame must lack it.
    try:
        from PIL import Image,ImageChops
        import io
        x,y,w,h=glyph; crop=(round(x),round(y),round(x+w),round(y+h))
        def pic(f):
            data=f[1] if isinstance(f,(list,tuple)) and len(f)>1 else f
            if not isinstance(data,bytes) or len(data)>3500000:return None
            with Image.open(io.BytesIO(data)) as im:
                return im.convert("RGB").crop(crop) if im.size==(1600,1000) else None
        pairs=[(pic(r["frames"][0]),pic(r["frames"][-1])) for r in tests[1:]]
        clean=pic(negative["frames"][-1])
        if clean is None or any(q is None for p in pairs for q in p):return None,0
        def diff(a,b):return sum(max(z)>38 for z in ImageChops.difference(a,b).getdata())
        pixels=min(min(diff(a,b),diff(clean,b)) for a,b in pairs)
        if pixels<max(20,.035*w*h) or diff(pairs[0][1],pairs[1][1])>max(8,.07*w*h):return None,0
    except (ImportError,OSError,ValueError,TypeError,KeyError,IndexError):return None,0
    normalized=_norm(glyph)
    def digest(*items):
        return hashlib.sha256(json.dumps(items,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
    surface=dict(kind=KIND,scope=SCOPE,key=row["savedDocumentKey"],value=BODY,title=TITLE,
                 beforeSig=digest(SCOPE,row["savedDocumentKey"],"empty"),afterSig=digest(SCOPE,row["savedDocumentKey"],TITLE,BODY),
                 nativeExactDocument=True,independentReplays=2,separateReopenWitnesses=2,
                 negativeNoCommit=True,persistedAfterIndependentReopens=True,literalText=True,resultROI=normalized,
                 witnesses=[dict(role="retained-body",roi=normalized)])
    return dict(matched=[BODY],visibleResult=BODY,region=normalized,resultROI=normalized,pixels=pixels,
                resultIsLiteralText=True,surface=surface),pixels
