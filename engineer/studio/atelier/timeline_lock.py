"""Immutable presentation and source clocks, separate from audience approval."""
import math
from hub import digest
from projector import at


def layout(intervals, frames):
    cursor = 0
    for a, b in intervals:
        if type(a) is not int or type(b) is not int or a != cursor or not a < b <= frames:
            raise ValueError("discontinuous presentation clock")
        cursor = b
    if cursor != frames:
        raise ValueError("incomplete presentation clock")


def seal(plan, heads, index):
    frames = plan["frames"]
    if type(frames) is not int or not 450 <= frames <= 3600:
        raise ValueError("director must recut outside 15–120 seconds")
    scenes = plan["scenes"]
    clips = plan["clips"]
    layout(((s["start"], s["end"]) for s in scenes), frames)
    layout((c[:2] for c in clips), frames)
    for a,b,x,y,*_ in clips:
        if not (math.isfinite(x) and math.isfinite(y) and 0 <= x <= y):
            raise ValueError("invalid source window")
    # Bind the complete render input, including creative rulings and neighbouring joins.
    # This signature is for approval. Range caching keeps its own narrower dependencies.
    version = digest([plan, heads])
    parts = []
    stills = [(a,b,x) for a,b,x,y,*_ in clips if x == y]
    for a,b,x in stills:
        if any(at(plan,i) != x for i in range(a,b)):
            raise ValueError("source join overwrites protected hold")
    for n,s in enumerate(scenes):
        a,b = s["start"],s["end"]
        if s["id"] != n or round(s["seconds"] * 30) != b-a:
            raise ValueError("stale scene duration or identity")
        if s.get("attention",{}).get("readFrames",0) > b-a:
            raise ValueError("reading interval truncated")
        clock = []
        for i in range(a,b):
            source = at(plan,i)
            if not math.isfinite(source) or source < 0:
                raise ValueError("invalid source time")
            clock.append([i,source,index(source)])
        windows = [c for c in clips if c[0] < b and c[1] > a]
        parts.append(dict(scene=n,start=a,end=b,windows=windows,clock=digest(clock),
                          binding=digest([version,n,clock])))
    return dict(version=version,frames=frames,fps=30,parts=parts,
                holds=[list(row) for row in stills])


def match(approved, current):
    if not approved or current != approved:
        raise ValueError("director approval invalidated by timeline change")


def verify(lock, evidence):
    if len(evidence) != lock["frames"]:
        raise ValueError("incorrect final frame count")
    for part in lock["parts"]:
        rows = evidence[part["start"]:part["end"]]
        if digest([[r["i"],r["time"],r["media"]] for r in rows]) != part["clock"]:
            raise ValueError(f"SCENE={part['scene']} presentation or source clock changed")
    return dict(version=lock["version"],frames=len(evidence),
                fixedSourceFrames=sum(b-a for a,b,_ in lock["holds"]))
