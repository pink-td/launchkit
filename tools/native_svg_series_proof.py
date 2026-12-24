"""Verify append of a named native SVG series against independent painted frames."""
from __future__ import annotations

import hashlib
import json
import math
import re

from backend.cinema.surface_proof import W, H, _box, _contains, _frames, _near, _norm, _open_jpeg, _union
from tools.inventory_native_proof import _joint, _overlap, _same_image_set, _text_patch

KIND = "native-svg-series"
SCOPE = "native-named-svg-series-append/v1"
OP = "svg_series"
PROBE = "svg:add-series"
_KEY = re.compile(r"(?:[A-Za-z][A-Za-z0-9_-]{0,14}:)?[0-9]{1,4}(?:/[0-9]{1,4}){0,19}\Z")
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_STAMP = re.compile(r"[0-9]{9,16}(?:\.[0-9]{1,6})?\Z")


def _finite(x):
    return type(x) in (float,int) and math.isfinite(x)


def _key(x):
    return isinstance(x,str) and bool(_KEY.fullmatch(x))


def _digest(v):
    return hashlib.sha256(json.dumps(v,ensure_ascii=True,separators=(",", ":")).encode("ascii")).hexdigest()


def _geometry(x,minimum):
    if (not isinstance(x,(tuple,list)) or len(x)!=4 or not all(_finite(t) for t in x)
        or min(x[0],x[1],x[2],x[3])<0 or x[0]+x[2]>W+.2 or x[1]+x[3]>H+.2
        or max(x[2],x[3])<minimum):
        return None
    return tuple(x)


def _paint_box(stroke,width):
    x,y,w,h=stroke
    p=max(4.,width/2+2.5)
    return _box([x-p,y-p,w+2*p,h+2*p])


def _stroke(s,*,primary=True):
    if not isinstance(s,dict):return None
    # Short connecting corners belong to the already established row. Only
    # the main witness (including the new row) can authorize an outcome.
    minimum=15. if primary else 5.
    sb=_geometry(s.get("strokeBox"),minimum)
    geom,w,c,points=(s.get(k) for k in ("strokeGeometry","strokeWidth","strokeColor","points"))
    if (not sb or not isinstance(geom,str) or not 2<=len(geom)<=2500
        or not re.fullmatch(r"[A-Za-z0-9 +.,:_;|()\[\]{}-]+",geom) or not _finite(w) or not .75<=w<=12
        or not isinstance(c,(list,tuple)) or len(c)!=3 or not all(type(v) is int and 0<=v<=255 for v in c)
        or not isinstance(points,(list,tuple)) or not 5<=len(points)<=17
        or not all(isinstance(z,(list,tuple)) and len(z)==2 and all(_finite(v) for v in z) for z in points)
        or not (pbox:=_paint_box(sb,w))):return None
    for x,y in points:
        if not (sb[0]-1.1<=x<=sb[0]+sb[2]+1.1 and sb[1]-1.1<=y<=sb[1]+sb[3]+1.1):return None
    xs,ys=zip(*points)
    if max(max(xs)-min(xs),max(ys)-min(ys))<max(minimum,max(sb[2:])*.56):return None
    return dict(stroke=sb,paint=pbox,geometry=geom,width=w,color=tuple(c),points=tuple(map(tuple,points)))


def _series(s):
    if not isinstance(s,dict):return None
    key,tag=s.get("key"),s.get("labelHash")
    lb=_box(s.get("labelBox"))
    sv=_stroke(s); others=s.get("siblingStrokes")
    if (not _key(key) or not isinstance(tag,str) or not _HASH.fullmatch(tag) or not lb or not sv
        or not 10<=lb[2]<=280 or not 7<=lb[3]<=66 or not isinstance(others,list) or len(others)>23):return None
    siblings=[_stroke(q,primary=False) for q in others]
    if not all(siblings):return None
    # Order supplied by the observer is canonical; require unique geometry within the series.
    if len({q["geometry"] for q in [sv,*siblings]})!=len(siblings)+1:return None
    return dict(key=key,tag=tag,label=lb,siblings=siblings,**sv)


def _observation(raw,owner,svg):
    if isinstance(raw,list):
        if len(raw)!=1:return None
        raw=raw[0]
    if not isinstance(raw,dict) or raw.get("ownerKey")!=owner or raw.get("svgKey")!=svg:return None
    stamp,box,view,rows=raw.get("stamp"),_box(raw.get("box")),raw.get("viewBox"),raw.get("series")
    if not isinstance(stamp,str) or not _STAMP.fullmatch(stamp) or not box or not isinstance(rows,list) or not 2<=len(rows)<=25:
        return None
    if (not isinstance(view,(list,tuple)) or len(view)!=4 or not all(_finite(t) and abs(t)<=50000 for t in view)
        or min(view[2:])<10 or min(box[2:])<50):return None
    ll=[_series(s) for s in rows]
    if (not all(ll) or len({s["key"] for s in ll})!=len(ll) or len({s["tag"] for s in ll})!=len(ll)
        or sum(1+len(s["siblings"]) for s in ll)>240
        or not all(_contains(box,s["label"],pad=2) and all(_contains(box,u["stroke"],pad=2) for u in [s,*s["siblings"]]) for s in ll)):return None
    return dict(stamp=stamp,box=tuple(box),view=tuple(view),rows=ll)


def _owner_same(a,b):
    bb,cb=a["box"],b["box"];av,bv=a["view"],b["view"]
    ys=sorted(q["label"][1] for q in a["rows"])
    steps=sorted(y-x for x,y in zip(ys,ys[1:]) if y-x>=4.)
    height_budget=min(180.,bb[3]*.37,1.30*steps[len(steps)//2]+8 if steps else 8.)
    return (max(abs(x-y) for x,y in zip(bb[:3],cb[:3]))<=2.
        and max(abs(x-y) for x,y in zip(av[:3],bv[:3]))<=1.2
        and -2.0<=cb[3]-bb[3]<=height_budget
        and .972<= (bb[3]/av[3])/(cb[3]/bv[3]) <=1.028)


def _stroke_same(a,b):
    return (all(a[k]==b[k] for k in ("geometry","color")) and abs(a["width"]-b["width"])<=.15
            and _near(a["stroke"],b["stroke"],1.4)
            and len(a["points"])==len(b["points"])
            and all(max(abs(x-y) for x,y in zip(p,q))<=1.3 for p,q in zip(a["points"],b["points"])))


def _row_same(a,b):
    return (a["key"]==b["key"] and a["tag"]==b["tag"] and _near(a["label"],b["label"],1.4)
            and _stroke_same(a,b) and len(a["siblings"])==len(b["siblings"])
            and all(_stroke_same(s,t) for s,t in zip(a["siblings"],b["siblings"])))


def _equal(a,b):
    return (_owner_same(a,b) and len(a["rows"])==len(b["rows"])
            and all(_row_same(x,y) for x,y in zip(a["rows"],b["rows"])))


def _signature(v):
    def geometry(r):
        return [r["geometry"],list(r["color"]),round(r["width"],1),
                [round(n,1) for n in r["stroke"]],[[round(n,1) for n in p] for p in r["points"]]]
    return _digest([[[r["key"],r["tag"],geometry(r),[geometry(s) for s in r["siblings"]],
                      [round(n,1) for n in r["label"]]] for r in v["rows"]],
                    [round(n,1) for n in v["view"]]])


def _keyframes(run):
    x=run.get("svgSeriesStates")
    f=_frames(run)
    return (x,f) if isinstance(x,(list,tuple)) and len(x)==3 and f else (None,None)


def _stroke_pixels(images, series):
    """Require agreeing new ink near the real native path, not a blurred caption."""
    import numpy as np
    shape=images[0][0].size
    if any(im.size!=shape for z in images for im in z):return 0
    sw,sh=shape; sx=sw/W; sy=sh/H
    x,y,w,h=series["paint"]
    x0,y0,x1,y1=int(x*sx),int(y*sy),math.ceil((x+w)*sx),math.ceil((y+h)*sy)
    if min(x1-x0,y1-y0)<3 or (x1-x0)*(y1-y0)>175000:return 0
    data=[[np.asarray(im.crop((x0,y0,x1,y1)),dtype=np.int16) for im in g] for g in images]
    rgb=np.array(series["color"],dtype=np.int16)
    ref=data[0][0]
    no=max(16,min(29,int(series["width"]*4+13)))
    clean=np.logical_and.reduce([np.max(np.abs(src-ref),axis=2)<=no
               for src in data[0][1:]+[data[1][0],data[2][0]]])
    # Contrast from the same exact native screen region, after an equivalent
    # no-action control. Prevent solid fills/outer glow from supplying line ink.
    before_far=np.max(np.abs(ref-rgb),axis=2)>=37
    positive=[g[j] for g in data[1:] for j in (1,2)]
    same=np.logical_and.reduce([np.max(np.abs(p-positive[0]),axis=2)<=32 for p in positive[1:]])
    painted=np.logical_and.reduce([np.max(np.abs(p-rgb),axis=2)<=75 for p in positive])
    improved=np.logical_and.reduce([np.max(np.abs(ref-rgb),axis=2)-np.max(np.abs(p-rgb),axis=2)>=23 for p in positive])
    core=clean & before_far & same & painted & improved
    rad=max(2,int(math.ceil((series["width"]*.5+1.25)*max(sx,sy))))
    good=0
    for x,y in series["points"]:
        xx=round(x*sx)-x0; yy=round(y*sy)-y0
        piece=core[max(yy-rad,0):yy+rad+1,max(xx-rad,0):xx+rad+1]
        if piece.any():good+=1
    count=int(np.count_nonzero(core))
    # Uniform painted blocks never qualify, even in a very shallow line crop.
    if good<math.ceil(len(series["points"])*.77) or count>core.size*.62:return 0
    return count if count>=max(18,round(max(series["stroke"][2:])*max(sx,sy)*.20)) else 0


def verify(n,a,b,plan):
    try:
        if (not isinstance(plan,(list,tuple)) or len(plan)!=1 or not isinstance(plan[0],dict)
            or plan[0].get("op")!=OP or plan[0].get("value")!=PROBE):return None,0
        row=plan[0].get("row")
        if not isinstance(row,dict):return None,0
        owner,svg,button=(row.get(k) for k in ("ownerKey","svgKey","buttonKey"))
        if not all(_key(k) for k in (owner,svg,button)) or svg==button:return None,0
        groups=[];images=[]
        for run in (n,a,b):
            xs,frames=_keyframes(run)
            if not xs:return None,0
            v=[_observation(z,owner,svg) for z in xs]
            if not all(v) or len({o["stamp"] for o in v})!=1:return None,0
            groups.append(v)
            images.append([_open_jpeg(f) for f in frames])
        if len({v[0]["stamp"] for v in groups})!=3:return None,0
        start=groups[0][0]
        if len(start["rows"])>24 or not all(_equal(start,z) for z in groups[0][1:]+[groups[1][0],groups[2][0]]):
            return None,0
        tail=groups[1][-1]
        if not all(_equal(tail,z) for z in [groups[1][1],*groups[2][1:]]) or not _owner_same(start,tail):
            return None,0
        if len(tail["rows"])!=len(start["rows"])+1 or not all(_row_same(x,y) for x,y in zip(start["rows"],tail["rows"][:-1])):
            return None,0
        new=tail["rows"][-1]
        name="One named SVG series added"
        label,stroke=new["label"],new["paint"]
        if new["siblings"] or _overlap(label,stroke) or any(_overlap(label,x["label"]) or
             any(_overlap(stroke,s["paint"]) for s in [x,*x["siblings"]]) for x in start["rows"]):
            return None,0
        control=_box(row.get("box"))
        if not control or any(_overlap(control,q) for q in (stroke,label)):return None,0
        if not _same_image_set([_text_patch(g[i],label) for g in images[1:] for i in (1,2)],min_ink=52):
            return None,0
        a_pixels=_joint(images,label); b_pixels=_stroke_pixels(images,new)
        if a_pixels<40 or b_pixels<18:return None,a_pixels+b_pixels
        # Preserve a small band of original chart pixels around a thin line
        # for terminal decoding. Ink is still verified only in the recorded
        # stroke footprint; this is not an artificial thicker stroke.
        px,py,pw,ph=stroke
        band_height=max(16.,ph)
        visual_band=_box([px,py-(band_height-ph)*.5,pw,band_height])
        if (not visual_band or not _contains(tail["box"],visual_band) or _overlap(label,visual_band) or
                any(_overlap(visual_band,q["paint"]) for old in start["rows"] for q in [old,*old["siblings"]])):
            return None,a_pixels+b_pixels
        roi=_norm(_union((label,visual_band),2.))
        surface=dict(kind=KIND,scope=SCOPE,key="svg-series:"+_digest([owner,svg])[:24],ownerKey=owner,svgKey=svg,buttonKey=button,
                   value=name,labelHash=new["tag"],beforeSig=_signature(start),afterSig=_signature(tail),
                   labelROI=_norm(label),strokeROI=_norm(visual_band),strokeInkROI=_norm(stroke),
                   resultROI=roi,literalText=False,
                   captionLiteral=False, nativeLabelPixels=a_pixels,nativeStrokePixels=b_pixels,beforeCount=len(start["rows"]),
                   afterCount=len(tail["rows"]),independentReplays=2,nativePaintedSeries=True,hoverUnchanged=True,
                   probe=PROBE,persistenceProved=False)
        return dict(ok=True,kind=KIND,matched=[name],visibleResult=name,region=roi,effect=roi,resultROI=roi,targetROI=roi,
                    pixels=a_pixels+b_pixels,resultIsLiteralText=False,surface=surface,
                    independentReplays=2,negativeExcluded=True),a_pixels+b_pixels
    except (ValueError,TypeError,KeyError,ArithmeticError,OSError):
        return None,0


def shows(run,idx,surface):
    if (not isinstance(surface,dict) or surface.get("kind")!=KIND or surface.get("scope")!=SCOPE
        or not isinstance(run,dict) or type(idx) is not int or idx not in (0,1,2,-1)):return False
    seq=run.get("svgSeriesStates")
    if not isinstance(seq,(tuple,list)) or len(seq)!=3:return False
    q=_observation(seq[idx],surface.get("ownerKey"),surface.get("svgKey"))
    return bool(q and q["rows"][-1]["tag"]==surface.get("labelHash") and _signature(q)==surface.get("afterSig"))
