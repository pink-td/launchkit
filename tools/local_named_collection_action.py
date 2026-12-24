"""Observation and safe native reopen for one anonymous child record route."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from hashlib import sha256
import re
import time

from tools import scene_route as scene


_URL=re.compile(r"https://preview\.invalid/(?!/)[^?#\x00-\x20]{0,500}")
_PATH=re.compile(r"(?:0|[1-9][0-9]{0,3})(?:/(?:0|[1-9][0-9]{0,3})){0,14}")
_STAMP=re.compile(r"[0-9]{9,16}(?:\.[0-9]{1,6})?")
_PROBES=frozenset(scene.CHILD_VALUES.values())
_PARENTS=frozenset({v for _,_,v in scene.DOMAINS})
_ADD=re.compile(r"^(?:\+\s*)?(?:add|create|new)(?: (?:a|an|another))?(?: "
    r"(?:task|subtask|item|entry|card|note|step|ingredient|record))?$",re.I)
_STALE=2.4


class Rejected(ValueError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)


def _matches(pattern,value):
    return isinstance(value,str) and bool(pattern.fullmatch(value))


def _step(value,kind):
    if not isinstance(value,dict) or value.get("op")!=kind:
        return None
    row=value.get("row",value)
    if not isinstance(row,dict) or row.get("form"):
        return None
    label=scene._label(row)
    if not label or len(label)>90 or scene.BLOCK.search(
        " ".join(scene._text(row.get(k),100) for k in ("label","hint","placeholder","id"))
    ):
        return None
    if kind=="fill":
        if (row.get("tag") not in ("input","textarea") or row.get("type") not in ("text","","textarea") or
           row.get("inputmode") in ("numeric","decimal","email","url","tel")):
            return None
    elif not ((row.get("tag")=="button" or row.get("role")=="button" or
               row.get("tag")=="input" and row.get("type") in ("button","submit")) and
              value.get("value",value.get("probe")) in ("",None)):
        return None
    return row


def _blank(row):
    import unicodedata
    name=scene._label(row).lstrip()
    at=0
    while at<len(name) and (unicodedata.category(name[at]) in ("So","Sk","Mn") or name[at].isspace()):
        at+=1
    return bool(scene.BLANK.match(name[at:]) or re.match(r"^start\s+blank(?:\s|$)",name[at:],re.I))


def intent(plan):
    """Classify just opener, optional parent title, blank, child fill, Add."""
    if isinstance(plan,dict):
        plan=plan.get("steps")
    if not isinstance(plan,(tuple,list)) or len(plan) not in (4,5):
        return None
    blank=len(plan)-3
    no, middle, fill, final=(_step(plan[i],op) for i,op in ((0,"click"),(blank,"click"),(blank+1,"fill"),(blank+2,"click")))
    if not all((no,middle,fill,final)) or _blank(no) or not _blank(middle):
        return None
    if (not scene.START.fullmatch(scene._label(no)) or
        not (scene.CONTAINER.search(scene._label(no)) or scene.GENERIC.fullmatch(scene._label(no))) or
        not _ADD.fullmatch(scene._label(final))):
        return None
    lab=scene._label(fill)+" "+scene._text(fill.get("placeholder"),70)
    key=plan[blank+1].get("value",plan[blank+1].get("probe"))
    if not isinstance(key,str) or key not in _PROBES or scene.CONTAINER.search(lab) or scene.SECONDARY.search(lab) or not (scene.CHILD.search(lab) or scene.CHILD_SHORT.search(lab)):
        return None
    parent_value=None
    if blank==2:
        parent=_step(plan[1],"fill")
        if parent is None:return None
        label=scene._label(parent)+" "+scene._text(parent.get("placeholder"),70)
        parent_value=plan[1].get("value",plan[1].get("probe"))
        if (not isinstance(parent_value,str) or parent_value not in _PARENTS or scene.SECONDARY.search(label)
                or not (scene.CONTAINER.search(label) or re.search(r"\b(?:name|title)\b",label,re.I))):
            return None
    return {"probe":key,"openerIndex":0,"blankIndex":blank,"parentFillIndex":1 if blank==2 else None,
            "childFillIndex":blank+1,"commitIndex":blank+2,"parentSynthetic":parent_value,
            "blankLabel":scene._label(middle),"addLabel":scene._label(final)}


@dataclass(frozen=True,slots=True)
class ParentBinding:
    owner_key: str | None
    title_hash: str
    stamp: str
    url: str
    workspace_key: str
    header_key: str | None
    wizard_key: str | None
    _title: str=field(repr=False)
    _add: str=field(repr=False)

    def facts(self):
        return {"ownerKey":self.owner_key,"titleHash":self.title_hash,"stamp":self.stamp,"url":self.url}

    def proof_scope(self):
        """Ephemeral only: pass to the visible DOM proof, never a receipt."""
        if not self.owner_key:
            raise Rejected("nested_record_parent_binding_missing")
        return {"ownerKey":self.owner_key,"titleHash":self.title_hash,"title":self._title}


DOM_JS=r"""
(cfg) => {
 const doc=document,body=doc.body,root=doc.documentElement;
 if(!body||!root||location.origin!=="https://preview.invalid"||location.href!==cfg.url)return null;
 const stamp=String(performance.timeOrigin);
 if(!/^[0-9]{9,16}(?:\.[0-9]{1,6})?$/.test(stamp)||cfg.stamp&&cfg.stamp!==stamp)return null;
 const invis="[hidden],[inert],[aria-hidden=true],template";
 const bad="form,iframe,object,embed,nav,footer,[role=menu],[role=alert],[role=status],a[href],[aria-live]:not([aria-live=off]),[contenteditable]:not([contenteditable=false])";
 const detailBad=bad+",dialog,[role=dialog],[aria-modal=true]";
 const sensitive=/\b(?:account|password|credential|token|login|sign[ -]?in|pay(?:ment)?|billing|profile|address|phone|e[- ]?mail|patient|medical|share|upload|delete|invite|settings|private)\b|https?:|[@<>\\/]|[0-9]{4,}/i;
 const norm=t=>String(t||"").trim().replace(/\s+/g," ");
 const headline="h1,h2,h3,h4,h5,h6,[role=heading]";
 const titleLeaves=headline+",span,strong,p,div";
 function plainHit(e,title){
    if(!visible(e,false)||e.children.length||!Array.from(e.childNodes).every(n=>n.nodeType===3)||norm(e.innerText)!==title)return false;
    try {
      const range=doc.createRange();range.selectNodeContents(e);
      const q=range.getBoundingClientRect(), own=e.getBoundingClientRect();
      if(range.getClientRects().length!==1||!Number.isFinite(q.x)||!Number.isFinite(q.y)||q.width<8||q.height<6||
         q.x<own.x-.7||q.y<own.y-.7||q.right>own.right+.7||q.bottom>own.bottom+.7)return false;
      return e.contains(doc.elementFromPoint(q.x+q.width/2,q.y+q.height/2));
    }catch(_){return false;}
 }
 const who="main,[role=main]";
 const scoped="section,article,div,aside,[role=region],[role=group]";
 function bounds(e) {
   if(!e||e.ownerDocument!==doc)return null;
   const x=e.getBoundingClientRect();
   return Number.isFinite(x.x)&&Number.isFinite(x.y)&&x.width>=5&&x.height>=5&&x.x>=-.2&&x.y>=-.2&&
      x.right<=root.clientWidth+.2&&x.bottom<=root.clientHeight+.2?[x.x,x.y,x.width,x.height]:null;
 }
 function visible(e,hit=true){
   const x=bounds(e);
   if(!x||e.closest(invis))return false;
   for(let a=e;a&&a!==root;a=a.parentElement){
      const s=getComputedStyle(a);
      if(s.display==="none"||s.visibility!=="visible"||Number(s.opacity)<.15)return false;
   }
   return !hit||e.contains(doc.elementFromPoint(x[0]+x[2]/2,x[1]+x[3]/2));
 }
 function path(e){
   const ids=[];
   for(let a=e;a&&a!==body&&ids.length<15;a=a.parentElement){
     if(!a.parentElement)return null;
     const i=Array.prototype.indexOf.call(a.parentElement.children,a);
     if(i<0||i>9999)return null;ids.unshift(i);
     if(a.parentElement===body)return ids.join("/");
   }
   return null;
 }
 const scopes=Array.from(doc.querySelectorAll(who)).filter(e=>visible(e,false)&&!e.closest(detailBad));
 if(scopes.length!==1)return null;
 const workspace=scopes[0],workspaceKey=path(workspace);
 if(!workspaceKey||cfg.workspaceKey&&workspaceKey!==cfg.workspaceKey)return null;
 function safe(e){
   for(let a=e,i=0;a&&i<14;a=a.parentElement,i++){
     if(a.matches(bad)||a.form||a.matches("input[type=file],input[type=password],input[type=email],input[type=tel]")||
       Array.from(a.attributes||[]).some(x=>/^on/i.test(x.name)||
          ["href","target","action","form","formaction","formmethod","formtarget","formenctype","formnovalidate","command","commandfor","popovertarget","data-href","data-url","data-action-url"].includes(x.name)))return false;
     if(a===body)return true;
   }
   return false;
 }
 function button(e,custom=false) {
   return (e.tagName==="BUTTON"&&(!e.getAttribute("role")||e.getAttribute("role")==="button")||
      custom&&e.getAttribute("role")==="button"&&e.getAttribute("tabindex")==="0"&&e.tabIndex===0)&&
      safe(e)&&!e.disabled&&e.getAttribute("aria-disabled")!=="true"&&!e.hasAttribute("aria-haspopup")&&
      !e.hasAttribute("aria-pressed")&&visible(e);
 }
 const label=e=>norm(e.getAttribute("aria-label")||e.innerText||e.getAttribute("title")).slice(0,100);
 const titleField=/^(?:title|name|(?:list|project|board|collection|checklist|folder|notebook|document) (?:title|name)|name (?:a|the|your|this) (?:list|project|board|collection|checklist|folder|notebook|document))$/i;
 const collectionName=/\b(?:planning|project|board|list|collection|folder|notebook|checklist|document|tasks?|workspace|draft|untitled)\b/i;
 const datedPrefix=/^(?:(?:new|daily|weekly|personal|work) )?(?:shopping(?: list)?|basket|grocer(?:y|ies)(?: list)?|project|board|list|collection|folder|notebook|checklist|document|task(?: list)?|workspace|draft|untitled)$/i;
 function datedDefault(t){
   const suffix=" "+new Intl.DateTimeFormat("en-US",{month:"short",day:"numeric",year:"numeric"}).format(new Date());
   return t.endsWith(suffix)&&datedPrefix.test(t.slice(0,-suffix.length));
 }
 const safeTitle=t=>typeof t==="string"&&t.length>=3&&t.length<=65&&
      (datedDefault(t)||(!sensitive.test(t)&&/^[A-Za-z][A-Za-z0-9 !'&().-]{2,64}$/.test(t)));
 function titleLabel(e,explicit=false){
   const labels=Array.from(e.labels||[]).filter(z=>visible(z,false)).map(z=>norm(z.innerText));
   const l=norm(e.getAttribute("aria-label")||labels[0]||(!explicit&&e.getAttribute("placeholder")));
   return labels.length<=1&&l.length<=80&&titleField.test(l);
 }
 function sameTitle(e,t) {
   return !e.closest(detailBad+",button,[role=button]")&&visible(e)&&!e.children.length&&norm(e.innerText)===t;
 }
 const auth="input[type=password],input[type=email],input[type=tel],input[type=file],input[autocomplete*=password],form,iframe,object,embed";
 if(cfg.phase==="wizard"){
   const raw=doc.querySelectorAll("button,[role=button]");
   if(raw.length>1800)return null;
   const blank=Array.from(raw).filter(e=>button(e)&&label(e)===cfg.blankLabel);
   if(blank.length!==1||!path(blank[0]))return null;
   const rb=blank[0], hosts=[];
   for(let a=rb.parentElement,i=0;a&&a!==body&&a!==workspace&&i<6;a=a.parentElement,i++){
     if(!a.matches(scoped+",dialog,[role=dialog]")||!visible(a,false)||a.querySelector(auth))continue;
     const boundsA=bounds(a);
     if(boundsA[2]>root.clientWidth*.88||boundsA[3]>root.clientHeight*.9)continue;
     const fields=Array.from(a.querySelectorAll("input[type=text],input:not([type])")).filter(f=>
       !f.disabled&&!f.readOnly&&safe(f)&&visible(f)&&titleLabel(f));
     if(fields.length!==1)continue;
     const t=fields[0].value;
     if(!safeTitle(t)||cfg.parentSynthetic&&t!==cfg.parentSynthetic||
       !cfg.parentSynthetic&&(t!==fields[0].defaultValue||!(collectionName.test(t)||datedDefault(t))||datedDefault(t)&&!titleLabel(fields[0],true)))continue;
     hosts.push({wizardKey:path(a),title:t});
   }
   if(!hosts.length||!hosts[0].wizardKey||hosts.some(z=>z.title!==hosts[0].title))return null;
   return {stamp,workspaceKey,...hosts[0]};
 }
 if(!safeTitle(cfg.title))return null;
 if(cfg.phase==="detail"){
   if(cfg.previousStamp&&cfg.previousStamp===stamp)return null;
   const hs=workspace.querySelectorAll(headline+",input[type=text],input:not([type])");
   if(hs.length>200)return null;
   const heads=Array.from(hs).filter(h=>h.tagName!=="INPUT"?sameTitle(h,cfg.title):
     !h.closest(detailBad+",button,[role=button]")&&!h.disabled&&safe(h)&&visible(h)&&
     titleLabel(h,true)&&h.value===cfg.title&&h.defaultValue===cfg.title);
   if(heads.length!==1)return null;
   const head=heads[0],hk=path(head);
   for(let a=head.parentElement,i=0;a&&a!==workspace&&i<7;a=a.parentElement,i++){
      if(!a.matches(scoped)||a.closest(detailBad)||!visible(a,false)||a.querySelector(auth))continue;
      const b=bounds(a),h=bounds(head);
      if(b[2]>root.clientWidth*.94||b[3]>root.clientHeight*.94||
         h[1]-b[1]>Math.min(110,b[3]*.38))continue;
      const bs=a.querySelectorAll("button,[role=button]");
      if(bs.length>65)return null;
      const add=Array.from(bs).filter(x=>!x.closest(detailBad)&&safe(x)&&visible(x,false)&&label(x)===cfg.addLabel&&x.tagName==="BUTTON");
      if(add.length===1&&hk&&path(a))return {stamp,workspaceKey,ownerKey:path(a),headerKey:hk};
      if(add.length>1)return null;
   }
   return null;
 }
 if(cfg.phase==="open"||cfg.phase==="handle"){
   if(cfg.previousStamp===stamp)return null;
   const dialogs=doc.querySelectorAll("dialog[open],[role=dialog][aria-modal=true]");
   if(dialogs.length>48||Array.from(dialogs).some(e=>{
     if(e.closest(invis))return false;
     const r=e.getBoundingClientRect();
     return r.width>0&&r.height>0&&e.getClientRects().length>0&&
       getComputedStyle(e).visibility==="visible";
   })||doc.querySelector("input[type=password]"))return null;
   const all=workspace.querySelectorAll("button,[role=button]");
   if(all.length>320)return null;
   const matches=[];let labelMatches=0;
   for(const e of all){
     // An explicit accessible name cannot be inferred from card text. The
     // independent title may be a separate passive heading inside a role card.
     if(!button(e,true)||norm(e.getAttribute("aria-label"))!==("Open "+cfg.title)||
        e.querySelector("a[href],button,[role=button],input,select,textarea,form,iframe,object,embed"))continue;
     if(++labelMatches>1)return null;
     const card=e.closest("li,article,section,[role=listitem],[role=row]");
     let found=null;
     const containers=[card,e,e.parentElement].filter((a,i,x)=>a&&x.indexOf(a)===i&&a!==workspace&&workspace.contains(a));
     for(const a of containers){
       const q=a.querySelectorAll(titleLeaves);
       if(q.length>40||a.querySelector(auth))continue;
       const exact=Array.from(q).filter(h=>h!==e&&!h.closest(bad)&&plainHit(h,cfg.title));
       if(exact.length===1){found=exact[0];break;}
       if(exact.length>1)return null;
     }
     if(!found||!path(e)||!path(found))continue;
     matches.push({e,buttonKey:path(e),labelKey:path(found)});
   }
   if(matches.length!==1)return null;
   const a=matches[0];
   if(cfg.phase==="handle"){
     return cfg.buttonKey===a.buttonKey&&cfg.labelKey===a.labelKey?a.e:null;
   }
   return {stamp,workspaceKey,buttonKey:a.buttonKey,labelKey:a.labelKey};
 }
 return null;
}
"""


def _shape(data,phase):
    if not isinstance(data,dict) or not _matches(_STAMP,data.get("stamp")) or not _matches(_PATH,data.get("workspaceKey")):
        return False
    required={"wizard":("wizardKey",),"detail":("ownerKey","headerKey"),"open":("buttonKey","labelKey")}[phase]
    return all(_matches(_PATH,data.get(k)) for k in required)


def _url(page):
    value=page.url
    if not _matches(_URL,value):
        raise Rejected("nested_record_document_not_isolated")
    return value


def _title_ok(value):
    return (isinstance(value,str) and 3<=len(value)<=65 and
            (bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9 !'&().-]{2,64}",value)) or
             bool(re.fullmatch(r"[A-Za-z][A-Za-z ]{1,28} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) [1-9][0-9]?, [0-9]{4}",value)))
            and not scene.BLOCK.search(value) and not scene.AUTH.search(value))


def _digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def _state(page,phase,parent,**kwargs):
    u=_url(page)
    if u!=parent.url or parent.title_hash!=_digest(parent._title):
        raise Rejected("nested_record_exact_document_changed")
    return page.evaluate(DOM_JS,dict(phase=phase,url=u,workspaceKey=parent.workspace_key,
                          title=parent._title,addLabel=parent._add,**kwargs))


def before(page,intent,*,phase,parent=None):
    """Capture pristine wizard, then re-identify the named local detail scope."""
    if phase=="wizard":
        if (parent is not None or not isinstance(intent,dict) or
            not isinstance(intent.get("probe"),str) or intent["probe"] not in _PROBES or
            not isinstance(intent.get("blankLabel"),str) or not isinstance(intent.get("addLabel"),str) or
            not _ADD.fullmatch(intent["addLabel"]) or
            intent.get("parentSynthetic") is not None and intent["parentSynthetic"] not in _PARENTS):
            raise Rejected("nested_record_route_not_approved")
        u=_url(page)
        got=page.evaluate(DOM_JS,dict(phase=phase,url=u,blankLabel=intent["blankLabel"],
                                     parentSynthetic=intent.get("parentSynthetic")))
        if not _shape(got,phase) or not _title_ok(got.get("title")) or page.url!=u:
            raise Rejected("nested_record_pristine_title_not_verified")
        t=got["title"]
        return ParentBinding(None,_digest(t),got["stamp"],u,got["workspaceKey"],None,
                             got["wizardKey"],t,intent["addLabel"])
    if phase!="detail" or not isinstance(parent,ParentBinding):
        raise Rejected("nested_record_parent_binding_missing")
    got=_state(page,phase,parent,stamp=parent.stamp)
    if (not _shape(got,phase) or got["stamp"]!=parent.stamp or got["workspaceKey"]!=parent.workspace_key or
        page.url!=parent.url or parent.owner_key is not None and (
         got["ownerKey"]!=parent.owner_key or got["headerKey"]!=parent.header_key)):
        raise Rejected("nested_record_same_detail_not_verified")
    return replace(parent,owner_key=got["ownerKey"],header_key=got["headerKey"])


def reopen(page,parent,request_monitor):
    """After host reload, click only a matched local record in the fresh document."""
    if not isinstance(parent,ParentBinding) or parent.owner_key is None or not callable(request_monitor):
        raise Rejected("nested_record_reopen_not_approved")
    if request_monitor() is not True:
        raise Rejected("nested_record_request_monitor_rejected")
    got=_state(page,"open",parent,previousStamp=parent.stamp)
    if (not _shape(got,"open") or got["stamp"]==parent.stamp or got["workspaceKey"]!=parent.workspace_key or
            request_monitor() is not True):
        raise Rejected("nested_record_reopen_control_not_verified")
    h=page.evaluate_handle(DOM_JS,dict(phase="handle",url=parent.url,workspaceKey=parent.workspace_key, title=parent._title,
        stamp=got["stamp"],previousStamp=parent.stamp,buttonKey=got["buttonKey"],labelKey=got["labelKey"]))
    el=h.as_element()
    if el is None:
        h.dispose()
        raise Rejected("nested_record_reopen_target_changed")
    try:
        if page.url!=parent.url or request_monitor() is not True:
            raise Rejected("nested_record_request_monitor_rejected")
        el.click(timeout=1250)
    finally:
        el.dispose()
    end=time.monotonic()+_STALE
    while time.monotonic()<end:
        if request_monitor() is not True:
            raise Rejected("nested_record_request_monitor_rejected")
        current=_state(page,"detail",parent,stamp=got["stamp"],previousStamp=parent.stamp,reopening=True)
        if _shape(current,"detail") and current["stamp"]==got["stamp"] and current["workspaceKey"]==parent.workspace_key:
            if request_monitor() is not True:
                raise Rejected("nested_record_request_monitor_rejected")
            return replace(parent,owner_key=current["ownerKey"],header_key=current["headerKey"],stamp=current["stamp"],wizard_key=None)
        page.wait_for_timeout(75)
    raise Rejected("nested_record_reopened_detail_missing")
