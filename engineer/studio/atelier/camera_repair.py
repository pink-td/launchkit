"""Review diagnostics. Movement counts alone never trigger an edit."""
from hub import digest


def movement(event, rows):
    """Separate camera moves from native updates and local actor motion."""
    previous = None
    changes, reversals, overlaps = [], [], []
    signs = {}
    last_shift = None
    for row in rows:
        views = [m["matrix"] for m in row["marks"]
                 if isinstance(m,dict) and m.get("projection")==event["id"] and "matrix" in m]
        if previous is not None:
            old,prior = previous
            if not views or len(old)!=len(views) or row["i"]!=prior["i"]+1:
                if views and old and views!=old:
                    changes.append(row["i"])
                signs.clear()
                last_shift = row["i"]
            elif views!=old:
                changes.append(row["i"])
                last_shift = row["i"]
                if row.get("objects",{})!=prior.get("objects",{}):
                    overlaps.append(row["i"])
                for index,(a,b) in enumerate(zip(old,views)):
                    if len(a)!=6 or len(b)!=6:
                        continue
                    delta = (b[0]**2+b[1]**2)**.5 - (a[0]**2+a[1]**2)**.5
                    if abs(delta)<.0001:
                        continue
                    if signs.get(index,delta)*delta<0:
                        reversals.append(row["i"])
                    signs[index]=delta
        previous = views,row
    stable = 0
    if previous and previous[0]:
        stable = rows[-1]["i"]-(last_shift if last_shift is not None else rows[0]["i"])+1
    return dict(event=event["id"], changes=len(changes), first=changes[0] if changes else None,
                last=changes[-1] if changes else None, stableTail=stable,
                zoomReversals=sorted(set(reversals))[:8], actorOverlap=overlaps[:8],
                sourceFrames=len({r["media"] for r in rows if "media" in r}))


def evidence(order, scene, material):
    event = order.get("event")
    if (type(event) != int or event not in {e["id"] for e in scene["events"]}
            or not any(row["event"] == event and row["changes"] > 0
                       for row in material.get("camera", []))):
        raise ValueError("camera finding requires a moving event in this scene")
    return event


def apply(plan, patches):
    for key, patch in patches.items():
        if key not in plan["paths"] or patch["scene"] >= len(plan["scenes"]):
            raise ValueError("unknown camera patch")
        scene = plan["scenes"][patch["scene"]]
        if not any(str(e["id"]) == key for e in scene["events"]):
            raise ValueError("camera patch for another scene")
        plan["paths"][key] = dict(plan["paths"][key], camera="locked")


def repair(t, order, plan):
    idx = order["scene"]
    base = t.ledger.head("assembly")
    if not base or base != order.get("evidence",{}).get("assembly"):
        raise ValueError("stale camera finding")
    scene = plan["scenes"][idx]
    event = evidence(order,scene,t.snapshot("assembly")["scenes"][idx])
    key = str(event)
    if plan["paths"][key].get("camera") == "locked":
        return False
    prior = t.ledger.head("cameraRepair")
    patches = t.snapshot("cameraRepair").copy()
    patches[key] = dict(scene=idx, before=base, reason=order["task"])
    version = t.ledger.put("cameraRepair", patches, ["blocking","cut"], expected=prior)
    t.ledger.put("repair." + digest([prior,key]),dict(old=prior,new=version,reason=order["task"]))
    return True
