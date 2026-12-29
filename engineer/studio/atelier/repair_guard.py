"""One persisted repair per failing hypothesis. A new description is not new evidence."""
import time
from hub import digest, J
import costs


def allowance(db):
    calls, tokens = db.execute("select max_calls,max_tokens from cost_policy where id=1").fetchone()
    count, spent = db.execute(
        "select count(*),coalesce(sum(coalesce(total,estimate)),0) from requests"
    ).fetchone()
    return dict(calls=max(0, calls-count), tokens=max(0, tokens-spent) if tokens else None)


def evidence(t, order, scene):
    # Only a change of the relevant source or assignment opens another attempt.
    camera = [order.get("event")] if order["kind"] == "camera" else []
    return digest([t.ledger.head("repository"), t.ledger.head("request"), *camera,
                   t.ledger.head("take"), order["returnTo"], order["kind"], scene["id"],
                   scene.get("purpose"), [e["id"] for e in scene["events"]]])


async def attempt(t, order, scene, revise, reason=""):
    target = order["returnTo"]
    if target == "none":
        return False
    db = t.scene_db
    key = evidence(t, order, scene)
    old = t.ledger.head("assembly")
    with db:
        db.execute("begin immediate")
        db.execute("""create table if not exists repair_attempts(
            identity text primary key, started real, source text, hypothesis text,
            state text, detail text)""")
        previous = db.execute("select state from repair_attempts where identity=?", (key,)).fetchone()
        budget = allowance(db)
        request = t.ledger.event("repairIntent", "review", target, dict(
            key=key, order=order, remaining=budget, assembly=old,
            take=t.ledger.head("take"), inspection=t.ledger.head("inspection"),
            accepts=("retain previous actions and verify requested evidence"
                     if target == "builder" else "validate revised artifact and review again")))
        if not reason and previous:
            reason = "同一缺陷已尝试，需新证据或改派。上次状态 " + previous[0]
        if not reason and (not budget["calls"] or budget["tokens"] == 0):
            reason = "返工预算耗尽，保留审片异议"
        if reason:
            t.ledger.event("repairBlocked", "review", "director",
                           dict(key=key, request=request, reason=reason, remaining=budget, order=order,
                                assembly=old, nextStep="new evidence or reassign" if previous else "director arbitration"))
            return False
        db.execute("insert into repair_attempts values(?,?,?,?,?,?)",
                   (key,time.time(),old,J(order),"running",J(budget)))
        t.ledger.event("repairStarted","review",target,
                       dict(key=key, request=request, remaining=budget, order=order, assembly=old))
    state = "interrupted"
    try:
        changed = await revise(t, order)
        state = "changed" if changed else "noProgress"
        return changed
    except costs.Halt:
        state = "billingBlocked"
        raise
    finally:
        with db:
            detail = dict(key=key, request=request, state=state, remaining=allowance(db), previous=old,
                          versions={scope: t.ledger.head(scope) for scope in
                                    ("take", "cut", "typeMap", "cameraRepair", "scene."+str(scene["id"]),
                                     "mixA", "mixB", "understanding", "position")})
            db.execute("update repair_attempts set state=?,detail=? where identity=?",
                       (state, J(detail), key))
            t.ledger.event("repairResult", target, "director", detail)
