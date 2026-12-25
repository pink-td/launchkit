"""One same-document anonymous local record operation; no click authorization from project text."""
from __future__ import annotations

import math
import re
import time

OP="record_create"
PROBE="Draft launch checklist"
_PATH=re.compile(r"(?:0|[1-9][0-9]{0,3})(?:/(?:0|[1-9][0-9]{0,3})){0,13}\Z")
_PATH_HANDLE=r"""(key) => {
  const tokens=typeof key==='string'?key.split('/'):[], root=document.body;
  if(!root || !tokens.length || tokens.length>14)return null;
  let el=root;
  for(const value of tokens){
    if(!/^(?:0|[1-9][0-9]{0,3})$/.test(value) || !el.children[+value])return null;
    el=el.children[+value];
  }
  return el?.isConnected && el.ownerDocument===document?el:null;
}"""
_KEYMAP={"recordOpenerKey":"openerKey","recordOwnerKey":"ownerKey"}


class Rejected(ValueError):
    pass


def _identity(row):
    return (tuple(row.get(k) for k in _KEYMAP)
            if isinstance(row,dict) and all(isinstance(row.get(k),str) and _PATH.fullmatch(row[k]) for k in _KEYMAP)
            else None)


def _get_openers(page,selector):
    from tools.modal_record_scene import OPENERS_JS
    q=page.locator(selector).evaluate_all(OPENERS_JS, {})
    if not isinstance(q,list) or len(q)>6:return []
    return [r for r in q if isinstance(r,dict) and r.get("baselineClear") is True and
            type(r.get("openerIndex")) is int and 0<=r["openerIndex"]<140 and
            all(isinstance(r.get(k),str) and _PATH.fullmatch(r[k]) for k in _KEYMAP.values())]


def record_state(page,row,probe=PROBE):
    from tools.persisted_record_proof import OBSERVE_JS
    ids=_identity(row)
    if not ids or probe!=PROBE:return None
    v=page.evaluate(OBSERVE_JS,{"ownerKey":ids[1],"probe":probe})
    if (not isinstance(v,dict) or v.get("ownerKey")!=ids[1] or
            type(v.get("count")) is not int or not 0<=v["count"]<=40 or
            not isinstance(v.get("stamp"),str) or not re.fullmatch(r"[0-9]{9,16}(?:\.[0-9]{1,6})?",v["stamp"])):
        return None
    return v


def discover(page,selector,rows):
    """No exploration click at this stage; plan only if the untouched record surface is observable."""
    if not isinstance(rows,list) or len(rows)>180:return []
    openers=_get_openers(page,selector)
    if len(openers)!=1:return []
    o=openers[0]
    choices=[r for r in rows if r.get("i")==o["openerIndex"] and r.get("tag")=="button" and
             not r.get("form") and r.get("label")]
    if len(choices)!=1:return []
    row={**choices[0],**{dst:o[src] for dst,src in _KEYMAP.items()}}
    before=record_state(page,row)
    if not before or before.get("target") is not None:return []
    return [[{"row":row,"op":OP,"value":PROBE}]]


def restore(page,selector,row,expected):
    ids=_identity(expected)
    if not ids or row.get("tag")!="button" or row.get("form"):
        raise Rejected("local_record_opener_unverified")
    q=[o for o in _get_openers(page,selector)
       if tuple(o[s] for s in _KEYMAP.values())==ids and o["openerIndex"]==row.get("i")]
    if len(q)!=1:raise Rejected("local_record_opener_identity_changed")
    return dict(row,**dict(zip(_KEYMAP,ids))),q[0]


def _overlay(page,selector,opened):
    from tools.modal_record_scene import OVERLAY_JS
    q=page.locator(selector).evaluate_all(OVERLAY_JS,opened)
    keys=("modalKey","titleKey","fieldKey","commitKey","cancelKey")
    if (not isinstance(q,dict) or q.get("ownerKey")!=opened["ownerKey"] or
            q.get("openerKey")!=opened["openerKey"] or q.get("stamp")!=opened["stamp"] or
            q.get("witness") not in ("native-dialog","aria-dialog","fixed-backdrop") or
            any(not isinstance(q.get(k),str) or not _PATH.fullmatch(q[k]) for k in keys) or
            len({q[k] for k in keys})!=len(keys)):
        raise Rejected("unique_local_creation_overlay_not_verified")
    return q


def _handle(page,key,*,tag=None):
    if not isinstance(key,str) or not _PATH.fullmatch(key):raise Rejected("local_record_invalid_control_identity")
    e=page.evaluate_handle(_PATH_HANDLE,key).as_element()
    if e is None:raise Rejected("local_record_original_control_missing")
    spec=e.evaluate("""(e) => [e.tagName.toLowerCase(), e.type||'', !!e.form,
        !!(e.disabled || e.readOnly || e.getAttribute('aria-disabled')==='true'),
        !!e.closest('a[href],[inert],[hidden],[aria-hidden=true]'),
        ['formaction','formtarget','formmethod','formenctype','formnovalidate','command','commandfor','popovertarget'].some(a=>e.hasAttribute(a))]""")
    kind,type_,form,disabled,hidden,prompts=spec
    if (tag is not None and kind!=tag or disabled or hidden or prompts or
            tag=="input" and type_!="text"):
        raise Rejected("local_record_action_not_a_permitted_live_control")
    # This first contour is for ordinary local button handlers, not native form
    # transport. Owned form/dialog widgets still use the dedicated safe adapters.
    if form:raise Rejected("local_record_native_form_requires_existing_adapter")
    box=e.bounding_box()
    if box is None:raise Rejected("local_record_original_control_bounds_missing")
    x,y,w,h=(float(box[v]) for v in ("x","y","width","height"))
    if (not all(math.isfinite(v) for v in (x,y,w,h)) or
            not (0<=x<x+w<=1600.25 and 0<=y<y+h<=1000.25 and min(w,h)>=10)):
        raise Rejected("local_record_original_control_not_visible")
    return e,[x,y,w,h]


def perform(page,selector,row,probe,*,negative,strict_observed):
    """Reverify isolated setup literally. No clicks/typing on a missing result surface."""
    if (probe!=PROBE or type(negative) is not bool or not callable(strict_observed) or
            not isinstance(page.url,str) or not page.url.startswith("https://preview.invalid/")):
        raise Rejected("local_record_unapproved_value_or_origin")
    current,opening=restore(page,selector,row,row)
    before=record_state(page,current,probe)
    if not before or before.get("target") is not None:raise Rejected("local_record_before_surface_unverified")
    e,open_box=_handle(page,opening["openerKey"],tag="button")
    original=page.url
    open_at=time.monotonic();e.click(timeout=2000)
    page.wait_for_timeout(235)
    strict_observed(page)
    modal=_overlay(page,selector,opening)
    if page.url!=original or modal.get("fieldEmpty") is not True:
        raise Rejected("local_record_dialog_not_fresh_or_empty")
    field,fill_box=_handle(page,modal["fieldKey"],tag="input")
    if not field.evaluate("(e) => e.value===''"):
        raise Rejected("local_record_title_is_not_empty")
    fill_at=time.monotonic();field.fill(PROBE,timeout=2000)
    page.wait_for_timeout(160)
    strict_observed(page)
    live=_overlay(page,selector,opening)
    if (any(live.get(k)!=modal.get(k) for k in ("modalKey","titleKey","fieldKey","commitKey","cancelKey","witness","ignoredChoiceDefaults")) or
            live.get("commitEnabled") is not True or
            not field.evaluate("(e, sample) => e.isConnected && e.value===sample",PROBE)):
        raise Rejected("local_record_dialog_ownership_changed_before_commit")
    target,commit_box=_handle(page,live["commitKey"],tag="button")
    at=time.monotonic()
    if negative:
        target.hover(timeout=1500)
        page.wait_for_timeout(100)
        again=_overlay(page,selector,opening)
        if any(again.get(k)!=live.get(k) for k in ("modalKey","titleKey","commitKey","cancelKey","ignoredChoiceDefaults")):
            raise Rejected("local_record_control_changed_modal")
        cancel,_=_handle(page,again["cancelKey"],tag="button")
        cancel.click(timeout=1500)
    else:
        target.click(timeout=1500)
    page.wait_for_timeout(250)
    strict_observed(page)
    if page.url!=original:
        raise Rejected("local_record_action_changed_document")
    focus=[o for o in _get_openers(page,selector) if o["openerKey"]==opening["openerKey"]
           and o["ownerKey"]==opening["ownerKey"] and o["stamp"]==opening["stamp"]]
    if len(focus)!=1:raise Rejected("local_record_overlay_not_closed_on_original_workspace")
    return dict(before=before,at=at,box=commit_box,control=negative,
                setup=[dict(op="click",label="Open new record",probe="",at=open_at,box=open_box),
                       dict(op="fill",label="Enter the anonymous record title",probe=PROBE,at=fill_at,box=fill_box)],
                openerKey=opening["openerKey"],ownerKey=opening["ownerKey"],witness=modal["witness"],
                controlBoxes=[open_box,fill_box,commit_box])


def retained(page,row,first):
    """Only a controlled reload of original routed content. No external route is opened."""
    if not isinstance(first,dict):return None
    before=first.get("before")
    if not isinstance(before,dict):return None
    url=page.url
    if not isinstance(url,str) or not url.startswith("https://preview.invalid/"):return None
    try:
        page._studio_check_retained_state()
        again=record_state(page,row)
    except (AttributeError,ValueError):return None
    return again if page.url==url and again and again.get("stamp")!=before.get("stamp") else None

