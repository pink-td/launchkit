"""Prove one native directional move, never a repository-specific action script."""
from __future__ import annotations

import hashlib
import io
import json
import math
import time

from PIL import Image, ImageChops, ImageStat
from tools import native_merge_grid_rules as rules
from tools import native_merge_grid_view as view

KIND = "native-merge-grid"
SCOPE = "native-merge-grid/v1"
OP = "merge_grid_step"
SLOT = 65000
DIRECTIONS = ("ArrowLeft", "ArrowUp", "ArrowRight", "ArrowDown")
LABEL = "Move tiles with a direction key"
W, H = 1600, 1000


class GridRejected(ValueError):
    pass


# This hint is only to spend a small extra wait on a genuine board-shaped
# application when opening tiles are still animated. It cannot admit actions.
SHAPE_HINT = r"""() => {
  if (location.origin !== 'https://preview.invalid' || window.top !== window) return false;
  for (const e of Array.from(document.querySelectorAll('div,[role=grid],main,section')).slice(0,700)) {
    if (e.closest('form,nav,dialog,[inert],[hidden],[aria-hidden=true]')) continue;
    const cs = Array.from(e.children);
    const list = cs.length === 16 ? cs : cs.length === 4 && cs.every(c => c.children.length === 4)
      ? cs.flatMap(c=>Array.from(c.children)) : [];
    if (list.length !== 16) continue;
    const rr = list.map(n=>n.getBoundingClientRect());
    const b = rr[0];
    if (b.width >= 32 && b.height >= 32 && Math.abs(b.width-b.height) <= 4 &&
      rr.every(r=>Math.abs(r.width-b.width)<=3 && Math.abs(r.height-b.height)<=3 &&
        r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight) &&
      new Set(rr.map(r=>Math.round(r.x))).size === 4 &&
      new Set(rr.map(r=>Math.round(r.y))).size === 4 &&
      /(?:^|\s)(?:2|4|8|16|32|64|128|256)(?:\s|$)/.test((e.parentElement?.innerText||'').slice(0,250))) return true;
  }
  return false;
}"""


def settle_initial(page):
    """A bounded local paint wait; don't wait on other kinds of projects."""
    if view.observe(page) or not page.evaluate(SHAPE_HINT):
        return
    for _ in range(4):
        page.wait_for_timeout(140)
        if view.observe(page):
            return


def candidate_rows(page):
    s = view.observe(page)
    if not s or not (s["control"]["focused"] or s["control"]["bodyFocused"]):
        return []
    return [{"i":SLOT, "tag":KIND, "type":KIND, "id":s["key"], "label":LABEL,
             "hint":"standalone local numeric tile board", "box":s["box"], "mergeGridKey":s["key"]}]


def _box(v):
    return isinstance(v, (list, tuple)) and len(v) == 4 and all(
        type(x) in (int, float) and math.isfinite(x) for x in v
    ) and v[2] >= 6 and v[3] >= 6 and 0 <= v[0] <= W-v[2] and 0 <= v[1] <= H-v[3]


def _roi(b):
    x,y,w,h=b
    return [(x+w/2)/W, (y+h/2)/H, w/W, h/H]


def _near(a,b,cap=2.5):
    return _box(a) and _box(b) and max(abs(x-y) for x,y in zip(a,b)) <= cap


def _record(records, key):
    options = [s for s in records if isinstance(s,dict) and s.get("kind")==KIND
               and s.get("key")==key]
    if len(options)!=1:
        return None
    s=options[0]
    v,c=s.get("values"),s.get("cells")
    if (not _box(s.get("box")) or not isinstance(v,list) or len(v)!=16 or
        not all(type(x) is int and (x==0 or 2<=x<=131072 and x&(x-1)==0) for x in v) or
        not isinstance(c,list) or len(c)!=16 or not all(isinstance(q,dict) and
          type(q.get("row")) is int and q["row"]==i//4 and
          type(q.get("col")) is int and q["col"]==i%4 and q.get("value")==v[i] and
          _box(q.get("box")) and ((v[i] and _box(q.get("textBox"))) or
                                (not v[i] and q.get("textBox") is None))
          for i,q in enumerate(c))):
        return None
    return s


def _grid(v):
    return [v[i:i+4] for i in range(0,16,4)]


def _score(record):
    v=record.get("score")
    return v.get("value") if isinstance(v,dict) and type(v.get("value")) is int else None


def _state(s):
    return hashlib.sha256(json.dumps([s["key"],s["values"],_score(s)],separators=(",",":")).encode()).hexdigest()


def _claim(key,probe):
    return hashlib.sha256(json.dumps([SCOPE,key,probe],separators=(",",":")).encode()).hexdigest()


def state_at(records,surface):
    s=_record(records,surface.get("key"))
    return _state(s) if s else None


def _same_board(a,b):
    return a["key"]==b["key"] and _near(a["box"],b["box"]) and all(
        _near(x["box"],y["box"]) for x,y in zip(a["cells"],b["cells"]))


def _focused_document(page,key):
    query=view.selector(key)
    if not query:
        return False
    return page.evaluate("""q=>{
      const el=document.querySelector(q), a=document.activeElement;
      return location.origin==='https://preview.invalid' && window.top===window &&
        document.visibilityState==='visible' && document.hasFocus() &&
        !!el && !!a && !a.closest('input,textarea,select,button,a[href],form,[contenteditable],dialog,[role=dialog],[inert]') &&
        (a===document.body || a===document.documentElement || a===el || el.contains(a));
    }""",query) is True


def perform(page,row,probe,*,control):
    key=row.get("mergeGridKey")
    old=view.observe(page)
    if (probe not in DIRECTIONS or not old or old["key"]!=key or row.get("i")!=SLOT or
        row.get("tag")!=KIND or not _near(row.get("box"),old["box"])):
        raise GridRejected("native_merge_grid_identity_changed")
    old_url=page.url
    page.bring_to_front()
    x,y,w,h=old["box"]
    page.mouse.move(x+w/2,y+h/2)
    # An already keyboard-focusable local board is focused without DOM changes.
    # Document-level listeners must have the neutral body/document focus instead.
    target=page.locator(view.selector(key))
    if target.count()!=1:
        raise GridRejected("native_merge_grid_control_ambiguous")
    tab=target.get_attribute("tabindex",timeout=900)
    if tab is not None and tab in ("0","-1"):
        target.focus(timeout=900)
    if not _focused_document(page,key):
        raise GridRejected("native_merge_grid_focus_not_safe")
    ready=view.observe(page)
    if (not ready or old_url!=page.url or ready["stamp"]!=old["stamp"] or not _same_board(old,ready)
        or _state(ready)!=_state(old)):
        raise GridRejected("native_merge_grid_changed_under_focus")
    # Never count a random spawn after a blocked move. Only positives need
    # a legal move in their own start; control may start on another random grid.
    if not control and not rules.compress(_grid(ready["values"]),probe):
        raise GridRejected("native_merge_grid_direction_blocked_at_start")
    now=time.monotonic()
    if not control:
        page.keyboard.press(probe)
    page.wait_for_timeout(120)
    if old_url!=page.url or not _focused_document(page,key) or page.evaluate("performance.timeOrigin")!=old["stamp"]:
        raise GridRejected("native_merge_grid_document_changed_after_key")
    return {"key":key,"probe":probe,"control":control,"sameDocument":True,"stamp":old["stamp"],
            "pressed":not control,"beforeSig":_state(ready),"at":now}


def _decode(data):
    if not isinstance(data,bytes) or len(data)>3_000_000:
        return None
    with Image.open(io.BytesIO(data)) as src:
        if src.size!=(W,H):
            return None
        return src.convert("RGB")


def _frames(run):
    frames=run.get("frames")
    if not isinstance(frames,list) or len(frames)<3:
        return []
    return [_decode(frames[i][1]) for i in (0,-2,-1)]


def _crop(im,b,margin=0.12):
    x,y,w,h=b
    l,t,r,d=(int(x+w*margin),int(y+h*margin),math.ceil(x+w*(1-margin)),math.ceil(y+h*(1-margin)))
    return im.crop((l,t,r,d))


def _diff(a,b,box):
    x=ImageChops.difference(_crop(a,box),_crop(b,box)).convert("L")
    counts=x.histogram()
    return sum(counts[26:]),x.width*x.height


def _has_ink(img, cell):
    text = cell.get("textBox")
    if not _box(text):
        return False
    # A glyph must be painted inside the independently hit-tested DOM
    # text rectangle; reject a fake/fully blank screenshot or a flat tint.
    patch = _crop(img,text,0).convert("L")
    hist=patch.histogram()
    size=patch.width*patch.height
    if size<30:
        return False
    cuts=[]
    n=0
    for i,c in enumerate(hist):
        n+=c
        while len(cuts)<2 and n>=size*((.08,.92)[len(cuts)]):
            cuts.append(i)
    return len(cuts)==2 and cuts[1]-cuts[0]>=25 and ImageStat.Stat(patch).stddev[0]>=12


def _paint(before,early,after,frames,result):
    if not frames or any(im is None for im in frames):
        return None
    a,b,c=frames
    good=[]
    for change in result["moveChangedCells"]:
        i=4*change["row"]+change["col"]
        if before["values"][i]==after["values"][i]:
            continue
        old=before["cells"][i]
        new=after["cells"][i]
        box=old["box"]
        ab,total=_diff(a,b,box)
        ac,_=_diff(a,c,box)
        bc,_=_diff(b,c,box)
        if min(ab,ac)<max(22,.035*total) or bc>max(16,.025*total):
            continue
        if ((old["value"] and not _has_ink(a,old)) or
            (new["value"] and not (_has_ink(b,early["cells"][i]) and _has_ink(c,new)))):
            continue
        good.append(dict(row=i//4,col=i%4,roi=_roi(new["textBox"] if new["value"] else new["box"]),
                         before=old["value"],after=new["value"],changedPixels=min(ab,ac)))
    # To attribute visible motion, require a painted destination or a
    # painted number changing. A disappearance alone is not a result.
    return good if any(x["after"]>0 for x in good) else None


def _run(run,key,probe,control):
    s=run.get("surfaces")
    q=run.get("mergeGridReceipt")
    if (not isinstance(s,list) or len(s)!=3 or not isinstance(q,dict) or q.get("key")!=key or
        q.get("probe")!=probe or q.get("control") is not control or q.get("pressed") is not (not control) or
        q.get("sameDocument") is not True or not isinstance(q.get("at"),(float,int))):
        return None
    routing=run.get("intercepted") or run.get("routing") or {}
    if any(v for k,v in routing.items() if k.startswith("blocked_") or k in ("asset_error","page_error")):
        return None
    facts=[_record(x,key) for x in s]
    if not all(facts):
        return None
    old,mid,end=facts
    if (q.get("beforeSig")!=_state(old) or not all(s.get("stamp")==q.get("stamp") for s in facts) or
        not _same_board(old,mid) or not _same_board(old,end) or _state(mid)!=_state(end)):
        return None
    images=_frames(run)
    if any(im is None for im in images) or len(images)!=3:
        return None
    if control:
        if _state(old)!=_state(end):
            return None
        for cell in old["cells"]:
            k,n=_diff(images[0],images[-1],cell["box"])
            if k>max(18,.034*n):return None
        return dict(before=old,after=end)
    legal=rules.verify(_grid(old["values"]),_grid(end["values"]),probe,
                       score_before=_score(old),score_after=_score(end))
    if not legal:
        return None
    visible=_paint(old,mid,end,images,legal)
    return dict(before=old,after=end,logical=legal,paint=visible) if visible else None


def verify(negative,one,two,plan):
    if len(plan)!=1 or plan[0].get("op")!=OP:
        return None,0
    probe=plan[0].get("value")
    key=plan[0].get("row",{}).get("mergeGridKey")
    if probe not in DIRECTIONS or not view.selector(key):
        return None,0
    try:
        n,a,b=(_run(r,key,probe,i==0) for i,r in enumerate((negative,one,two)))
    except (ValueError,OSError,TypeError,IndexError,KeyError):
        return None,0
    if (not all((n,a,b)) or len({r["before"]["stamp"] for r in (n,a,b)})!=3 or
        not all(_same_board(x["before"],a["before"]) for x in (n,b))):
        return None,0
    region=_roi(a["after"]["box"])
    pixels=sum(x["changedPixels"] for x in a["paint"])
    legal=a["logical"]
    label=f"Tiles moved on the board ({probe[5:].lower()})"
    surface=dict(kind=KIND,scope=SCOPE,key=key,probe=probe,resultROI=region,
                 beforeSig=_state(a["before"]),afterSig=_state(a["after"]),
                 claimSig=_claim(key,probe),beforeGrid=a["before"]["values"],
                 afterGrid=a["after"]["values"],newTile=legal["spawn"],
                 nativePaintedCells=a["paint"],mergeCount=len(legal["merges"]),
                 scoreVerified=legal["scoreVerified"],scoreDelta=legal["scoreDelta"],
                 validDirectionAndExactlyOneSpawn=True,independentBoardSessions=2,
                 focusOnlyBoardKept=True,literalText=False,persistenceProved=False)
    return dict(matched=[label],region=region,targetROI=region,pixels=pixels,surface=surface),pixels


def claim_replay(run,evidence):
    """Restarted boards may differ; each runs the same native rule + paints."""
    k,p=evidence.get("key"),evidence.get("probe")
    if not view.selector(k) or p not in DIRECTIONS:
        return None
    try:
        ok=_run(run,k,p,False)
    except (ValueError,OSError,TypeError,IndexError,KeyError):
        return None
    return _claim(k,p) if ok else None
