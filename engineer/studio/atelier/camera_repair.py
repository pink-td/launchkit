"""Review diagnostics. Movement counts alone never trigger an edit."""
from hub import digest


def movement(event, rows):
    previous = None
    changes = []
    for row in rows:
        projection = [m["matrix"] for m in row["marks"]
                      if isinstance(m,dict) and m.get("projection") == event["id"] and "matrix" in m]
        if projection and previous and projection != previous:
            changes.append(row["i"])
        previous = projection
    return dict(event=event["id"], changes=len(changes), first=changes[0] if changes else None,
                last=changes[-1] if changes else None)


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
