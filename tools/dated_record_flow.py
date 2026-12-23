"""Scoped setup and read-only camera moves for native local dated records."""

import json
import re

from tools import native_local_tabs as tabs


class Rejected(RuntimeError):
    pass


_RECORD_TAB = re.compile(r"\b(?:log|ledger|journal|measurements?|readings?|records?|entries|activity|tracking)\b",re.I)


def eligible_tabs(available):
    return [r for r in available if r.get("localTabKey") and _RECORD_TAB.search(r.get("label",""))]


def enabled_scout(available):
    return len(eligible_tabs(available))==1


def scout(page, available, observe):
    """At most one passive alternate workspace. Never commit an entry here."""
    from tools.native_dated_form import candidate_rows, PROBES
    choose=eligible_tabs(available)
    if len(choose)!=1:
        return []
    row=choose[0]
    try:
        tabs.apply(page,row,row["value"])
        observe(page)
        forms=candidate_rows(page)
    except (ValueError,RuntimeError):
        return []
    if len(forms)!=1:return []
    return [[{"row":row,"op":"local_tab","value":row["value"]},
             {"row":forms[0],"op":"dated_record","value":probe}] for probe in PROBES]


def _locator(page, key):
    if isinstance(key,str) and re.fullmatch(r"id:[A-Za-z][A-Za-z0-9_.:-]{0,63}", key):
        selector="[id="+json.dumps(key[3:])+"]"
    elif isinstance(key,str) and re.fullmatch(r"dom:\d{1,3}(?:/\d{1,3}){0,8}",key):
        selector="body"+"".join(f" > :nth-child({int(i)+1})" for i in key[4:].split("/"))
    else:
        raise Rejected("native_history_identity_not_verified")
    item=page.locator(selector)
    if item.count()!=1:
        raise Rejected("native_history_identity_not_verified")
    return item


def _xy(page):
    x,y=page.evaluate("() => [scrollX,scrollY]")
    if not all(type(v) in (int,float) and 0<=v<=40000 for v in (x,y)):
        raise Rejected("native_history_scroll_out_of_bounds")
    return x,y


def _document(page):
    return page.url,page.evaluate("() => performance.timeOrigin")


def _move(page, point, document):
    if _document(page)!=document:
        raise Rejected("native_history_left_original_document")
    page.evaluate("p => window.scrollTo({left:p[0],top:p[1],behavior:'instant'})",list(point))
    page.wait_for_timeout(100)
    if _document(page)!=document:
        raise Rejected("native_history_left_original_document")


def anchor_history(page, observations, snap):
    """Observe an actual history before input, then go back to the real form."""
    from tools.native_dated_record_proof import OBSERVE_JS
    document=_document(page)
    if not re.fullmatch(r"https://preview\.invalid/(?!/)[^?#]{1,500}",document[0]):
        raise Rejected("native_history_not_in_offline_preview")
    candidates=page.evaluate(OBSERVE_JS,{"discovery":True})
    if not isinstance(candidates,list) or len(candidates)!=1:
        raise Rejected("native_history_not_unambiguous_before_commit")
    found=candidates[0]
    key=found.get("key") if isinstance(found,dict) else found
    history=_locator(page,key)
    original=_xy(page)
    history.scroll_into_view_if_needed(timeout=1800)
    page.wait_for_timeout(140)
    local=_xy(page)
    bounds=history.bounding_box(timeout=1200)
    if not bounds:raise Rejected("native_history_baseline_not_visibly_recorded")
    limit=page.evaluate("() => Math.max(0,document.scrollingElement.scrollHeight-innerHeight)")
    if type(limit) not in (int,float) or not 0<=limit<=40000:
        raise Rejected("native_history_scroll_out_of_bounds")
    # A table near the page end may reflow downward after add. Reserve actual
    # scroll travel before recording while leaving room for the newly added row.
    slack=max(0,limit-local[1])
    retreat=min(local[1],max(0,84-slack),max(0,900-bounds["y"]-bounds["height"]))
    if retreat>=2:
        _move(page,(local[0],local[1]-retreat),document)
        local=_xy(page)
        bounds=history.bounding_box(timeout=1200)
    if not bounds:raise Rejected("native_history_baseline_not_visibly_recorded")
    initial=observations(page)
    if sum(x.get("kind")=="native-dated-record" and x.get("key")==key for x in initial)!=1:
        raise Rejected("native_history_baseline_not_visibly_recorded")
    frame=snap()
    _move(page,original,document)
    return {"key":key,"surface":initial,"frame":frame,"document":document,
            "formScroll":original,"historyScroll":local,
            "historyGeometry":(bounds["x"],bounds["y"],bounds["width"])}


def view_history(page, anchor):
    _move(page,anchor["historyScroll"],anchor["document"])
    history=_locator(page,anchor["key"])
    bounds=history.bounding_box(timeout=1200)
    x,y,w=anchor["historyGeometry"]
    if (not bounds or bounds["width"]<25 or bounds["height"]<10 or
            abs(bounds["x"]-x)>4 or abs(bounds["width"]-w)>4):
        raise Rejected("native_history_not_visibly_revisited")
    delta=bounds["y"]-y
    if abs(delta)>1250:
        raise Rejected("native_history_layout_change_exceeded_camera_budget")
    if abs(delta)>1:
        # A real output may add a chart above the original table. Track the
        # exact scoped DOM target, not a guessed offset or an image composite.
        vx,vy=_xy(page)
        _move(page,(vx,max(0,vy+delta)),anchor["document"])
        bounds=history.bounding_box(timeout=1200)
    if not bounds or abs(bounds["y"]-y)>4:
        raise Rejected("native_history_camera_could_not_track_original_table")
    px,py=_xy(page)
    fx,fy=anchor["formScroll"]
    return [fx-px,fy-py]


def restore_form_view(page, anchor):
    _move(page,anchor["formScroll"],anchor["document"])
