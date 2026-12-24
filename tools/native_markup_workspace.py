"""A narrow, DOM-native blank local Markdown workspace action."""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
import time
from weakref import WeakKeyDictionary

from tools import markup_proof


OP = "workspace_markup"
_ORIGIN = "https://preview.invalid"
_I = 71000
_WAIT = 2.0
_SESSIONS = WeakKeyDictionary()
_INITIAL = frozenset({"blank", "starter"})
_KEY = markup_proof.KEY


class Rejected(ValueError):
    pass


# This expression returns fixed categories and DOM bounds, not document text or
# application internals. The handle request uses the same inspection anew and
# returns only a native element of the just-verified type.
_SCAN = r"""
(cfg) => {
 const fail=()=>null;
 if(location.origin!==cfg.origin || !document.body)return fail();
 const stamp=performance.timeOrigin;
 if(!Number.isFinite(stamp))return fail();
 const title=(document.title||"").trim().replace(/\s+/g," ");
 const productTitle=/^(?:(?:simple|minimal|basic|offline|local|plain) )?markdown (?:editor|viewer|previewer)(?: (?:and|&) preview)?$/i;
 const draftTitle=/^(?:[\u25cf*] )?(?:untitled|new document)(?:[ -][1-9][0-9]?)?\.md [\u2013\u2014|:-] (.+)$/i;
 const draft=cfg.activated===true&&draftTitle.exec(title);
 if(!productTitle.test(title)&&(!draft||!productTitle.test(draft[1])))return fail();
 const bad="form,iframe,object,embed,nav,aside,footer,[role=dialog],[role=menu],[role=menuitem],[role=tooltip],[hidden],[inert],[aria-hidden=true],pre,code,template,[contenteditable]:not([contenteditable=false])";
 const canon=(v)=>String(v||"").trim().replace(/\s+/g," ");
 const badLabel=/password|secret|token|(?:log|sign)[-_ ]?in|credential|payment|account|e[- ]?mail|user(?:name| id)/i;
 const key=(e)=>{
   if(e.id && /^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id) && document.getElementById(e.id)===e &&
     Array.from(document.querySelectorAll("[id]")).filter(x=>x.id===e.id).length===1)return "id:"+e.id;
   const parts=[];
   for(let n=e;n&&n!==document.body&&parts.length<7;n=n.parentElement){
     if(!n.parentElement)return null;
     parts.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
     if(n.parentElement===document.body)return "dom:"+parts.join("/");
   }
   return null;
 };
 const box=(e,minW=4,minH=4,fit=true)=>{
   if(!e||e.ownerDocument!==document||e.closest("[hidden],[inert],[aria-hidden=true]"))return null;
   const r=e.getBoundingClientRect();
   if(!Number.isFinite(r.x)||!Number.isFinite(r.y)||r.width<minW||r.height<minH||
      (fit&&(r.x<-.2||r.y<-.2||r.right>innerWidth+.2||r.bottom>innerHeight+.2))||
      r.bottom<1||r.right<1||r.x>innerWidth-1||r.y>innerHeight-1)return null;
   for(let n=e;n && n!==document.documentElement;n=n.parentElement){
     const s=getComputedStyle(n);
     if(s.display==="none"||s.visibility!=="visible"||Number(s.opacity)<.15 || s.pointerEvents==="none")return null;
   }
   const x=Math.max(0,r.x),y=Math.max(0,r.y);
   const w=Math.min(innerWidth,r.right)-x,h=Math.min(innerHeight,r.bottom)-y;
   if(w<minW||h<minH)return null;
   return [x,y,w,h];
 };
 const hittable=(e,b,spots=[.5])=>b&&spots.every(f=>{
   const hit=document.elementFromPoint(b[0]+b[2]*f,b[1]+b[3]*.5);
   return hit&&(hit===e||e.contains(hit));
 });
 const mains=Array.from(document.querySelectorAll("main")).filter(e=>!e.closest(bad)&&box(e,120,100,false));
 if(mains.length!==1)return fail();
 const main=mains[0], mainKey=key(main);
 if(!mainKey)return fail();
 const label=e=>canon(e.getAttribute("aria-label")||e.innerText);
 const nameMatch=(e,want)=>{
   const aria=canon(e.getAttribute("aria-label")), inner=canon(e.innerText);
   return label(e).toLowerCase()===want && (!aria||!inner||inner.toLowerCase()===want);
 };
 const plainButton=e=>e.tagName==="BUTTON"&&!e.disabled&&!e.form&&!e.closest(bad)&&
   !e.closest("a[href]")&&canon(e.getAttribute("aria-disabled")).toLowerCase()!=="true"&&
   !e.hasAttribute("aria-haspopup")&&
   ["formaction","formtarget","formmethod","formenctype","formnovalidate","command","commandfor","popovertarget"].every(a=>!e.hasAttribute(a));
 const authNodes=document.querySelectorAll("input[type=password],input[autocomplete*=password],a[href],button,[role=button],[role=dialog]");
 if(authNodes.length>3000||Array.from(authNodes).some(e=>{
   const labelText=[e.getAttribute("aria-label"),e.getAttribute("title"),(e.innerText||"").slice(0,130)].map(canon).join(" ");
   return box(e,4,4,false)&&(e.matches("input[type=password],input[autocomplete*=password]")||
     /\b(?:log[ -]?in|sign[ -]?in|sign[ -]?up|authenticate|password|create (?:an? )?account)\b/i.test(labelText));
 }))return fail();
 const initialButtons=Array.from(main.querySelectorAll("button")).filter(e=>nameMatch(e,"new document")
    &&box(e,8,8,false));
 const ta=Array.from(document.querySelectorAll("textarea")).filter(e=>box(e,4,4,false));
 const select=(role,result,e,b,k)=>{
   if(cfg.handle)return cfg.handle===role&&cfg.expect===k&&cfg.stamp===stamp&&cfg.url===location.href&&
      cfg.main===mainKey&&(!cfg.sourceState||cfg.sourceState===result.sourceState)&&
      (!cfg.preview||cfg.preview===result.previewKey)?e:null;
   return {...result,stamp,url:location.href,mainKey};
 };
 if(!ta.length){
   if(initialButtons.length!==1)return fail();
   const e=initialButtons[0], b=box(e,20,14);
   if(!plainButton(e)||e.closest("header,[role=toolbar]")||!hittable(e,b)||!key(e))return fail();
   return select("new",{phase:"welcome",newKey:key(e),newBox:b},e,b,key(e));
 }
 if(ta.length!==1)return fail();
 const e=ta[0], eb=box(e,100,46);
 if(!main.contains(e)||!hittable(e,eb,[.24,.5,.76])||e.closest(bad)||e.disabled||e.readOnly||e.form||
    e.hasAttribute("aria-readonly")&&e.getAttribute("aria-readonly")!=="false"||
    canon(e.getAttribute("aria-disabled")).toLowerCase()==="true"||
    e.getAttribute("role")&&!/^textbox$/i.test(e.getAttribute("role")))return fail();
 const editorName=[e.getAttribute("aria-label"),e.getAttribute("title"),e.placeholder,
   ...Array.from(e.labels||[]).map(l=>l.innerText)].map(canon).join(" ");
 if(!/\bmarkdown\b/i.test(editorName)||badLabel.test(editorName))return fail();
 const sk=key(e);
 if(!sk)return fail();
 const sample=Object.keys(cfg.samples).find(k=>e.value===cfg.samples[k]);
 const sourceState=(e.value===""?"blank":/^# New document(?:\r?\n){0,2}$/.test(e.value)?"starter":sample||null);
 if(!sourceState)return fail();
 const groups=Array.from(main.querySelectorAll("[role=group]")).filter(g=>!g.closest(bad)
    &&canon(g.getAttribute("aria-label")).toLowerCase()==="view mode"&&box(g,10,8,false));
 if(groups.length!==1)return fail();
 const split=Array.from(groups[0].querySelectorAll("button")).filter(e=>nameMatch(e,"split")&&box(e,8,8,false));
 if(split.length!==1)return fail();
 const bt=split[0], bb=box(bt,12,10), bk=key(bt);
 if(!plainButton(bt)||!hittable(bt,bb)||!bk)return fail();
 const pressed=bt.getAttribute("aria-pressed");
 if(pressed!=="true"&&pressed!=="false")return fail();
 if(pressed==="false"){
   return select("split",{phase:"edit",sourceKey:sk,sourceState,sourceBox:eb,splitKey:bk},bt,bb,bk);
 }
 const nonPassive="a[href],textarea,input,select,button,form,iframe,object,embed,script,[role=button],[role=link],[contenteditable]:not([contenteditable=false])";
 const hosts=main.querySelectorAll("article,section,div,[role=region]");
 if(hosts.length>1800)return fail();
 const splitAxes=Array.from(main.querySelectorAll('[role="separator"][aria-label]'))
   .filter(a=>/\beditor\b/i.test(label(a))&&/\bpreview\b/i.test(label(a))&&!badLabel.test(label(a)))
   .map(a=>({a,b:box(a,.7,.7)})).filter(z=>hittable(z.a,z.b));
 const eligible=[];
 for(const preview of hosts){
   const hint=[preview.id,preview.className,preview.getAttribute("aria-label")].map(canon).join(" ").slice(0,250).replace(/([a-z])([A-Z])/g,"$1 $2");
   const aria=canon(preview.getAttribute("aria-label"));
   const named=/(?:^|[^a-z])(?:preview|rendered(?:[-_ ]markdown)?|markdown[-_ ]body)(?:$|[^a-z])/i.test(hint);
   if(preview.closest(bad)||preview.contains(e)||preview.querySelector(nonPassive)||badLabel.test(hint))continue;
   const pb=box(preview,100,46),pk=key(preview);
   if(!pk||pk===sk||!hittable(preview,pb,[.24,.5,.76]))continue;
   const separate=eb[0]+eb[2]<=pb[0]+.2||pb[0]+pb[2]<=eb[0]+.2||eb[1]+eb[3]<=pb[1]+.2||pb[1]+pb[3]<=eb[1]+.2;
   const common=Math.max(Math.min(eb[1]+eb[3],pb[1]+pb[3])-Math.max(eb[1],pb[1]),
      Math.min(eb[0]+eb[2],pb[0]+pb[2])-Math.max(eb[0],pb[0]));
   if(!separate||common<30)continue;
   // Require two genuine sibling branches within a bounded ancestor relation.
   let cousin=preview,q=0;
   while(cousin.parentElement && !cousin.parentElement.contains(e) && q++<4)cousin=cousin.parentElement;
   let pencil=e,p=0;
   while(pencil.parentElement && pencil.parentElement!==cousin.parentElement && p++<4)pencil=pencil.parentElement;
   if(!cousin.parentElement||!main.contains(cousin.parentElement)||pencil.parentElement!==cousin.parentElement||pencil===cousin)continue;
   if(!named){
      // An explicitly labelled separator may pin an otherwise unnamed
      // passive sibling, but only with exact geometry and a proven starter
      // or subsequent fixed sample. Empty anonymous panels stay excluded.
      if(sourceState==="blank"||splitAxes.length!==1||splitAxes[0].a.parentElement!==cousin.parentElement)continue;
      const d=splitAxes[0].b, cx=d[0]+d[2]/2, cy=d[1]+d[3]/2;
      const spansY=cy>=Math.max(eb[1],pb[1])&&cy<=Math.min(eb[1]+eb[3],pb[1]+pb[3]);
      const spansX=cx>=Math.max(eb[0],pb[0])&&cx<=Math.min(eb[0]+eb[2],pb[0]+pb[2]);
      const gap=(r1,r2,pos,k)=>pos>=r1[k]+r1[k+2]-2&&pos<=r2[k]+2;
      if(!(spansY&&(gap(eb,pb,cx,0)||gap(pb,eb,cx,0))||
           spansX&&(gap(eb,pb,cy,1)||gap(pb,eb,cy,1))))continue;
   }
   if(sourceState==="starter"){
      const headers=Array.from(preview.querySelectorAll("h1")).filter(n=>!n.closest(bad)&&box(n,4,4));
      if(headers.length!==1||headers[0].children.length||canon(headers[0].textContent)!=="New document")continue;
   }else if(sourceState==="blank"&&!/^(?:markdown preview|preview|rendered markdown)$/i.test(aria))continue;
   eligible.push({preview,pk});
   if(eligible.length>15)return fail();
 }
 // Nested wrappers in one preview are not independent panes. Keep its
 // outer qualifying native branch, consistent with markup_proof.
 const roots=eligible.filter(a=>!eligible.some(b=>a!==b&&b.preview.contains(a.preview)));
 if(roots.length!==1)return fail();
 return select("source",{phase:"ready",sourceKey:sk,sourceState,sourceBox:eb,
       previewKey:roots[0].pk,splitKey:bk},e,eb,sk);
}
"""


@dataclass(slots=True)
class _Session:
    main: str
    url: str
    stamp: float
    source: str | None = None
    preview: str | None = None
    last: str | None = None


def _key(value):
    return isinstance(value, str) and bool(_KEY.fullmatch(value))


def _box(value):
    return (isinstance(value, list) and len(value) == 4 and
            all(type(x) in (int, float) and math.isfinite(x) for x in value) and
            0 <= value[0] <= 3000 and 0 <= value[1] <= 3000 and
            4 <= value[2] <= 4096 and 4 <= value[3] <= 4096)


def _normalize(data):
    if not isinstance(data, dict):
        return None
    url, stamp, main = (data.get(k) for k in ("url", "stamp", "mainKey"))
    if (not isinstance(url, str) or len(url) > 1600 or
            not (url.startswith(_ORIGIN + "/") or url == _ORIGIN) or
            type(stamp) not in (int, float) or not math.isfinite(stamp) or stamp <= 0 or
            not _key(main)):
        return None
    phase = data.get("phase")
    if phase == "welcome":
        return data if _key(data.get("newKey")) and _box(data.get("newBox")) else None
    if (phase not in ("edit", "ready") or not _key(data.get("sourceKey")) or
        not _key(data.get("splitKey")) or not _box(data.get("sourceBox")) or
        not isinstance(data.get("sourceState"), str) or
        (data["sourceState"] not in _INITIAL and data["sourceState"] not in markup_proof.SAMPLES)):
        return None
    if phase == "ready" and (not _key(data.get("previewKey")) or data["previewKey"] == data["sourceKey"]):
        return None
    return data


def _cfg(**extra):
    return {"origin": _ORIGIN, "samples": markup_proof.SAMPLES, **extra}


def _scan(page):
    return _normalize(page.evaluate(_SCAN, _cfg(activated=page in _SESSIONS)))


def _matches(session, data):
    return bool(data and session.main == data["mainKey"] and session.stamp == data["stamp"]
                and session.url == data["url"])


def _working(session, data):
    return bool(_matches(session, data) and data["phase"] == "ready" and
                session.source == data["sourceKey"] and session.preview == data["previewKey"] and
                session.last == data["sourceState"])


def _workspace(main):
    return "workspace:" + main


def _valid_row(row, main):
    return (isinstance(row, dict) and row.get("i") == _I and
            row.get("tag") == row.get("type") == "native-markup-workspace" and
            row.get("workspaceKey") == row.get("id") == _workspace(main))


def candidate_rows(page):
    data = _scan(page)
    if not data:
        return []
    state = _SESSIONS.get(page)
    if not (data["phase"] == "welcome" and state is None or state and _working(state, data)):
        return []
    ident = _workspace(data["mainKey"])
    return [{"i": _I, "tag": "native-markup-workspace", "type": "native-markup-workspace",
             "id": ident, "workspaceKey": ident, "label": "Local Markdown workspace",
             "box": data["newBox"] if data["phase"] == "welcome" else data["sourceBox"]}]


def _handle(page, state, role, fingerprint, expected_source):
    found = page.evaluate_handle(_SCAN, _cfg(handle=role, expect=fingerprint, activated=role!="new",
                                           stamp=state.stamp, url=state.url,
                                           main=state.main, sourceState=expected_source, preview=state.preview))
    element = found.as_element()
    if element is None:
        found.dispose()
        raise Rejected("workspace_target_changed")
    return element


def _use(page, state, role, fingerprint, method, *args, expected_source=None):
    el = _handle(page, state, role, fingerprint, expected_source)
    try:
        getattr(el, method)(*args, timeout=900)
    finally:
        el.dispose()


def _wait(page, session, phases):
    deadline = time.monotonic() + _WAIT
    while time.monotonic() < deadline:
        sample = _scan(page)
        if sample:
            if not _matches(session, sample):
                raise Rejected("workspace_document_changed")
            if sample["phase"] in phases:
                return sample
        page.wait_for_timeout(42)
    raise Rejected("workspace_setup_unconfirmed")


def _result(session):
    return {"sourceKey": session.source, "previewKey": session.preview, "stamp": session.stamp}


def binding(page):
    state = _SESSIONS.get(page)
    return _result(state) if state and _working(state, _scan(page)) else None


def prepare(page, row):
    data = _scan(page)
    if not data or not _valid_row(row, data["mainKey"]):
        raise Rejected("workspace_candidate_changed")
    state = _SESSIONS.get(page)
    if state is not None:
        if _working(state, data):
            return _result(state)
        raise Rejected("workspace_setup_already_attempted")
    if data["phase"] != "welcome":
        raise Rejected("workspace_no_blank_setup")
    state = _Session(data["mainKey"], data["url"], data["stamp"])
    # Never click New a second time in this Page, including a failed setup.
    _SESSIONS[page] = state
    _use(page, state, "new", data["newKey"], "click")
    edit = _wait(page, state, {"edit", "ready"})
    if edit["sourceState"] not in _INITIAL:
        raise Rejected("workspace_source_not_initial")
    if edit["phase"] == "edit":
        _use(page, state, "split", edit["splitKey"], "click", expected_source=edit["sourceState"])
    ready = _wait(page, state, {"ready"})
    if (ready["sourceState"] != edit["sourceState"] or ready["sourceKey"] != edit["sourceKey"]):
        raise Rejected("workspace_source_changed_during_setup")
    state.source = ready["sourceKey"]
    state.preview = ready["previewKey"]
    state.last = ready["sourceState"]
    return _result(state)


def hover(page, row, key):
    """Run identical setup and pointer movement, without changing source value."""
    if not isinstance(key, str) or key not in markup_proof.SAMPLES:
        raise Rejected("unsupported_markup_sample")
    prepare(page, row)
    state = _SESSIONS[page]
    _use(page, state, "source", state.source, "hover", expected_source=state.last)
    if not _working(state, _scan(page)):
        raise Rejected("workspace_hover_changed")


def apply(page, row, key):
    """Fill only an existing fixed synthetic sample into the bound textarea."""
    if not isinstance(key, str) or key not in markup_proof.SAMPLES:
        raise Rejected("unsupported_markup_sample")
    prepare(page, row)
    state = _SESSIONS[page]
    if state.last == key:
        raise Rejected("workspace_repeated_sample")
    _use(page, state, "source", state.source, "fill", markup_proof.SAMPLES[key], expected_source=state.last)
    data = _wait(page, state, {"ready"})
    if (data["sourceKey"] != state.source or data["previewKey"] != state.preview or data["sourceState"] != key):
        raise Rejected("workspace_fill_unconfirmed")
    state.last = key
