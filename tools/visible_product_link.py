"""Passive, bounded same-archive app-link suggestion from a designated landing page."""
from __future__ import annotations

import re
from urllib.parse import quote

from tools.archive_route import referenced_path
from tools.preview_contract import ORIGIN, same_document

SOURCE_KINDS = frozenset({"documented-product-entry", "documented-browser-workspace"})
INTENTS = frozenset({"open-product","launch-product","start-product","try-product"})
_SAFE_REF = re.compile(r"[A-Za-z0-9._+%/~@-]{1,250}", re.ASCII)
MAX_ANCHORS = 240
OBSERVE_JS = r"""
(p)=>{
 if(location.href!==p.url||location.origin!=='https://preview.invalid'||window.top!==window||
    innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1||!document.body||document.querySelector('base'))return null;
 const hide='nav,[role=navigation],footer,[role=contentinfo],form,dialog,[role=dialog],pre,code,template,noscript,[hidden],[inert],[aria-hidden=true],[aria-disabled=true],[contenteditable]:not([contenteditable=false])';
 const nested='button,input,select,textarea,a,summary,[role=button],[role=link],[contenteditable],img[ismap]';
 const unsupported=['target','download','ping','form','formaction','formenctype','formmethod','formtarget','onclick','onmousedown','onpointerdown','onmouseup','onpointerup','onfocus','onkeydown','onmouseover','tabindex','popovertarget'];
 const english=/^(open|launch|start|try)(?: the)? (?:app(?:lication)?|editor|designer)(?: now)?$/i;
 const chinese=/^(\u6253\u5f00|\u542f\u52a8|\u5f00\u59cb\u4f7f\u7528|\u8bd5\u7528)(?:\u8be5)?(?:\u5e94\u7528|\u7f16\u8f91\u5668|\u8bbe\u8ba1\u5668)$/u;
 const map={"open":"open-product","launch":"launch-product","start":"start-product","try":"try-product",
            "\u6253\u5f00":"open-product","\u542f\u52a8":"launch-product",
            "\u5f00\u59cb\u4f7f\u7528":"start-product","\u8bd5\u7528":"try-product"};
 function intent(value){
  const s=String(value||'').trim().replace(/\s+/g,' ');
  if(!s||s.length>45)return null;
  const m=english.exec(s)||chinese.exec(s);
  return m?map[m[1].toLowerCase()]||null:null;
 }
 function visible(e){
  if(!e.isConnected||e.closest(hide))return null;
  const b=e.getBoundingClientRect();
  if(e.getClientRects().length!==1||![b.x,b.y,b.right,b.bottom].every(Number.isFinite)||
       b.x<0||b.y<0||b.right>1600||b.bottom>1000||b.width<24||b.height<12)return null;
  for(let n=e;n&&n!==document.documentElement;n=n.parentElement) {
    const s=getComputedStyle(n);
    if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.88||
       s.contentVisibility==='hidden'||s.filter!=='none'||s.transform!=='none'||s.pointerEvents==='none')return null;
    if(n!==e&&n!==document.body&&/(hidden|clip|auto|scroll)/.test(s.overflowX+' '+s.overflowY)){
      const r=n.getBoundingClientRect(),x=r.x+n.clientLeft,y=r.y+n.clientTop;
      if(b.x<x-.25||b.y<y-.25||b.right>x+n.clientWidth+.25||b.bottom>y+n.clientHeight+.25)return null;
    }
  }
  if(![.18,.50,.82].every(x=>{
    const h=document.elementFromPoint(b.x+b.width*x,b.y+b.height*.5);
    return h&&e.contains(h);
  }))return null;
  return b;
 }
 const all=document.querySelectorAll('a[href]');
 if(all.length>p.cap)return null;
 const candidates=[];
 for(const el of all){
  if(!(el instanceof HTMLAnchorElement)||!el.closest('main,[role=main]')||!visible(el))continue;
  const purpose=intent(el.innerText);
  if(!purpose)continue;
  const aria=el.getAttribute('aria-label'),role=el.getAttribute('role');
  const invalid=(aria!==null&&intent(aria)!==purpose)||el.hasAttribute('aria-labelledby')||
    (role!==null&&role!=='link')||unsupported.some(k=>el.hasAttribute(k))||el.querySelector(nested)||
    /(?:^|\s)external(?:\s|$)/i.test(el.getAttribute('rel')||'');
  const href=el.getAttribute('href');
  // Competing visible CTAs are ambiguous even if one would be rejected when
  // evaluated individually. Never silently choose a different destination.
  candidates.push(invalid||typeof href!=='string'||href.length>250?null:{href,intent:purpose});
  if(candidates.length>1)return null;
 }
 return candidates.length===1?candidates[0]:null;
}
"""


def _rows(snapshot):
    data=snapshot.entry_triage()
    if not isinstance(data,dict) or data.get("schema")!="studio/entry-triage/v1":
        return None
    rows=data.get("rows")
    if not isinstance(rows,list) or not 1<=len(rows)<=96 or not all(isinstance(r,dict) for r in rows):
        return None
    return rows


def _valid_route(entry):
    if not isinstance(entry,str) or not entry.endswith(".html"):
        return None
    try:
        url=ORIGIN+"/"+quote(entry)
    except UnicodeError:
        return None
    return url if same_document(entry,url) else None


def candidate(page,snapshot,entry):
    """Return a route suggestion, not readiness or authorization to navigate.

    The consumer also walks its ordinary static/module and browser preflight.
    This observer never clicks/loads an anchor, uses no credentials and does
    not trust browser link resolution (which a crafted base tag could change).
    """
    where=_valid_route(entry)
    try:
        if where is None or page.url!=where:
            return None
        rows=_rows(snapshot)
        if not rows:
            return None
        original=[r for r in rows if r.get("path")==entry]
        if len(original)!=1 or original[0].get("allow")!="automatic" or original[0].get("reason"):
            return None
        source_kind=original[0].get("kind")
        if (source_kind not in SOURCE_KINDS and not (entry=="index.html" and source_kind=="root-document")
            or entry not in snapshot.files):
            return None
        fact=page.evaluate(OBSERVE_JS,dict(url=where,cap=MAX_ANCHORS))
        if page.url!=where or not isinstance(fact,dict):
            return None
        raw,intent=fact.get("href"),fact.get("intent")
        if (not isinstance(raw,str) or not _SAFE_REF.fullmatch(raw) or
            raw.startswith("//") or not isinstance(intent,str) or intent not in INTENTS):
            return None
        target=referenced_path(entry,raw)
        if target==entry or not _valid_route(target) or target not in snapshot.files:
            return None
        matches=[r for r in rows if r.get("path")==target]
        if (len(matches)!=1 or matches[0].get("allow")!="automatic" or matches[0].get("reason") or
            matches[0].get("kind") in ("prototype","reference-policy-document","example-or-documentation")):
            return None
        return dict(entry=target,intent=intent)
    except (OSError,RuntimeError,ValueError,AttributeError,TypeError):
        return None
