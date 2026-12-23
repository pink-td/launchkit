"""Film two distinct, source-recorded states of one verified timer."""
from __future__ import annotations

import re
from PIL import ImageDraw
from backend.cinema.comparison_lens import NATIVE, _association, _bbox_px, _crop, _ease, _record, _roi
from backend.cinema.launch_art import _font, _plate, _rgbmix, _surface

_KIND = "native-timer-transport"
_PHASE = ("timer:start", "timer:pause")
_HASH = re.compile(r"[0-9a-f]{64}")


def _before_roi(a):
    x,y,w,h = a
    # The original proof bounded display movement; budget additional clearance
    # when the width of a proportional-font initial reading differs.
    l,t,r,b = max(0,x-w/2-.023),max(0,y-h/2-.009),min(1,x+w/2+.023),min(1,y+h/2+.009)
    return (l+r)/2,(t+b)/2,r-l,b-t


def select(rows):
    if (not isinstance(rows,(list,tuple)) or len(rows)!=2 or
        any(not isinstance(r,dict) or r.get("proved") is not True or
            r.get("mediaSource","") not in NATIVE or r.get("resultKind")!="native-timer" for r in rows)):
        return None
    a,b = rows
    name,sha = a.get("file"),a.get("hash")
    if (not isinstance(name,str) or not re.fullmatch(r"[\w-]{1,96}\.clip",name) or
        not isinstance(sha,str) or not _HASH.fullmatch(sha) or (b.get("file"),b.get("hash"))!=(name,sha)):
        return None
    spans = [r.get("sourceFrames") for r in rows]
    if (not all(isinstance(s,(tuple,list)) and len(s)==2 and all(type(i) is int for i in s) for s in spans) or
        not 0<=spans[0][0]<spans[0][1]<=spans[1][0]<spans[1][1]):
        return None
    states,rois=[],[]
    for r,phase in zip(rows,_PHASE):
        ss,acts,roi=r.get("surface"),r.get("actions"),_roi(r.get("resultROI"))
        if (not isinstance(ss,dict) or ss.get("kind")!="native-timer" or ss.get("scope")!="native-clock-transport-v1" or
            ss.get("phase")!=phase or not isinstance(acts,list) or not acts or not isinstance(acts[-1],dict) or
            (acts[-1].get("op"),acts[-1].get("probe"))!=("timer_transport",phase) or not roi):
            return None
        states.append(ss);rois.append(roi)
    s,t=states
    key=s.get("key")
    ds=s.get("direction")
    sigs=[q.get(k) for q in states for k in ("beforeSig","afterSig")]
    sec=[q.get(k) for q in states for k in ("baselineSeconds","observedSeconds")]
    if (not isinstance(key,str) or not key or key!=t.get("key") or type(ds) is not int or ds not in (-1,1) or
        ds!=t.get("direction") or not all(isinstance(x,str) and _HASH.fullmatch(x) for x in sigs) or
        sigs[1]!=sigs[2] or len({sigs[0],sigs[1],sigs[3]})!=3 or not all(type(n) is int and n>=0 for n in sec) or
        not 2<=ds*(sec[1]-sec[0])<=8 or not 0<=ds*(sec[3]-sec[2])<=1 or
        b.get("linkage")!="same_native_clock_started_advanced_then_held" or not _association(*rois,.60)):
        return None
    return dict(kind=_KIND,rows=[0,1],timerKey=key,sourceFile=name,sourceSha256=sha,
                nativeBeforeROI=list(_before_roi(rois[0])),nativeHeldROI=list(rois[1]))


def _pane(base,tone,clip,row,idx,sample,rect,roi,span,role):
    im,fr=clip.get(sample)
    x,y,w,h=roi
    bounds=_bbox_px(roi,im.size)
    crop=_crop(im.size,rect[2]/rect[3],(x*im.width,y*im.height+.022*im.height),
               max(im.width*span,1.35*(bounds[2]-bounds[0]),1.38*(bounds[3]-bounds[1])*rect[2]/rect[3]),bounds)
    layer=_record(im,idx,row,fr,crop,rect,1.,result=roi)
    projected=layer.get("resultROI")
    if not projected or projected[2]<24 or projected[3]<14:
        raise ValueError("Native timer glyph does not fit the aperture")
    _plate(base,im,crop,rect,tone)
    layer.update(sourceSample=sample,verificationRole=role)
    return layer


def opening(art,clips,rows,plan,u):
    if not plan or plan.get("kind")!=_KIND:
        raise ValueError("Verified timer transport required")
    z=_ease(u)
    base,tone=_surface(art,0,.36+.20*z)
    rect=(715+round(38*(1-z)),158,1080,700)
    layer=_pane(base,tone,clips[0],rows[0],0,0,rect,_roi(plan["nativeBeforeROI"]),.43-.05*z,"timer-unstarted-at-opening")
    d=ImageDraw.Draw(base)
    white=(245,243,234)
    accent=_rgbmix(tone,white,.77)
    if art.get("brand"):
        d.text((108,227),art["brand"],font=_font(30),fill=accent,anchor="lt")
    d.line((108,332,108+round(66+108*z),332),fill=accent,width=2)
    d.text((106,415),"Ready when",font=_font(74),fill=white,anchor="lt")
    d.text((106,506),"you are.",font=_font(85),fill=white,anchor="lt")
    return base,dict(kind="native-unstarted-timer",qualifiedForDecode=True,layers=[layer])


def closing(art,clips,rows,plan,u):
    if not plan or plan.get("kind")!=_KIND:
        raise ValueError("Verified timer transport required")
    z=_ease(u)
    base,tone=_surface(art,1,.49+.24*z)
    initial=(136,540,504,288)
    held=(748+round(18*(1-z)),196,1032,604)
    left=_pane(base,tone,clips[0],rows[0],0,0,initial,_roi(plan["nativeBeforeROI"]),.36,"timer-unstarted-reference")
    right=_pane(base,tone,clips[1],rows[1],1,1,held,_roi(plan["nativeHeldROI"]),.315-.035*z,"timer-held-result")
    d=ImageDraw.Draw(base)
    white=(245,243,234)
    accent=_rgbmix(tone,white,.79)
    d.text((134,346),"Timer",font=_font(61),fill=white,anchor="lt")
    d.text((134,416),"at your pace.",font=_font(64),fill=white,anchor="lt")
    d.text((initial[0],864),"Before start",font=_font(34),fill=accent,anchor="lt")
    d.text((held[0],841),"Paused",font=_font(57),fill=white,anchor="lt")
    return base,dict(kind="native-timer-before-and-held",qualifiedForDecode=True,layers=[left,right],
                     playOrder="original before action beside a later verified held clock")
