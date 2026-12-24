"""Proof of one native record in a new, explicitly named, reopened container."""
from __future__ import annotations

import hashlib
import json
import re

from backend.cinema.surface_proof import _box, _contains, _frames, _near, _norm, _open_jpeg
from tools.inventory_native_proof import _joint, _overlap, _same_image_set, _text_patch
from tools.scene_route import CHILD_VALUES

KIND = "native-persisted-record"
SCOPE = "same-named-container-record-reopened/v1"
PROBES = frozenset(CHILD_VALUES.values())
_PATH = re.compile(r"(?:0|[1-9][0-9]{0,3})(?:/(?:0|[1-9][0-9]{0,3})){0,14}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_STAMP = re.compile(r"[0-9]{9,16}(?:\.[0-9]{1,6})?\Z")

OBSERVE_JS = r"""
async (a) => {
 const body=document.body, ownerKey=a?.ownerKey, title=a?.title, probe=a?.probe, titleHash=a?.titleHash;
 if(!body||!/^(?:0|[1-9][0-9]{0,3})(?:\/(?:0|[1-9][0-9]{0,3})){0,14}$/.test(ownerKey||"")||
     !/^[0-9a-f]{64}$/.test(titleHash||"")||typeof title!=="string"||!title.trim()||title.length>80||
     !["Pack color swatches","Sketch the cover layout","Roasted pepper wrap","Measure the display shelf"].includes(probe))return null;
 const owner=ownerKey.split("/").reduce((p,i)=>p?.children[Number(i)],body);
 const NO="dialog,[role=dialog],[aria-modal=true],input,button,textarea,select,option,a[href],[role=button],"+
  "[contenteditable]:not([contenteditable=false]),[hidden],[aria-hidden=true],[inert],template,iframe,object,embed,[role=alert],[role=status],[aria-live]:not([aria-live=off])";
 const risk=/\b(?:login|sign[- ]?in|pass(?:word|code)|email|phone|credential|cardholder|payment|billing|account|token|private)\b|[<>@]/i;
 const d=document;
 const clean=s=>String(s||"").trim().replace(/\s+/g," ");
 function validBox(r){
   return r&&[r.left,r.top,r.width,r.height].every(Number.isFinite)&&r.left>=0&&r.top>=0&&
      r.right<=innerWidth+.1&&r.bottom<=innerHeight+.1&&r.width>=4&&r.height>=4;
 }
 function hit(e,x,y){const m=d.elementFromPoint(x,y);return !!m&&e.contains(m)&&!m.closest(NO);}
 function shown(e,requireHit=false){
   if(!e||e.closest(NO))return false;
   const b=e.getBoundingClientRect();
   if(!validBox(b))return false;
   for(let x=e;x&&x!==body;x=x.parentElement){
     const s=getComputedStyle(x);
     if(s.visibility!=="visible"||s.display==="none"||Number(s.opacity)<.2||s.contentVisibility==="hidden")return false;
   }
   return !requireHit||hit(e,b.left+b.width/2,b.top+b.height/2);
 }
 const box=r=>[r.left,r.top,r.width,r.height].map(v=>Math.round(v*1000)/1000);
 const inside=(p,c)=>p.left<=c.left+.4&&p.top<=c.top+.4&&p.right>=c.right-.4&&p.bottom>=c.bottom-.4;
 const digest=async v=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(v))))
    .map(x=>x.toString(16).padStart(2,"0")).join("");
 if(!owner||owner===body||!owner.matches("section,article,div,main,[role=region],[role=group]")||
      !shown(owner)||risk.test(title)||clean(title)!==title||await digest(title)!==titleHash)return null;
 const titles=Array.from(owner.querySelectorAll("h1,h2,h3,h4,h5,h6,[role=heading]")).filter(e=>shown(e,true));
 if(titles.length>16)return null;
 // A heading is preferred. A really named region may itself own the exact
 // title, but a draft textbox, tab, generic button or fabricated name cannot.
 const matching=titles.filter(e=>clean(e.innerText)===title);
 const ownerName=clean(owner.getAttribute("aria-label"));
 const labelId=owner.getAttribute("aria-labelledby");
 const label=labelId&&/^[A-Za-z][A-Za-z0-9_:-]{0,75}$/.test(labelId)?d.getElementById(labelId):null;
 const titleInputs=[...owner.querySelectorAll("input[type=text],input:not([type])")].filter(e=>{
   const b=e.getBoundingClientRect(),s=getComputedStyle(e);
   if(!validBox(b)||s.visibility!=="visible"||s.display==="none"||Number(s.opacity)<.5||
      e.disabled||e.closest("dialog,[role=dialog],form,[hidden],[inert],[aria-hidden=true]")||
      b.top-owner.getBoundingClientRect().top>150) return false;
   const name=clean(e.getAttribute("aria-label")||e.labels?.[0]?.innerText);
   const nativeHit=d.elementFromPoint(b.left+b.width*.5,b.top+b.height*.5);
   return /^(?:list|container|collection|project|notebook) (?:name|title)$/i.test(name)&&nativeHit===e&&e.value===title;
 });
 if(matching.length!==1 && !(matching.length===0&&
     ((owner.matches("[role=region],[role=group],section,article")&&ownerName===title)||
      (label&&owner.contains(label)&&shown(label,true)&&clean(label.innerText)===title)||titleInputs.length===1)))return null;
 const content=owner.querySelectorAll("ul");
 if(content.length>10)return null;
 const lists=[...content].filter(x=>shown(x));
 if(lists.length>1)return null;
 const initial=owner.getBoundingClientRect();
 if(!validBox(initial)||initial.width<65||initial.height<35)return null;
 const EMPTY=/^(?:no (?:items?|tasks?|entries|notes?|ingredients|records) (?:yet|added yet)|(?:this|the) (?:list|collection|project|notebook) is empty)[.!]?(?:\s+(?:[—–-]\s*)?(?:add|create) (?:(?:an? |your first )(?:item|task|entry|note|ingredient|record)|one|some(?= below))(?: (?:below|to (?:get started|start)))?[.!]?)?$/i;
 function emptyState(placeholder=null){
   const controls=[...owner.querySelectorAll("input,textarea")].filter(e=>{
     const b=e.getBoundingClientRect(),s=getComputedStyle(e);
     return validBox(b)&&s.visibility==="visible"&&s.display!=="none"&&!e.disabled&&!e.readOnly&&
      !e.closest("dialog,[role=dialog],[hidden],[aria-hidden=true]")&&
      (e.tagName==="TEXTAREA"||e.type==="text"||e.type==="search");
   });
   const nodes=owner.querySelectorAll("p,span,div,small");
   if(nodes.length>110||controls.length>8)return null;
   const candidates=(placeholder?[placeholder]:[...nodes]).filter(e=>!e.children.length&&shown(e,true)&&EMPTY.test(clean(e.innerText)));
   if(candidates.length!==1||!controls.length)return null;
   const state=candidates[0].getBoundingClientRect();
   if(!inside(initial,state)||!controls.some(e=>{
      const q=e.getBoundingClientRect();
      return Math.abs(q.left+q.width*.5-state.left-state.width*.5)<510&&
       Math.abs(q.top+q.height*.5-state.top-state.height*.5)<390;
   }))return null;
   return box(state);
 }
 const stamp=String(performance.timeOrigin);
 if(!/^[0-9]{9,16}(?:\.[0-9]{1,6})?$/.test(stamp))return null;
 let row=null, empty=null, markerNode=null;
 const lc=lists.length?Array.from(lists[0].children):[];
 if(lc.some(e=>e.tagName!=="LI")||lc.length>1)return null;
 const placeholder=lc.length===1&&lc[0].parentElement===lists[0]&&lc[0].children.length===0&&
    [...lc[0].childNodes].every(n=>n.nodeType===3)&&
    [...lc[0].attributes].every(a=>["class","id","style"].includes(a.name))&&
    EMPTY.test(clean(lc[0].innerText))&&shown(lc[0],true)?lc[0]:null;
 if(lc.length===0||placeholder){
   empty=emptyState(placeholder);
   if(!empty)return null;
 } else {
   const e=lc[0];
   if(!shown(e)||e.closest("ul")!==lists[0]||
      e.querySelector("ul,ol,li,[role=alert],[role=status],[aria-live],iframe,textarea,select,[contenteditable],input:not([type=checkbox])")||
      e.querySelectorAll('input[type=checkbox]').length>1)return null;
   const rowBox=e.getBoundingClientRect();
   const tree=d.createTreeWalker(e,NodeFilter.SHOW_TEXT);
   let n, visited=0, glyph=null;
   while((n=tree.nextNode())){
     if(++visited>80)return null;
     const raw=n.nodeValue;
     if(!raw||raw.length>160||!raw.includes(probe))continue;
     if(glyph||raw.trim()!==probe||!shown(n.parentElement))return null;
     const rr=d.createRange(), i=raw.indexOf(probe);
     rr.setStart(n,i);rr.setEnd(n,i+probe.length);
     const lines=rr.getClientRects();
     if(lines.length!==1)return null;
     const b=lines[0];
     if(!validBox(b)||b.width<25||b.width>435||b.height<8||b.height>65||!inside(rowBox,b)||
        ![.2,.5,.8].every(t=>hit(n.parentElement,b.left+b.width*t,b.top+b.height*.5)))return null;
     glyph=box(b);markerNode=n;
   }
   if(!glyph||!inside(initial,rowBox))return null;
   row={roi:glyph,box:box(rowBox),nativeLi:true};
 }
 // Search only for the fixed probe. Outside or duplicated visible matches
 // cannot be accepted as a card, regardless of their animation or role.
 const scan=d.createTreeWalker(body,NodeFilter.SHOW_TEXT);let n, checked=0;
 while((n=scan.nextNode())){
   if(++checked>2800)return null;
   if(n===markerNode||n.nodeValue?.length>180||!n.nodeValue?.includes(probe))continue;
   if(shown(n.parentElement,true))return null;
 }
 return {ownerKey,titleHash,probe,stamp,box:box(initial),count:row?1:0,empty,row,kind:"native-ul-li"};
}
"""


def inspect(page, probe, owner_scope):
    if not isinstance(owner_scope,dict) or probe not in PROBES:
        return None
    title, title_hash, owner = (owner_scope.get(k) for k in ("title","titleHash","ownerKey"))
    if (not isinstance(title,str) or not 2<=len(title)<=80 or not isinstance(title_hash,str)
        or not _SHA.fullmatch(title_hash) or hashlib.sha256(title.encode("utf8")).hexdigest()!=title_hash
        or not isinstance(owner,str) or not _PATH.fullmatch(owner)):
        return None
    return page.evaluate(OBSERVE_JS,dict(ownerKey=owner,title=title,probe=probe,titleHash=title_hash))


def _observation(x, owner, title_hash, probe):
    if (not isinstance(x,dict) or x.get("ownerKey")!=owner or x.get("titleHash")!=title_hash
        or x.get("probe")!=probe or x.get("kind")!="native-ul-li" or not isinstance(x.get("stamp"),str)
        or not _STAMP.fullmatch(x["stamp"]) or not (ownerbox:=_box(x.get("box"))) or ownerbox[2]<65 or ownerbox[3]<35
        or type(x.get("count")) is not int or x["count"] not in (0,1)):
        return None
    row=x.get("row")
    if x["count"]==0:
        if row is not None or not (r:=_box(x.get("empty"))) or not _contains(ownerbox,r):return None
    elif (x.get("empty") is not None or not isinstance(row,dict) or row.get("nativeLi") is not True
          or not (rowbox:=_box(row.get("box"))) or not _contains(ownerbox,rowbox)
          or not (r:=_box(row.get("roi"))) or not 25<=r[2]<=435 or not 8<=r[3]<=65 or not _contains(rowbox,r)):
        return None
    return (x["count"],x["stamp"],ownerbox,r)


def _same_owner_box(a,b):
    # A native row can give an otherwise unchanged local workspace new height.
    return max(abs(x-y) for x,y in zip(a[:3],b[:3]))<=3 and abs(a[3]-b[3])<=min(155., max(a[3],b[3])*.35)


def _sig(owner, title_hash, probe, count):
    return hashlib.sha256(json.dumps([SCOPE,owner,title_hash,probe,count],ensure_ascii=True,
                                      separators=(",",":")).encode("ascii")).hexdigest()


def state_at(observed, surface):
    if not isinstance(surface,dict) or surface.get("scope")!=SCOPE or surface.get("kind")!=KIND:
        return None
    owner, h, probe = (surface.get(k) for k in ("ownerKey","titleHash","value"))
    if not isinstance(owner,str) or not _PATH.fullmatch(owner) or not isinstance(h,str) or not _SHA.fullmatch(h) or probe not in PROBES:
        return None
    q=_observation(observed,owner,h,probe)
    return _sig(owner,h,probe,q[0]) if q else None


def verify(negative, one, two, expected):
    """Require stable originals in one scene and two separately reopened copies."""
    try:
        if not isinstance(expected,dict):return None,0
        owner,h,probe=(expected.get(k) for k in ("ownerKey","titleHash","probe"))
        if (not isinstance(owner,str) or not _PATH.fullmatch(owner) or not isinstance(h,str)
            or not _SHA.fullmatch(h) or probe not in PROBES):return None,0
        controls=expected.get("controlBoxes",[])
        if not isinstance(controls,(tuple,list)) or len(controls)>8 or any(_box(b) is None for b in controls):return None,0
        groups=[]; images=[]; reopens=[]
        for i,run in enumerate((negative,one,two)):
            if not isinstance(run,dict):return None,0
            obs=run.get("recordObservations")
            frames=_frames(run)
            if not isinstance(obs,(tuple,list)) or len(obs)!=3 or not frames:return None,0
            z=[_observation(q,owner,h,probe) for q in obs]
            if (not all(z) or [q[0] for q in z]!=([0,1,1] if i else [0,0,0])
                or any(q[1]!=z[0][1] or not _same_owner_box(q[2],z[0][2]) for q in z)):return None,0
            if i:
                answer=_observation(run.get("recordRetained"),owner,h,probe)
                if not answer or answer[0]!=1:return None,0
                reopens.append(answer[1])
            groups.append(z)
            images.append([_open_jpeg(fr) for fr in frames])
        if len({z[0][1] for z in groups}|set(reopens))!=5:return None,0
        base=groups[0][0]; target=groups[1][2]
        if any(not _same_owner_box(x[2],base[2]) for z in groups for x in z):return None,0
        if any(not _near(x[3],base[3],4.) for x in groups[0]+[groups[1][0],groups[2][0]]):return None,0
        if any(not _near(x[3],target[3],2.) for z in groups[1:] for x in z[1:]):return None,0
        area=target[3]
        if any(_overlap(area,_box(b)) for b in controls):return None,0
        patches=[_text_patch(z[j],area) for z in images[1:] for j in (1,2)]
        if not _same_image_set(patches,min_ink=54):return None,0
        pixels=_joint(images,area)
        if pixels<45:return None,pixels
        roi=_norm(area)
        surface=dict(kind=KIND,key="nested:"+owner+":"+h[:18],ownerKey=owner,titleHash=h,scope=SCOPE,value=probe,
                     beforeSig=_sig(owner,h,probe,0),afterSig=_sig(owner,h,probe,1),beforeCount=0,afterCount=1,
                     literalText=True,resultROI=roi,nativeExactTitle=True,persistedAfterIndependentReopens=True,
                     separateReopenWitnesses=2,negativeNoCommit=True,independentReplays=2,syntheticTitle=True,
                     nativeSingleListItem=True)
        return dict(ok=True,kind=KIND,matched=[probe],visibleResult=probe,region=roi,effect=roi,targetROI=roi,resultROI=roi,
                pixels=pixels,resultIsLiteralText=True,surface=surface,independentReplays=2,negativeExcluded=True),pixels
    except (ValueError,TypeError,KeyError,ArithmeticError,OSError):
        return None,0
