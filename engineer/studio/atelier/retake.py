"""Keep the technical re-shoot separate from the cold take. New clean worker and new PTS."""

from proof import *


async def refilm(t):
    f = t.path
    l = t.ledger
    rec = load(f / "take.json")
    if not l.head("first"):
        raise ValueError("no approval on footage")
    scope = "master"
    reason = (
        "提交后读回前原生页面可能正在跳转。多留一点真实反馈，给剪辑点足够的前后空间。"
    )
    with l.db:
        l.event(
            "finding",
            "review",
            "builder",
            dict(scope=scope, base=l.head(scope), reason=reason),
        )
    if not (f / "retake/measure.json").exists():
        reply = parsed(
            await t.ask(
                "builder",
                "根据真实动作序列和页面状态选择补拍时机。"
                + reason
                + '在原本的刷新前额外等待0.35至1.1秒，返回 JSON {"hold":秒数,"why":"原因"}'
                + J(load(f / "master/proof.json"))[:900],
                "motion",
                turns=1,
            )
        )
        rec["actions"] = [
            (
                [dict(op="wait", seconds=max(0.35, min(float(reply["hold"]), 1.1)))] + g
                if any(x["op"] == "reload" for x in g)
                else g
            )
            for g in rec["actions"]
        ]
        save(f / "pickup.json", rec)
        save(f / "retake-decision.json", reply)
        await asyncio.to_thread(replay, f, rec, "retake")
    p = verify(f / "retake", load(f / "pickup.json"))
    if not all(p["checks"].values()):
        raise ValueError("pickup unverified")
    l.put("retake", p, ["recipe"])
    with l.db:
        l.event(
            "pickupVerified",
            "builder",
            "motion",
            dict(before=l.head(scope), after=l.head("retake")),
        )


async def main(repo):
    t = Project(repo)
    try:
        await refilm(t)
    finally:
        await t.closeall()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
