"""Timing offers are data, not executable instructions. Project once onto a shared frame clock."""
from copy import deepcopy
import math


def check_story_time(draft):
    reason = draft.get("durationReason")
    if not isinstance(reason,str) or not reason.strip():
        raise ValueError("需要说明信息、阅读和乐句为何需要这段时长")
    graphics = set()
    for row in draft["scenes"]:
        if row.get("use"):
            continue
        purpose = row.get("purpose")
        if not isinstance(purpose,str) or not purpose.strip():
            raise ValueError("图形停留须交代新增信息或情绪作用")
        key = tuple("".join(str(row.get(k,"")).split()).casefold()
                    for k in ("purpose","visual","words","focus"))
        if key in graphics:
            raise ValueError("重复图形无新增信息，请重剪或补充证据，不可填充最低片长")
        graphics.add(key)


def result_window(scene, frames):
    """Upper bound only. A click is not proof that the result was visible."""
    if not scene["events"]:
        return frames
    last=scene["events"][-1]
    start=scene["start"]
    original=scene["end"]-start
    a,b=last["begin"],last["stop"]
    lo=round(frames*(a-start)/original)
    hi=round(frames*(b-start)/original)
    phase=max((30*last["time"]-a)/(b-a),last.get("resultPhase",0))
    return hi-math.ceil(lo+(hi-lo)*phase-1e-8)


def constraints(plan):
    by_start = {c[0]: c for c in plan["clips"]}
    allowed = []
    for scene in plan["scenes"]:
        original = scene["end"] - scene["start"]
        minimum = max(8, math.ceil(original * .46))
        maximum = min(3600, math.floor(original * 1.33))
        for e in scene["events"]:
            _, _, lo, hi = by_start[e["begin"]][:4]
            span = e["stop"] - e["begin"]
            # Don't trim through a gesture. Restrict acceleration on complex interactions.
            safe = max(10, math.ceil((hi-lo) * (16 if e["op"]=="drag" else 10)))
            minimum = max(minimum, math.ceil(original * safe / span))
            maximum = min(maximum, math.floor(original * ((hi-lo)*30*3.8+36)/span))
        reading = scene.get("attention", {}).get("readFrames", 0)
        if reading > original:
            raise ValueError("scene too short for approved reading time")
        minimum = max(min(minimum,original), reading)
        maximum = max(maximum,original)
        if reading and scene["events"]:
            # Check the final action, including scenes containing multiple gestures.
            while minimum<=maximum and result_window(scene,minimum)<reading:
                minimum+=1
            if minimum>maximum:
                raise ValueError(f"scene {scene['id']} needs a new cut for result reading: "
                                 f"最多可观察 {result_window(scene,maximum)} 帧，需要 {reading} 帧，"
                                 "给结果留足时长，或收窄动作后重剪")
        allowed.append([scene["id"], original, minimum, maximum])
    return allowed


def proposals(value, bounds):
    rows = value.get("edits", [])
    if not isinstance(rows,list) or len(rows)>len(bounds):
        raise ValueError("edits must be a list, at most one change per scene")
    used = set()
    for row in rows:
        if not isinstance(row,list) or len(row)!=3:
            raise ValueError("edits: [integer scene id, integer frame count, reason]")
        i,n,why = row
        if type(i)!=int or not 0<=i<len(bounds) or i in used:
            raise ValueError("missing or duplicate scene id")
        _,old,lo,hi = bounds[i]
        if type(n)!=int or not lo<=n<=hi or not isinstance(why,str) or not why.strip():
            raise ValueError(f"scene {i}: duration in integer frames {lo}..{hi} with reason")
        used.add(i)
    return rows


def options(bounds, offers, replies):
    choices = {}
    def collect(actor, obj, source):
        for i,frames,reason in proposals(obj,bounds):
            if frames != bounds[i][1]:
                choices[f"{source}.{i}"] = dict(scene=i,frames=frames,author=actor,why=reason[:220])
    for role,offer in offers.items():
        collect(role,offer,role)
    for reply in replies:
        if reply["response"].get("decision")=="reject":
            continue
        collect(reply["receiver"],reply["response"],"reply-"+reply["sender"])
    return choices


def decide(vote, bounds, choices):
    votes=vote.get("adopt")
    if not isinstance(votes,list):
        raise ValueError("adopt must be an array of candidate keys")
    spans=[b[1] for b in bounds]
    used=set()
    for key in votes:
        if not isinstance(key,str) or key not in choices:
            raise ValueError("unknown edit. Use exact candidate keys")
        entry=choices[key]
        scene=entry["scene"]
        if scene in used:
            raise ValueError("only one duration per scene")
        spans[scene]=entry["frames"]
        used.add(scene)
    for i,n,lo,hi in bounds:
        if not lo<=spans[i]<=hi:
            raise ValueError(f"scene {i} requires an explicit choice in {lo}..{hi} frames")
    if not 450<=sum(spans)<=3600:
        raise ValueError(f"{sum(spans)} frames: total must be 450 to 3600")
    return dict(frames=spans, before=[b[1] for b in bounds], alternatives=choices, approved=votes)


def conform(original, meeting):
    if not meeting or not meeting.get("timing"):
        return original
    plan = deepcopy(original)
    schedule = meeting["timing"]
    bounds = constraints(plan)
    if schedule["before"] != [b[1] for b in bounds] or len(bounds)!=len(schedule["frames"]):
        raise ValueError("timing references a different assembly")
    if not 450 <= sum(schedule["frames"]) <= 3600:
        raise ValueError("invalid running time")
    clips = {c[0]:c for c in plan["clips"]}
    cursor=0
    events=[]
    out=[]
    for s, n, (_,old,lo,hi) in zip(plan["scenes"],schedule["frames"],bounds):
        if type(n)!=int or not lo<=n<=hi:
            raise ValueError("duration outside evidence limits")
        start=s["start"]
        group=s["events"]
        if not group:
            out.append([cursor,cursor+n,*clips[start][2:]])
        for e in group:
            a,b=e["begin"],e["stop"]
            frame0=cursor+round(n*(a-start)/old)
            frame1=cursor+round(n*(b-start)/old)
            if frame0>=frame1 or clips[a][1]!=b:
                raise ValueError("invalid source segment")
            phase=(30*e["time"]-a)/(b-a)
            if not -.0001<=phase<=1.0001:
                raise ValueError("unmapped gesture")
            e.update(begin=frame0,stop=frame1,time=round((frame0+(frame1-frame0)*phase)/30,5))
            out.append([frame0,frame1,*clips[a][2:]])
            events.append(e)
        s.update(start=cursor,end=cursor+n,seconds=n/30)
        cursor+=n
    if not out or out[0][0]!=0 or out[-1][1]!=cursor or any(c[1]!=d[0] for c,d in zip(out,out[1:])):
        raise ValueError("discontinuous source clock")
    plan.update(frames=cursor,events=events,clips=out)
    return plan


def performed(t):
    meeting=t.snapshot("concert")
    plan=conform(t.snapshot("cut"),meeting)
    if meeting and "soundClock" in meeting:
        from studio_room import sound_clock
        if meeting["soundClock"]!=sound_clock(plan,meeting["brief"]):
            raise ValueError("stale sound clock; reopen timing decisions")
    return plan
