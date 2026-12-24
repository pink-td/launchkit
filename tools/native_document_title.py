"""Native same-document heading edit and read-only mode proof inputs."""
from __future__ import annotations

import hashlib
import math
import re
import time
import weakref

from tools.native_palette_action import URL, _box, _near

OP="document_title_preview"
PROBE="document-title:preview"
KIND="native-document-title-preview"
INDEX=68000
SAMPLE="Launch notes preview"
_SESSIONS=weakref.WeakKeyDictionary()


class Rejected(ValueError):
    pass


_FACTS=r"""(p)=>{
 if(location.origin!=='https://preview.invalid'||window!==window.top||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||visualViewport?.offsetLeft!==0||visualViewport?.offsetTop!==0)return null;
 const denied='form,nav,dialog,[role=dialog],iframe,template,[inert],[hidden],[aria-hidden=true],a[href]';
 const sensitive=/\b(?:password|sign[ -]?in|login|private|credentials?|api key|account|payment|token)\b/i;
 const clean=s=>String(s??'').replace(/\s+/g,' ').trim();
 function rect(r){
   return r&&[r.x,r.y,r.width,r.height].every(Number.isFinite)&&r.left>=0&&r.top>=0&&r.width>=4&&r.height>=6&&
          r.right<=1600&&r.bottom<=1000?[r.x,r.y,r.width,r.height]:null;
 }
 function visible(e){
   if(!e||e.closest(denied))return false;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
      const s=getComputedStyle(n);
      if(s.visibility!=='visible'||s.display==='none'||s.contentVisibility==='hidden'||Number(s.opacity)<.9)return false;
   }
   return true;
 }
 function goodHit(e,b){
   return [.22,.50,.78].every(x=>{
     const q=document.elementFromPoint(b[0]+b[2]*x,b[1]+b[3]*.5);
     return q&&e.contains(q);
   });
 }
 function box(e,hit=true){
   if(!visible(e))return null;
   const b=rect(e.getBoundingClientRect());return b&&(!hit||goodHit(e,b))?b:null;
 }
 function key(e,fallback){
   return /^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1?'id:'+e.id:fallback;
 }
 function glyph(e,multiline=false,headingBox=null){
   const w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);let n=null,start=0,length=0,seen=0;
   for(let x=w.nextNode();x;x=w.nextNode()){
      if(++seen>10)return null;
      if(!x.data.trim())continue;
      if(n||!visible(x.parentElement))return null;
      n=x;start=x.data.indexOf(x.data.trim());length=x.data.trim().length;
   }
   if(!n||!length)return null;
   for(let t=n.parentElement;t&&e.contains(t);t=t.parentElement){
     if(['::before','::after'].some(k=>!['none','normal'].includes(getComputedStyle(t,k).content)))return null;
   }
   const r=document.createRange();r.setStart(n,start);r.setEnd(n,start+length);
   const rs=r.getClientRects();
   if(headingBox){
     if(rs.length<1||rs.length>2)return null;
     const lines=[...rs].map(rect).sort((a,b)=>(a?.[1]??0)-(b?.[1]??0));
     const [x,y,w,h]=headingBox;
     if(lines.some(t=>!t||!goodHit(e,t)||t[0]<x-2||t[1]<y-12||t[0]+t[2]>x+w+2||t[1]+t[3]>y+h+12))return null;
     if(lines.length===2&&lines[1][1]<lines[0][1]+lines[0][3]-Math.min(20,.18*Math.min(lines[0][3],lines[1][3])))return null;
     const lx=Math.min(...lines.map(t=>t[0])),ly=Math.min(...lines.map(t=>t[1]));
     const union=[lx,ly,Math.max(...lines.map(t=>t[0]+t[2]))-lx,Math.max(...lines.map(t=>t[1]+t[3]))-ly];
     return union[3]<=235&&union[2]*union[3]<=135000?{box:union,lines}:null;
   }
   const b=(rs.length===1||multiline&&rs.length>=2&&rs.length<=4)&&rect(rs[0]);
   return b&&goodHit(e,b)?b:null;
 }
 const headings=[...document.querySelectorAll('h1')], matches=[];
 for(const h of headings){
   const root=h.closest('main,article'), parent=h.parentElement;
   if(!root||!parent||!root.contains(parent)||h.parentElement.isContentEditable||
      h.querySelector('a,button,input,textarea,select,img,svg,canvas,[contenteditable]'))continue;
   const b=box(h,false),g=b&&glyph(h,false,b);
   if(!g)continue;
   const hs=clean(h.innerText), editable=h.isContentEditable;
   if(!/^[A-Za-z][A-Za-z .,'-]{2,78}$/.test(hs)||sensitive.test(hs))continue;
   const ps=[...parent.children].filter(x=>x.tagName==='P'&&box(x,false)&&glyph(x,true));
   if(ps.length!==1||p.after&&ps[0].isContentEditable)continue;
   const q=ps[0], context=clean(q.innerText);
   if(context.length<14||context.length>260||sensitive.test(context)||/https?:|[\w.+-]+@[\w.-]+/.test(context))continue;
   // Edit/preview capability has to be signposted in the actual rendered
   // product, not guessed from a tag or synthesized from site-specific data.
   if(!/\b(?:edit(?:ing)?|type|preview)\b/i.test(context))continue;
   matches.push({h,k:key(h,'semantic:'+root.tagName.toLowerCase()+'-h1'),b,g,hs,editable,q,context});
 }
 if(matches.length!==1)return null;
 const {h,k,b,g,hs,editable,q,context}=matches[0];
 if(editable===p.after)return null;
 const btns=[...document.querySelectorAll('button')], toggles=[];
 if(btns.length>120)return null;
 for(const e of btns){
   if(e.form||e.disabled||e.closest(denied)||e.isContentEditable||
      ['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','commandfor'].some(x=>e.hasAttribute(x)))continue;
   const name=clean(e.getAttribute('aria-label')||e.getAttribute('title'));
   const shown=clean(e.innerText).replace(/^[^A-Za-z]+/,'');
   const switcher=/^(?:toggle (?:edit(?:ing)?(?: mode)?|preview(?: mode)?|edit\s*\/\s*preview)(?: \([A-Za-z]\))?|(?:switch to|enter) preview(?: mode)?)$/i;
   if(!switcher.test(name)&&(!editable||!/^preview(?: mode)?$/i.test(shown)))continue;
   const tb=box(e);
   if(!p.after&&!tb)continue;
   toggles.push({e,k:key(e,'semantic:edit-preview-toggle'),tb,name});
 }
 if(toggles.length!==1)return null;
 const t=toggles[0];
 if(p.expectedToggle&&p.expectedToggle!==t.k)return null;
 return {key:k,toggleKey:t.k,stamp:performance.timeOrigin,url:location.href,editable,heading:hs,
         glyphBox:g.box,glyphLines:g.lines,box:b,context,contextBox:glyph(q,true),toggleBox:t.tb,headingIndex:headings.indexOf(h),
         paragraphIndex:[...h.parentElement.querySelectorAll(':scope > p')].indexOf(q),
         toggleIndex:btns.indexOf(t.e)};
}"""

_ORIGINAL=r"""(e,p)=>e.isConnected&&location.href===p.url&&performance.timeOrigin===p.stamp&&e.tagName===p.tag&&
 (p.editable===null||e.isContentEditable===p.editable)&&
 (!p.focused||document.activeElement===e)&&
 (!p.text||String(e.innerText??'').replace(/\s+/g,' ').trim()===p.text)"""


def _raw(page, after=False, toggle=None):
    url=getattr(page,"url",None)
    if not isinstance(url,str) or not URL.fullmatch(url):
        return None
    value=page.evaluate(_FACTS,dict(after=after,expectedToggle=toggle))
    if (not isinstance(value,dict) or value.get("url")!=url or type(value.get("stamp")) not in (float,int) or
        not math.isfinite(value["stamp"]) or value["stamp"]<=0 or type(value.get("editable")) is not bool or
        value["editable"]==after or not _box(value.get("box")) or not _box(value.get("glyphBox")) or
        not isinstance(value.get("glyphLines"),list) or not 1<=len(value["glyphLines"])<=2 or
        not all(_box(line) for line in value["glyphLines"])):
        return None
    return value


def _public(record):
    if not record:
        return None
    result={k:record[k] for k in ("key","toggleKey","stamp","url","editable","heading","glyphBox","glyphLines","box","contextBox")}
    return dict(kind=KIND,contextSha256=hashlib.sha256(record["context"].encode("utf-8")).hexdigest(),**result)


def _same_nodes(page,heading,paragraph,seen):
    return page.evaluate("""([h,p,hi,pi])=>h?.isConnected&&p?.isConnected&&
       document.querySelectorAll('h1')[hi]===h&&h.parentElement===p.parentElement&&
       h.parentElement.querySelectorAll(':scope > p')[pi]===p""",
       [heading,paragraph,seen["headingIndex"],seen["paragraphIndex"]]) is True


def observe(page):
    owned=_SESSIONS.get(page)
    try:
        if not owned:
            return _public(_raw(page))
        seen=_raw(page,True,owned["toggleKey"])
        if (not seen or any(seen[k]!=owned[k] for k in ("key","stamp","url","heading","context")) or
            not _same_nodes(page,owned["headingHandle"],owned["paragraphHandle"],seen) or
            not owned["headingHandle"].evaluate(_ORIGINAL,dict(url=seen["url"],stamp=seen["stamp"],tag="H1",
                       editable=False,focused=False,text=seen["heading"])) or
            not owned["paragraphHandle"].evaluate(_ORIGINAL,dict(url=seen["url"],stamp=seen["stamp"],tag="P",
                       editable=None,focused=False,text=seen["context"]))):
            return None
        return _public(seen)
    except Exception:
        return None


def candidates(page):
    try:
        if _SESSIONS.get(page):
            return []
        r=_raw(page)
        if not r or r["heading"]==SAMPLE or not _box(r.get("toggleBox")):
            return []
        return [dict(i=INDEX,tag=KIND,type=KIND,id=r["key"],label="Preview edited document title",
                     documentTitleKey=r["key"],titleToggleKey=r["toggleKey"],box=r["box"],form=False,hint="")]
    except Exception:
        return []


def perform(page,row,probe,*,control):
    if probe!=PROBE or type(control) is not bool or not isinstance(row,dict):
        raise Rejected("document_title_bad_probe")
    offered=candidates(page)
    if len(offered)!=1 or any(row.get(k)!=offered[0][k] for k in
          ("i","tag","type","id","documentTitleKey","titleToggleKey")) or not _near(offered[0]["box"],row.get("box")):
        raise Rejected("document_title_scope_changed")
    before=_raw(page)
    if not before or before["key"]!=row["documentTitleKey"] or before["toggleKey"]!=row["titleToggleKey"]:
        raise Rejected("document_title_original_missing")
    heading=para=toggle=None
    keep=False
    try:
        heading=page.locator("h1").nth(before["headingIndex"]).element_handle(timeout=1200)
        para=heading.query_selector("xpath=..").query_selector_all(":scope > p")[before["paragraphIndex"]]
        toggle=page.locator("button").nth(before["toggleIndex"]).element_handle(timeout=1200)
        initial=dict(url=before["url"],stamp=before["stamp"],tag="H1",editable=True,focused=False,text=before["heading"])
        if not _same_nodes(page,heading,para,before) or not heading.evaluate(_ORIGINAL,initial):
            raise Rejected("document_title_original_identity")
        at=time.monotonic()
        heading.focus()
        if not heading.evaluate(_ORIGINAL,dict(initial,focused=True)):
            raise Rejected("document_title_original_not_focused")
        if not control:
            heading.fill(SAMPLE,timeout=1400)
        expected=before["heading"] if control else SAMPLE
        page.wait_for_timeout(200)
        now=_raw(page)
        if (not now or any(before[k]!=now[k] for k in ("key","toggleKey","stamp","url","context")) or
            now["heading"]!=expected or not _near(now["toggleBox"],before["toggleBox"]) or
            not _same_nodes(page,heading,para,now) or
            not heading.evaluate(_ORIGINAL,dict(initial,text=expected,focused=True))):
            raise Rejected("document_title_input_did_not_bind")
        if not toggle.evaluate("""(e,p)=>e.isConnected&&e instanceof HTMLButtonElement&&!e.disabled&&!e.form&&
               !e.closest('form,dialog,a[href]')&&location.href===p.url&&performance.timeOrigin===p.stamp&&
               (()=>{const r=e.getBoundingClientRect(),b=[r.x,r.y,r.width,r.height];return b.every((x,i)=>Math.abs(x-p.box[i])<3)&&
               e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));})()""",
               dict(url=before["url"],stamp=before["stamp"],box=now["toggleBox"])):
            raise Rejected("document_title_preview_button_changed")
        preview=time.monotonic()
        toggle.click(timeout=1400)
        page.mouse.move(1,1)
        page.wait_for_timeout(240)
        actual=_raw(page,True,before["toggleKey"])
        if (not actual or any(before[k]!=actual[k] for k in ("key","toggleKey","url","stamp","context")) or
            actual["heading"]!=expected or not _same_nodes(page,heading,para,actual) or not heading.evaluate(_ORIGINAL,dict(initial,editable=False,text=expected)) or
            not para.evaluate(_ORIGINAL,dict(initial,tag="P",editable=None,text=before["context"]))):
            raise Rejected("document_title_preview_not_original_readonly")
        _SESSIONS[page]=dict(actual,headingHandle=heading,paragraphHandle=para)
        keep=True
        return dict(op=OP,probe=probe,key=before["key"],toggleKey=before["toggleKey"],control=control,at=at,
                    previewAt=preview,before=_public(before),after=_public(actual),toggleBox=before["toggleBox"],
                    modeOnlyControl=control,sameElementBeforeAfter=True,savesClaimed=False,sameDocument=True)
    except Rejected:
        raise
    except Exception:
        raise Rejected("document_title_native_action_failed") from None
    finally:
        for el in (toggle, None if keep else heading, None if keep else para):
            if el is not None:
                try:el.dispose()
                except Exception:pass
