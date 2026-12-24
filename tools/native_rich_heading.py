"""Bounded native rich title edit: preserve the original restyled suffix and break."""
from __future__ import annotations

import hashlib
import json
import math
import time
import weakref

from tools.native_palette_action import URL, _box, _near

OP="rich_heading_preview"
KIND="native-rich-heading-preview"
SCOPE=KIND+"/v1"
PROBE="rich-heading:preview"
INDEX=68001
SAMPLE="Draft for launch"
_OWNED=weakref.WeakKeyDictionary()


class Rejected(ValueError):
    pass


_SCAN=r"""p=>{
 if(location.origin!=='https://preview.invalid'||window!==window.top||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||visualViewport?.offsetLeft!==0||visualViewport?.offsetTop!==0)return null;
 const denied='form,nav,dialog,[role=dialog],iframe,template,[inert],[hidden],[aria-hidden=true],a[href]';
 const risk=/\b(?:password|sign[ -]?in|login|private|credentials?|api key|account|payment|token)\b/i;
 const norm=s=>String(s??'').replace(/\s+/g,' ').trim();
 const editHint=/\b(?:edit|editing|rewrite|type|preview)\b|编辑|修改|预览/i;
 function rect(r){
   return r&&[r.x,r.y,r.width,r.height].every(Number.isFinite)&&r.left>=0&&r.top>=0&&r.width>=4&&r.height>=6&&
       r.right<=1600&&r.bottom<=1000?[r.x,r.y,r.width,r.height]:null;
 }
 function shown(e){
   if(!e||e.closest(denied))return false;
   for(let x=e;x&&x!==document.documentElement;x=x.parentElement){
      const s=getComputedStyle(x);
      if(s.visibility!=='visible'||s.display==='none'||s.contentVisibility==='hidden'||Number(s.opacity)<.9)return false;
   }
   return true;
 }
 function hit(e,b){
   return [.22,.5,.78].every(t=>{const x=document.elementFromPoint(b[0]+b[2]*t,b[1]+b[3]*.5);return x&&e.contains(x);});
 }
 function box(e,useHit=false){
   if(!shown(e))return null;
   const b=rect(e.getBoundingClientRect());return b&&(!useHit||hit(e,b))?b:null;
 }
 function key(e,fallback){
   return /^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1?'id:'+e.id:fallback;
 }
 function glyph(node,owner){
   if(!node||node.nodeType!==Node.TEXT_NODE||!shown(node.parentElement))return null;
   const text=node.data.trim(),i=node.data.indexOf(text);
   if(!text)return null;
   const r=document.createRange();r.setStart(node,i);r.setEnd(node,i+text.length);
   const rs=r.getClientRects(), b=rs.length===1&&rect(rs[0]);return b&&hit(owner,b)?b:null;
 }
 function paragraph(e){
   if(!box(e)||e.querySelector('a,button,input,textarea,select,img,svg,canvas,[contenteditable]'))return '';
   const desired=norm(e.textContent);
   if(desired.length<4||desired.length>190||risk.test(desired)||/https?:|[\w.+-]+@[\w.-]+/.test(desired))return '';
   const walk=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
   let count=0,vis=false;
   for(let n=walk.nextNode();n;n=walk.nextNode()){
      if(++count>12)return '';
      if(n.data.trim()&&glyph(n,e))vis=true;
   }
   return vis?desired:'';
 }
 const hs=[...document.querySelectorAll('h1')];
 const visible=hs.filter(x=>box(x)&&hit(x,[...box(x).slice(0,2),Math.min(40,box(x)[2]),box(x)[3]]));
 if(visible.length!==1)return null;
 const h=visible[0],area=h.closest('section,main,article'), b=box(h), nodes=h.childNodes;
 if(!area||!shown(area)||h.parentElement.isContentEditable||nodes.length!==3||nodes[0].nodeType!==Node.TEXT_NODE||
    nodes[1].nodeName!=='BR'||!['SPAN','EM','STRONG'].includes(nodes[2].nodeName)||nodes[2].childNodes.length!==1||
    nodes[2].firstChild?.nodeType!==Node.TEXT_NODE)return null;
 const first=nodes[0], suffix=nodes[2], a=norm(first.data), tail=norm(suffix.textContent);
 if(!/^[A-Za-z][A-Za-z .,'-]{2,69}$/.test(a)||!/^[A-Za-z][A-Za-z .,'-]{3,75}$/.test(tail)||risk.test(a+' '+tail))return null;
 const editable=h.isContentEditable;
 if(editable!==p.editable||!editable&&suffix.isContentEditable)return null;
 const g=glyph(first,h), colored=glyph(suffix.firstChild,suffix);
 if(!g||!colored||g[1]<b[1]-16||colored[1]<=g[1]||g[2]<35||g[3]<35||colored[2]<35||
    g[1]+g[3]-colored[1]>Math.min(28,.26*Math.min(g[3],colored[3]))||
    [h,suffix].some(e=>['::before','::after'].some(k=>!['none','normal'].includes(getComputedStyle(e,k).content))))return null;
 const cap=Math.max(g[1]+g[3],p.firstBottom||0)+2;
 const low=Math.max(colored[1],cap);
 const contextBox=[colored[0],low,colored[2],colored[1]+colored[3]-low];
 if(contextBox[3]<35||!hit(suffix,contextBox))return null;
 const ctx=[...area.querySelectorAll('p')].filter(x=>x.closest('section,main,article')===area);
 if(!ctx.length||ctx.length>5)return null;
 const ideas=ctx.map(paragraph);
 if(ideas.some(x=>!x)||!ideas.some(s=>editHint.test(s)))return null;
 const btns=[...document.querySelectorAll('button')];
 if(btns.length>120)return null;
 const action=editable?/^(?:done editing|finish editing|preview|完成编辑|结束编辑|预览)$/i:/^(?:edit|edit title|edit document|编辑|编辑标题)$/i;
 const buttonMatches=[];
 for(const t of btns){
   const name=norm(t.getAttribute('aria-label')||t.getAttribute('title')||t.innerText).replace(/^[^\p{L}]+/u,'');
   const tb=box(t,true);
   if(!action.test(name)||!tb||t.form||t.disabled||t.isContentEditable||
      ['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','commandfor'].some(k=>t.hasAttribute(k)))continue;
   buttonMatches.push({t,tb});
 }
 if(buttonMatches.length!==1)return null;
 const {t,tb}=buttonMatches[0], st=getComputedStyle(suffix);
 const k=key(h,'semantic:'+area.tagName.toLowerCase()+'-rich-heading');
 const toggleKey=key(t,'semantic:rich-edit-toggle');
 if(p.toggleKey&&p.toggleKey!==toggleKey)return null;
 return {key:k,toggleKey,url:location.href,stamp:performance.timeOrigin,editable,heading:a,glyphBox:g,box:b,
         contextBox,context:[tail,...ideas],structure:[suffix.tagName,tail,st.color,st.fontFamily,st.fontSize,st.fontWeight,
               st.fontStyle,st.lineHeight,st.letterSpacing,st.textDecorationLine],
         toggleBox:tb,headingIndex:hs.indexOf(h),toggleIndex:btns.indexOf(t)};
}"""

_IDENT=r"""([h,br,suffix,button,b])=>{
 const current=document.querySelectorAll('h1')[b.headingIndex], t=document.querySelectorAll('button')[b.toggleIndex];
 return h?.isConnected&&h===current&&button?.isConnected&&button===t&&
        h.childNodes.length===3&&h.childNodes[0].nodeType===Node.TEXT_NODE&&h.childNodes[1]===br&&
        h.childNodes[2]===suffix&&location.href===b.url&&performance.timeOrigin===b.stamp;
}"""

_SELECT=r"""(e,p)=>{
 const n=e.childNodes[0];
 if(location.href!==p.url||performance.timeOrigin!==p.stamp||!e.isConnected||!e.isContentEditable||
    document.activeElement!==e||e.childNodes.length!==3||n?.nodeType!==Node.TEXT_NODE||
    n.data.replace(/\s+/g,' ').trim()!==p.heading)return false;
 const s=getSelection(), range=document.createRange();
 if(!s)return false;
 range.setStart(n,0);range.setEnd(n,n.data.length);
 s.removeAllRanges();s.addRange(range);
 return s.rangeCount===1&&s.anchorNode===n&&s.focusNode===n&&s.anchorOffset===0&&s.focusOffset===n.data.length;
}"""


def _raw(page,editable=False,base=None):
    url=getattr(page,"url",None)
    if not isinstance(url,str) or not URL.fullmatch(url):
        return None
    p=dict(editable=editable,firstBottom=0,toggleKey=None)
    if base:
        p.update(firstBottom=base["glyphBox"][1]+base["glyphBox"][3],toggleKey=base["toggleKey"])
    r=page.evaluate(_SCAN,p)
    if (not isinstance(r,dict) or r.get("url")!=url or r.get("editable") is not editable or
        type(r.get("stamp")) not in (int,float) or not math.isfinite(r["stamp"]) or r["stamp"]<=0 or
        not all(_box(r.get(k)) for k in ("box","glyphBox","contextBox","toggleBox"))):
        return None
    return r


def _hash(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()


def _record(r):
    return dict(kind=KIND,contextSha256=_hash(r["context"]),structureSha256=_hash(r["structure"]),
                **{k:r[k] for k in ("key","toggleKey","stamp","url","editable","heading","glyphBox","box","contextBox")})


def _same(page,handles,record):
    return page.evaluate(_IDENT,[*handles,{k:record[k] for k in ("headingIndex","toggleIndex","url","stamp")}]) is True


def _bound(a,b):
    return bool(b and all(a[k]==b[k] for k in ("key","toggleKey","stamp","url","context","structure")) and
                _near(a["box"],b["box"]) and _near(a["contextBox"],b["contextBox"]))


def observe(page):
    try:
        saved=_OWNED.get(page)
        if not saved:
            r=_raw(page)
        else:
            orig,after,handles=saved
            r=_raw(page,False,orig)
            if not _bound(after,r) or r["heading"]!=after["heading"] or not _same(page,handles,r):
                return None
        return _record(r) if r else None
    except Exception:
        return None


def candidates(page):
    try:
        if _OWNED.get(page):
            return []
        r=_raw(page)
        if not r or r["heading"]==SAMPLE:
            return []
        return [dict(i=INDEX,id=r["key"],tag=KIND,type=KIND,label="Edit and preview heading",
                     richHeadingKey=r["key"],richToggleKey=r["toggleKey"],box=r["box"],form=False,hint="")]
    except Exception:
        return []


def perform(page,row,probe,*,control):
    if probe!=PROBE or type(control) is not bool or not isinstance(row,dict):
        raise Rejected("rich_heading_bad_probe")
    cand=candidates(page)
    if len(cand)!=1 or any(row.get(k)!=cand[0][k] for k in
          ("i","id","tag","type","richHeadingKey","richToggleKey")) or not _near(row.get("box"),cand[0]["box"]):
        raise Rejected("rich_heading_candidate_changed")
    before=_raw(page)
    if not before or before["key"]!=row["richHeadingKey"] or before["toggleKey"]!=row["richToggleKey"]:
        raise Rejected("rich_heading_original_missing")
    handles=[]
    keep=False
    try:
        h=page.locator("h1").nth(before["headingIndex"]).element_handle(timeout=1200);handles.append(h)
        br=h.query_selector(":scope > br");handles.append(br)
        suffix=h.query_selector(":scope > span,:scope > em,:scope > strong");handles.append(suffix)
        t=page.locator("button").nth(before["toggleIndex"]).element_handle(timeout=1200);handles.append(t)
        if not _same(page,handles,before):
            raise Rejected("rich_heading_original_identity")
        opened=time.monotonic()
        t.click(timeout=1200)
        page.wait_for_timeout(170)
        started=_raw(page,True,before)
        if not _bound(before,started) or started["heading"]!=before["heading"] or not _same(page,handles,started):
            raise Rejected("rich_heading_only_original_may_enter_edit")
        h.focus()
        spec={k:started[k] for k in ("url","stamp","heading")}
        if not h.evaluate(_SELECT,spec):
            raise Rejected("rich_heading_first_text_selection_failed")
        at=time.monotonic()
        if not control:
            page.keyboard.insert_text(SAMPLE)
        expected=before["heading"] if control else SAMPLE
        page.wait_for_timeout(200)
        active=_raw(page,True,before)
        if not _bound(before,active) or active["heading"]!=expected or not _same(page,handles,active):
            raise Rejected("rich_heading_edit_changed_native_structure")
        preview=time.monotonic()
        t.click(timeout=1200)
        page.mouse.move(1,1)
        page.wait_for_timeout(240)
        after=_raw(page,False,before)
        if not _bound(before,after) or after["heading"]!=expected or not _same(page,handles,after):
            raise Rejected("rich_heading_preview_not_original")
        _OWNED[page]=(before,after,handles)
        keep=True
        return dict(op=OP,probe=PROBE,key=before["key"],toggleKey=before["toggleKey"],control=control,
                    before=_record(before),started=_record(started),after=_record(after),
                    openedAt=opened,at=at,previewAt=preview,openBox=before["toggleBox"],toggleBox=active["toggleBox"],
                    modeOnlyControl=control,sameElementBeforeAfter=True,originalStructureKept=True,
                    sameDocument=True,savesClaimed=False)
    except Rejected:
        raise
    except Exception:
        raise Rejected("rich_heading_native_action_failed") from None
    finally:
        if not keep:
            for el in handles:
                if el is not None:
                    try:el.dispose()
                    except Exception:pass
