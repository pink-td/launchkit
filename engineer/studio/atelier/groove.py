"""Bind an original performance to the photographed action, keeping chords together."""
import math
from bisect import bisect_left


def anchors(scene,score,part):
    a,b=scene["start"]/30, scene["end"]/30
    rest=part.get("break")
    points=[]
    for e in scene["events"]:
        if e["id"] not in score.get("sync",[]):
            continue
        for kind,t in (("action",e["time"]),("answer",score.get("turns",{}).get(str(e["id"]),-30)/30)):
            if not a<=t<b or rest and rest[0]<=(t-a)/(b-a)<=rest[1]:
                continue
            if not any(abs(t-x[0])<.16 for x in points):
                points.append((t,e["id"],kind))
    return sorted(points)


def pulse_map(scene,part,score,first,beat,swing):
    # Move the nearest played subdivision, tapering the offset over adjacent subdivisions.
    # Piecewise monotone mapping leaves deliberate rests and scene boundaries untouched.
    start,end=scene["start"]/30,scene["end"]/30
    period=float(part["cycle"])*beat
    fixed=[start,end]
    if part.get("break"):
        fixed.extend(start+(end-start)*p for p in part["break"])
    knots={u:u for u in fixed}
    voices={}
    for k,notes in part["tracks"].items():
        for b,n,d,g in notes:
            b=float(b)
            if b>=float(part["cycle"]) or not float(g):
                continue
            t=first+beat*(b+(swing if abs(b%1-.5)<.02 else 0))
            for j in range(math.ceil((end-start)/period)):
                at=round(t+j*period,6)
                if at>=end-.015:break
                voices[at]=max(voices.get(at,0),float(g))
    decisions=[]
    for t,eid,kind in anchors(scene,score,part):
        if min(abs(t-p) for p in fixed)<.026:
            continue
        radius=min(.14,.27*beat)
        candidates=sorted((abs(at-t)-min(.025,.03*g),at) for at,g in voices.items() if abs(at-t)<=radius)
        for _,at in candidates:
            if at in knots:continue
            keys=sorted(knots)
            i=bisect_left(keys,at)
            if not 0<i<len(keys):continue
            l,r=keys[i-1],keys[i]
            if not (.60<=(t-knots[l])/(at-l)<=1.52 and .60<=(knots[r]-t)/(r-at)<=1.52):
                continue
            knots[at]=t
            for shoulder in (at-beat,at+beat):
                if l<shoulder<r and abs(t-at)<.32*beat and abs(shoulder-t)>.20 and min(abs(shoulder-l),abs(shoulder-r))>.01:
                    if min(abs(shoulder-knots[p]) for p in (l,r))>.20 and knots[l]<shoulder<knots[r]:
                        knots[shoulder]=shoulder
            decisions.append([eid,kind,at,round(t,6)])
            break
    x=sorted(knots)
    def warp(t):
        j=bisect_left(x,t)
        if j==0 or j==len(x):return t
        l,r=x[j-1:j+1]
        return knots[l]+(knots[r]-knots[l])*(t-l)/(r-l)
    return warp,decisions
