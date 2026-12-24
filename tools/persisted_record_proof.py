"""Native title and reopen proof for a scoped, created anonymous local record."""
from __future__ import annotations

import hashlib
import json
import re

from backend.cinema.surface_proof import _box, _contains, _frames, _near, _norm, _open_jpeg
from tools.inventory_native_proof import _joint, _overlap, _same_image_set, _text_patch

KIND = "native-persisted-record"
SCOPE = "same-local-owner-record-reopened/v1"
PROBES = frozenset({"Draft launch checklist", "Pack color swatches"})
_PATH = re.compile(r"(?:0|[1-9][0-9]{0,3})(?:/(?:0|[1-9][0-9]{0,3})){0,14}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_STAMP = re.compile(r"[0-9]{9,16}(?:\.[0-9]{1,6})?\Z")
_ROW = re.compile(r"(?:li|article|tr|div|section|role-listitem|role-row|role-article):[a-z0-9|:.-]{0,64}\Z")

OBSERVE_JS = r"""
async (args) => {
 const ownerKey=args?.ownerKey, probe=args?.probe;
 if (!/^(?:0|[1-9][0-9]{0,3})(?:\/(?:0|[1-9][0-9]{0,3})){0,14}$/.test(ownerKey||"") ||
     !["Draft launch checklist","Pack color swatches"].includes(probe)) return null;
 const d=document, body=d.body;
 const NO="dialog,[role=dialog],[role=alert],[role=status],[aria-live]:not([aria-live=off]),[aria-modal=true],form,"+
   "input,button,textarea,select,option,a[href],[role=button],[contenteditable]:not([contenteditable=false]),[hidden],[aria-hidden=true],[inert],template,iframe,object,embed";
 const risk=/\b(?:account|sign[- ]?in|log[- ]?in|password|token|credentials?|payment|billing|medical|diagnosis|contacts?|permissions?)\b/i;
 const t=s=>String(s||"").trim().replace(/\s+/g," ");
 const pts=b=>[b.left,b.top,b.right,b.bottom].every(Number.isFinite) && b.left>=0 && b.top>=0 && b.right<=innerWidth+.1 && b.bottom<=innerHeight+.1;
 const valid=e=>e && !e.closest(NO);
 function visible(e, hit=true) {
   if (!valid(e)) return false;
   const r=e.getBoundingClientRect();
   if (!pts(r)||r.width<4||r.height<4) return false;
   for (let a=e;a&&a!==body;a=a.parentElement) {
     const s=getComputedStyle(a);
     if (s.display==="none"||s.visibility!=="visible"||Number(s.opacity)<.2||s.contentVisibility==="hidden") return false;
   }
   if (!hit) return true;
   const b=d.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
   return !!b && (b===e||e.contains(b));
 }
 const rect=b=>[b.left,b.top,b.width,b.height].map(n=>Math.round(n*1000)/1000);
 const at=key=>key.split("/").reduce((e,i)=>e?.children[Number(i)],body);
 const path=e=>{
   const indices=[];
   for (let p=e;p&&p!==body;p=p.parentElement){
     if (!p.parentElement||indices.length===15) return null;
     const i=Array.prototype.indexOf.call(p.parentElement.children,p);
     if (i<0||i>9999) return null;
     indices.unshift(i);
   }
   return indices.join("/");
 };
 const owner=at(ownerKey);
 if (!owner || owner===body || !owner.matches("section,article,div,aside,[role=region],[role=group]") || !visible(owner,false)) return null;
 const heads=[...owner.querySelectorAll("h1,h2,h3,h4,h5,h6,[role=heading]")];
 if (heads.length>80) return null;
 const head=heads.find(e=>visible(e));
 if (!head||head.closest("ul,ol,[role=list],table,[role=grid]")) return null;
 const title=t(head.innerText);
 if (title.length<2||title.length>70||risk.test(title)||title.includes(probe)) return null;
 const ownerRect=owner.getBoundingClientRect(), headRect=head.getBoundingClientRect();
 if (headRect.top<ownerRect.top||headRect.bottom>ownerRect.bottom||headRect.top-ownerRect.top>Math.min(100,ownerRect.height*.33)) return null;
 if (typeof crypto?.subtle?.digest!=="function"||typeof TextEncoder!=="function") return null;
 const headingHash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(title))))
    .map(x=>x.toString(16).padStart(2,"0")).join("");
 if (t(head.innerText)!==title||at(ownerKey)!==owner) return null;
 const candidates=owner.querySelectorAll("ul,ol,tbody,div,section,[role=list],[role=rowgroup]");
 if (candidates.length>160) return null;
 function rowKind(e) {
    const tag=e.tagName.toLowerCase(), role=e.getAttribute("role");
    if (["listitem","row","article"].includes(role)) return "role-"+role;
    if (["li","tr","article"].includes(tag)) return tag;
    if (["div","section"].includes(tag)&&e.getAttribute("draggable")==="true") return tag;
    return null;
 }
 function inventory(c) {
    // Prefer a native list or row group. A custom list needs existing
    // homogeneous individual article/draggable cards as a structural witness.
    const sem=c.matches("ul,ol,tbody,[role=list],[role=rowgroup]");
    if (!sem&&!c.matches("div,section")) return null;
    if (!visible(c,false)||c.contains(head)||head.contains(c)||c.getBoundingClientRect().top<headRect.bottom-1) return null;
    const raw=[...c.children];
    if (raw.length>32||!raw.length&&!sem) return null;
    if (raw.some(e=>!visible(e,false))) return null;
    const kinds=raw.map(rowKind);
    if (kinds.some(x=>!x||x!==kinds[0])) return null;
    if (raw.some(e=>e.querySelector("form,input,textarea,select,iframe,embed,object,[aria-modal=true],[role=dialog],[contenteditable]:not([contenteditable=false])"))) return null;
    if (!sem&&raw.some(e=>e.querySelector("[draggable=true],ul,ol,[role=list],article"))) return null;
    return [c,raw,kinds];
 }
 const found=Array.from(candidates,inventory).filter(Boolean);
 if (found.length!==1) return null;
 const [content,rows,kinds]=found[0], contentKey=path(content);
 if (!contentKey||!contentKey.startsWith(ownerKey+"/")) return null;
 const structure=[];
 let target=null;
 for (const [slot,row] of rows.entries()){
   const children=[...row.children];
   if (children.length>24) return null;
   // Element tags only, never existing card titles or input values.
   structure.push(kinds[slot]+":"+children.map(x=>x.tagName.toLowerCase()).filter(x=>/^[a-z0-9-]{1,12}$/.test(x)).join("|").slice(0,64));
   const w=d.createTreeWalker(row,NodeFilter.SHOW_TEXT);
   let n,k=0;
   while ((n=w.nextNode())) {
     if (++k>80) return null;
     const raw=n.nodeValue;
     if (!raw||raw.length>160||!raw.includes(probe)) continue;
     if (raw.trim()!==probe||!valid(n.parentElement)||!visible(n.parentElement,false)||target) return null;
     const rng=d.createRange(); const start=raw.indexOf(probe);
     rng.setStart(n,start);rng.setEnd(n,start+probe.length);
     const lines=rng.getClientRects();
     if (lines.length!==1) return null;
     const g=lines[0],rr=row.getBoundingClientRect();
     if (!pts(g)||g.width<25||g.width>400||g.height<8||g.height>65||
         g.left<rr.left-.5||g.right>rr.right+.5||g.top<rr.top-.5||g.bottom>rr.bottom+.5) return null;
     for (const a of [.2,.5,.8]) {
       const hit=d.elementFromPoint(g.left+g.width*a,g.top+g.height*.5);
       if (!hit||!n.parentElement.contains(hit)||!valid(hit)) return null;
     }
     target={slot,roi:rect(g)};
   }
 }
 // Scan only for the two synthetic markers, not for other record text.
 const global=d.createTreeWalker(body,NodeFilter.SHOW_TEXT);
 let v,checked=0,foundMarker=0;
 while ((v=global.nextNode())) {
   if (++checked>2800) return null;
   const raw=v.nodeValue;
   if (!raw||raw.length>160||!raw.includes(probe)||!visible(v.parentElement,false)) continue;
   // Any other visible synthetic occurrence makes the outcome ambiguous,
   // including a neighboring column or a toast outside the retained owner.
   if (!owner.contains(v.parentElement)) return null;
   if (++foundMarker>1) return null;
 }
 if (foundMarker!==(target?1:0)) return null;
 const stamp=String(performance.timeOrigin);
 if (!/^[0-9]{9,16}(?:\.[0-9]{1,6})?$/.test(stamp)) return null;
 return {ownerKey, probe, headingHash, contentKey, structure, count:rows.length, target, stamp, box:rect(ownerRect)};
}
"""


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii")).hexdigest()


def _as_record(value, owner, probe):
    if not isinstance(value, dict) or value.get("ownerKey") != owner or value.get("probe") != probe:
        return None
    h, key, layout, count, target, stamp, b = (value.get(k) for k in
        ("headingHash", "contentKey", "structure", "count", "target", "stamp", "box"))
    if (not isinstance(h, str) or not _SHA.fullmatch(h) or not isinstance(key, str) or not _PATH.fullmatch(key)
            or not key.startswith(owner+"/") or not isinstance(layout, list) or type(count) is not int
            or not 0 <= count <= 32 or len(layout) != count or not all(isinstance(x, str) and _ROW.fullmatch(x) for x in layout)
            or not isinstance(stamp, str) or not _STAMP.fullmatch(stamp) or not (box := _box(b)) or box[2]<60 or box[3]<35):
        return None
    glyph = None
    if target is not None:
        if not isinstance(target, dict) or set(target) != {"slot", "roi"}:
            return None
        slot, roi = target["slot"], _box(target["roi"])
        if type(slot) is not int or not 0 <= slot < count or not roi or not 25<=roi[2]<=400 or not 8<=roi[3]<=65:
            return None
        if not _contains(box, roi):
            return None
        glyph = (slot, roi)
    return (h,key,tuple(layout),glyph,stamp,box)


def _same_owner(a,b):
    return a[:2]==b[:2] and _near(a[5], b[5], 3.)


def _same_state(a,b):
    return (_same_owner(a,b) and a[2]==b[2] and bool(a[3])==bool(b[3])
            and (not a[3] or a[3][0]==b[3][0] and _near(a[3][1],b[3][1],2.)))


def _state(row, probe):
    return _digest([SCOPE,row[0],row[1],row[2], None if row[3] is None else [row[3][0],probe]])


def state_at(value, proof):
    """Return the same state signature for an independently observed owner."""
    if not isinstance(proof,dict) or proof.get("scope")!=SCOPE or proof.get("value") not in PROBES:
        return None
    owner=proof.get("ownerKey")
    if not isinstance(owner,str) or not _PATH.fullmatch(owner):return None
    got=_as_record(value, owner, proof["value"])
    if not got or got[:2]!=(proof.get("headingHash"),proof.get("contentKey")):return None
    return _state(got, proof["value"])


def verify(negative, positive1, positive2, expected):
    """Matched cancel control, two independent native additions, two fresh reopens."""
    try:
        if not isinstance(expected, dict):return None,0
        owner,probe=expected.get("ownerKey"),expected.get("probe")
        if not isinstance(owner,str) or not _PATH.fullmatch(owner) or probe not in PROBES:
            return None,0
        controls=expected.get("controlBoxes",[])
        if not isinstance(controls,(list,tuple)) or len(controls)>8 or any(_box(x) is None for x in controls):
            return None,0
        runs=(negative,positive1,positive2)
        states=[]; frames=[]; retained=[]
        for i,run in enumerate(runs):
            if not isinstance(run,dict):return None,0
            obs=run.get("recordObservations")
            im=_frames(run)
            if not isinstance(obs,(list,tuple)) or len(obs)!=3 or not im:return None,0
            sequence=[_as_record(q,owner,probe) for q in obs]
            if any(q is None for q in sequence):return None,0
            if not all(_same_owner(sequence[0],x) and x[4]==sequence[0][4] for x in sequence):return None,0
            states.append(sequence)
            frames.append([_open_jpeg(v) for v in im])
            if i:
                q=_as_record(run.get("recordRetained"),owner,probe)
                if not q or not _same_state(q,sequence[-1]):return None,0
                retained.append(q)
        if len({str(r[0][4]) for r in states}|{str(q[4]) for q in retained})!=5:return None,0
        before=states[0][0]
        if before[3] or not all(_same_state(before,q) for q in [*states[0],states[1][0],states[2][0]]):
            return None,0
        end=states[1][-1]
        if not end[3] or not all(_same_state(end,q) for q in states[1][1:]+states[2][1:]):
            return None,0
        slot,area=end[3]
        if len(end[2])!=len(before[2])+1 or before[2]!=end[2][:slot]+end[2][slot+1:]:
            return None,0
        if any(_overlap(area,_box(x)) for x in controls):
            return None,0
        if not _same_image_set([_text_patch(group[j],area) for group in frames[1:] for j in (1,2)], min_ink=54):
            return None,0
        pixels=_joint(frames,area)
        if pixels<45:return None,pixels
        roi=_norm(area)
        surface=dict(kind=KIND,key="persisted:"+owner+":"+end[0][:18],ownerKey=owner,headingHash=end[0],contentKey=end[1],
                     scope=SCOPE, beforeSig=_state(before,probe), afterSig=_state(end,probe), literalText=True,
                     value=probe, resultROI=roi, beforeCount=len(before[2]), afterCount=len(end[2]), appendedSlot=slot,
                     nativeExactTitle=True, persistedAfterIndependentReopens=True, separateReopenWitnesses=2,
                     negativeNoCommit=True, independentReplays=2, syntheticTitle=True)
        return dict(ok=True,kind=KIND,matched=[probe],visibleResult=probe,region=roi,effect=roi,targetROI=roi,resultROI=roi,
                    pixels=pixels,resultIsLiteralText=True,surface=surface,independentReplays=2,negativeExcluded=True),pixels
    except (ValueError,TypeError,KeyError,ZeroDivisionError,ArithmeticError,OSError):
        return None,0
