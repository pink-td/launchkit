"""Replay an approved meeting without modifying the job or invoking any model."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import intent
from phrasing import conform, constraints, decide, options, result_window
from studio_room import roles,sound_clock,approved_music


def replay(data):
    cut=data["cut"]
    ctx=data["coverageMap"]
    meeting=data["concert"]
    vote=meeting["brief"]
    replies=meeting["replies"]
    offers={role:data["offer."+role] for role in roles}
    if "soundPlan" in ctx.get("direction",{}) and meeting["music"]!=approved_music(offers["music"],vote):
        raise ValueError("unapproved music direction")
    bounds=constraints(cut)
    alternatives=options(ctx["timing"],offers,replies)
    if decide(vote,ctx["timing"],alternatives)!=meeting["timing"]:
        raise ValueError("untraceable edit")
    # Recheck adopted choices against current constraints, without rewriting
    # historical limits or requiring all declined proposals to qualify today.
    if decide(vote,bounds,alternatives)!=meeting["timing"]:
        raise ValueError("reopen negotiation: timing limits changed")
    if "direction" in ctx:
        if intent.camera_vote(vote,intent.camera_offers(ctx,offers,replies))!=vote["cameraDecisions"]:
            raise ValueError("camera vote changed")
        if intent.sound_vote(vote,intent.sound_offers(ctx,offers,replies))!=vote["soundDecisions"]:
            raise ValueError("sound vote changed")
    plan=conform(cut,meeting)
    if "soundClock" in meeting and meeting["soundClock"]!=sound_clock(plan,vote):
        raise ValueError("stale sound clock")
    if [r[2:] for r in cut["clips"]]!=[r[2:] for r in plan["clips"]]:
        raise ValueError("source substitution")
    if [(e["id"],e["time"]) for e in plan["events"]]!=[(e["id"],e["time"]) for e in vote["verifiedActions"]]:
        raise ValueError("stale action clock")
    adopted={alternatives[key]["scene"]:key for key in meeting["timing"]["approved"]}
    rows=[]
    for old,new in zip(cut["scenes"],plan["scenes"],strict=True):
        i=old["id"]
        before=old["end"]-old["start"]
        after=new["end"]-new["start"]
        if (before!=after)!=(i in adopted):
            raise ValueError("unapproved duration change")
        rows.append(dict(scene=i,before=before,after=after,fromOffer=adopted.get(i),
                         required=old.get("attention",{}).get("readFrames"),
                         possibleAfterAction=result_window(old,after)))
    return dict(frames=plan["frames"],scenes=rows,actions=len(plan["events"]),
                resultVisibility="requires media review")


def audit(job):
    with closing(sqlite3.connect((job/"ledger.db").resolve().as_uri()+"?mode=ro",uri=True)) as db:
        rows=db.execute("""select heads.scope,heads.hash,content from heads join versions using(hash)
            where heads.state='current' and (heads.scope in ('coverageMap','cut','concert')
            or heads.scope like 'offer.%' or heads.scope like 'reply.%')""")
        entries={k:(h,json.loads(v)) for k,h,v in rows}
    data={k:v for k,(_,v) in entries.items()}
    for reply in data["concert"]["replies"]:
        if not any(k.startswith("reply.") and h==reply["version"] and v==reply["response"]
                   for k,(h,v) in entries.items()):
            raise ValueError("reply is no longer current")
    return replay(data)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job",type=Path)
    print(json.dumps(audit(parser.parse_args().job),ensure_ascii=False))
