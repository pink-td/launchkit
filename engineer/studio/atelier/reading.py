"""Compare visible native changes with the actual output. This is not a semantic verdict."""
import io
import math

import numpy as np
from PIL import Image


def rgb(data, size=None):
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
        if size and im.size != size:
            im = im.resize(size)
        return np.asarray(im)


def change_box(before,after,band,trigger=None):
    """Find the final response inside the independently measured output band."""
    if len(band)!=4 or any(type(v) not in (float,int) or not math.isfinite(v) for v in band):
        return None
    x,y,w,h = map(round,band)
    bottom,right = min(864,y+h+12),min(1536,x+w+12)
    x,y = max(0,x-12),max(0,y-12)
    a = before[y:bottom,x:right].astype(np.int16)
    b = after[y:bottom,x:right].astype(np.int16)
    yy,xx = np.nonzero(np.abs(a-b).max(axis=2)>=48)
    if len(xx)<8:
        return None
    box = [max(0,x+int(xx.min())-16),max(0,y+int(yy.min())-12),
           min(1536,x+int(xx.max())+17),min(864,y+int(yy.max())+13)]
    # Expand beyond a measured band only where actual changes cross its edge.
    for axis,coords,origin in ((0,xx,x),(1,yy,y)):
        stop = axis+2
        if origin+coords.min() >= band[axis]:
            box[axis] = max(box[axis],band[axis])
        if origin+coords.max() < band[axis]+band[stop]:
            box[stop] = min(box[stop],band[axis]+band[stop])
    # Padding on a separate result must not reproduce fragments of the control row.
    if trigger:
        for axis in (0,1):
            stop = axis+2
            if trigger[axis]+trigger[stop] <= band[axis]:
                box[axis] = max(box[axis],trigger[axis]+trigger[stop])
            elif band[axis]+band[stop] <= trigger[axis]:
                box[stop] = min(box[stop],trigger[axis])
    return box if box[0]<box[2] and box[1]<box[3] else None


def probes(before, after, box):
    """Retain a bounded sample of high contrast changes inside the measured result."""
    x,y,right,bottom = box
    x,y = max(0,int(x)),max(0,int(y))
    right,bottom = min(1536,int(right)),min(864,int(bottom))
    if right <= x or bottom <= y:
        return None
    a = before[y:bottom,x:right].astype(np.int16)
    b = after[y:bottom,x:right].astype(np.int16)
    yy,xx = np.nonzero(np.abs(a-b).max(axis=2) >= 48)
    if len(xx)<8:
        return None
    step = max(1,math.ceil(len(xx)/512))
    yy,xx = yy[::step],xx[::step]
    return xx+x+.5,yy+y+.5,a[yy,xx],b[yy,xx]


def match_pixels(points, image, marks, event):
    x,y,old,new = points
    h,w = image.shape[:2]
    matches = np.zeros(len(x),bool)
    for m in marks:
        if not isinstance(m,dict) or m.get("projection")!=event or not m.get("crop"):
            continue
        left,top,cw,ch = m["crop"]
        a,b,c,d,e,f = m["matrix"]
        col = np.floor((a*x+c*y+e)*w/1920).astype(int)
        row = np.floor((b*x+d*y+f)*h/1080).astype(int)
        valid = ((x>=left)&(x<left+cw)&(y>=top)&(y<top+ch)&
                 (col>=0)&(col<w)&(row>=0)&(row<h))
        at = image[row[valid],col[valid]]
        if m.get("lightInk"):
            # Only neutral glyphs are recoloured by the canvas texture pass.
            neutral = (np.ptp(new[valid],axis=1)<25) & (np.ptp(old[valid],axis=1)<25)
            at[neutral] = 255-at[neutral]
        final = np.abs(at-new[valid]).max(axis=1)
        initial = np.abs(at-old[valid]).max(axis=1)
        matches[valid] |= (final < 72) & (final+16 < initial)
    return round(float(matches.mean()),3)


class ResultProbe:
    def __init__(self,plan,reader,at):
        self.plan,self.reader,self.at = plan,reader,at
        self.events = {s["id"]:s["events"][-1] for s in plan.get("scenes",[])
                       if s.get("events") and s.get("attention",{}).get("readFrames")}
        self.cache = {}

    def measure(self,scene,frame,raw,marks):
        event = self.events.get(scene)
        if not event or frame < event["time"]*30-1e-6 or frame>=event["stop"]:
            return None
        if scene not in self.cache:
            box = event.get("resultBox") or event.get("changed")
            self.cache[scene] = None
            if isinstance(box,(list,tuple)) and len(box)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in box):
                def source(i):
                    j = self.reader.index(self.at(self.plan,i))
                    return rgb(self.reader.data(j),(1536,864))
                self.cache[scene] = probes(source(event["begin"]),source(event["stop"]-1),box)
        points = self.cache[scene]
        if points is None:
            return None
        return match_pixels(points,rgb(raw),marks,event["id"])


def interval(scene, rows, stride):
    """Report the longest uninterrupted run; never bridge an unsampled hole."""
    target = scene.get("attention",{}).get("readFrames")
    if not target or not scene.get("events"):
        return None
    event = scene["events"][-1]
    best = current = None
    sampled = 0
    for row in rows:
        value = row.get("resultMatch")
        i = row["i"]
        if value is None or not event["begin"]<=i<event["stop"] or i<event["time"]*30-1e-6:
            continue
        sampled += 1
        if not row.get("used") or value<.5:
            current = None
            continue
        if current is None or i-current[1]!=stride:
            current = (i,i)
        else:
            current = (current[0],i)
        if best is None or current[1]-current[0]>best[1]-best[0]:
            best = current
    span = best[1]-best[0]+1 if best else 0
    sources = {r["media"] for r in rows if best and best[0]<=r["i"]<=best[1] and "media" in r}
    return dict(event=event["id"],required=target,samples=sampled,stride=stride,
                nativeFrames=len(sources),
                first=best[0] if best else None,last=best[1] if best else None,
                span=span,review="unmeasured" if not sampled else
                "short" if span<target else "check meaning")


def questions(scenes):
    return {str(s["scene"]):w for s in scenes if (w:=s.get("resultWindow")) and
            (w["review"]=="short" or (w["samples"] and w["nativeFrames"]<2))}


def verify_response(answer, flagged):
    if not flagged:
        return
    replies = answer.get("readingReview")
    if not isinstance(replies,dict) or set(replies)!=set(flagged):
        raise ValueError("readingReview 须按场号逐项核对结果停留")
    for key,reply in replies.items():
        if (not isinstance(reply,dict) or reply.get("decision") not in ("keep","revise","unresolved")
                or not isinstance(reply.get("reason"),str) or not reply["reason"].strip()):
            raise ValueError("需要具体停留依据或待复核原因")
        if reply["decision"]=="revise" and answer["returnTo"]=="none":
            raise ValueError("有明确时长修订时须指派修改")


def unresolved(critique):
    return [dict(kind="reading",scene=int(k),unresolved=row["reason"])
            for k,row in critique.get("readingReview",{}).items()
            if row["decision"]!="keep"]
