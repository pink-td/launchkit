"""Actors choose collaborators, own briefs and accept/reject evidence via a durable inbox."""

from hub import *
import dataclasses


def table(t):
    l = t.ledger
    return [
        dict(j)
        for j in l.db.execute(
            "select id,src,dst,goal,state,answer,base from jobs order by id"
        )
    ]


def material(t):
    f = t.path
    return "\n".join(
        [
            t.text("pitch.md")[:900],
            t.text("contract.md")[:950],
            t.text("recipe.json")[:2000],
            J(load(f / "master/proof.json"))[:1200],
        ]
    )


def notes(t):
    return "\n".join(
        "%s→%s %s" % (x["dst"], x["src"], x["answer"][:460])
        for x in table(t)
        if x["state"] == "accepted"
    )[-6200:]


async def room(t, scope, requests):
    l = t.ledger
    base = l.head(scope)
    if not base:
        raise ValueError("missing " + scope)
    for src, dst, goal in requests:
        l.intent(src, dst, goal, base)

    async def handle(j):
        w, s = j["dst"], j["src"]
        prompt = (
            "你是有决策权的创作团队成员。只依据证据。"
            + material(t)
            + "\n其他人的提案："
            + notes(t)
            + "\n来自"
            + s
            + "的任务："
            + j["goal"]
            + """
用 JSON 返回 {"decision":"你的独立决定与可检验交付，180字内","delegate":[{"role":"角色名","goal":"尚未解决、确实需要此人完成的具体工作"}]}。可直接委派给 research marketing director builder motion music review。只有真有具体阻塞才委派，已有答案不再委派。涉及模拟服务仅证明原界面和本地读回。"""
        )
        try:
            raw = await t.ask(w, prompt, s, turns=1)
            a = parsed(raw)
            result = str(a["decision"])
            l.deliver(j, result)
        except Exception as e:
            with l.db:
                l.db.execute(
                    "update jobs set state=case when attempt>=2 then 'blocked' else 'ready' end where id=? and lease=?",
                    (j["id"], j["lease"]),
                )
                l.event("fault", w, s, dict(id=j["id"], reason=str(e)[:180]))
            return
        for ask in (a.get("delegate") or [])[:2]:
            if isinstance(ask, dict):
                l.intent(
                    w,
                    str(ask.get("role")),
                    str(ask.get("goal", "")),
                    base,
                    [j["id"]],
                    limit=14 if scope == "pitch" else 28,
                )

    async def receive(j):
        w = j["src"]
        if w == "runtime":
            ok, why = True, "received"
        else:
            reply = await t.ask(
                w,
                material(t)
                + "\n你发出的任务："
                + j["goal"]
                + "\n答复："
                + j["answer"]
                + '\n用 JSON {"ok":true,"reason":"采纳原因或具体需纠正处","fix":"拒绝时的修改任务"}。尚待拍摄不影响可执行提案通过。',
                j["dst"],
                turns=1,
            )
            try:
                a = parsed(reply)
                ok = a.get("ok") is True
                why = str(a["reason"])
            except Exception:
                ok, why, a = False, "无法核对", {}
        l.review(j["id"], w, ok, why)
        if not ok and a.get("fix"):
            l.intent(w, j["dst"], str(a["fix"]), j["base"])
        with l.db:
            l.db.execute(
                "update events set seen=1 where kind='produced' and dst=? and json_extract(body,'$.id')=?",
                (w, j["id"]),
            )

    pending = set()
    while True:
        for w in roles:
            while True:
                m = l.dispatch(w)
                if not m:
                    break
                if m["kind"] in [
                    "finding",
                    "produced",
                    "fault",
                    "rejected",
                    "deferred",
                    "pickupVerified",
                ]:
                    t.memo[w].append([m["src"], m["body"][:920]])
                l.ack(m)
        busy = {i.number for i in pending}
        for j in table(t):
            if j["state"] == "produced" and j["id"] not in busy:
                h = asyncio.create_task(receive(j))
                h.number = j["id"]
                pending.add(h)
        for w in roles:
            j = l.claim(w)
            if j:
                h = asyncio.create_task(handle(j))
                h.number = j["id"]
                pending.add(h)
        if not pending:
            break
        done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
        for x in done:
            x.result()
    with l.db:
        l.db.execute(
            "update jobs set state='blocked' where state='ready' and id in (select child from deps join jobs on parent=jobs.id where jobs.state='blocked')"
        )
        l.event(
            "settled",
            "runtime",
            "director",
            dict(
                scope=scope,
                stats=[
                    tuple(x)
                    for x in l.db.execute(
                        "select state,count(*) from jobs group by state"
                    )
                ],
            ),
        )
    if not any(x["base"] == base and x["state"] == "accepted" for x in table(t)):
        raise RuntimeError("no accepted proposal")
    l.put("room/" + scope, notes(t), [scope])


async def pre(t):
    await room(
        t,
        "pitch",
        [
            (
                "director",
                "builder",
                "请明确能从哪个状态拍到哪种变化，失败后如何修改主张，给动效师操作锚点。",
            ),
            (
                "builder",
                "director",
                "选定拍摄优先级，以及一件贯穿全片的业务对象。把需要重拍的条件直接告诉我。",
            ),
            (
                "director",
                "music",
                "设计两套对比鲜明的原创音乐走向和节拍留白，明确跟随哪些真实动作。",
            ),
            (
                "music",
                "motion",
                "主角、响应和声音如何互相衔接？给出可拍摄的画面调度和创意转场。",
            ),
        ],
    )


async def post(t):
    await room(
        t,
        "first",
        [
            (
                "director",
                "review",
                "根据实际操作指出不可宣传的断言，检查镜头中的结果如何被看懂。",
            ),
            (
                "motion",
                "builder",
                "逐条核实关键动作来源、取景范围、读回和原生交互的限制。",
            ),
            (
                "builder",
                "director",
                "请对照实际素材修订原宣传故事，放弃未证明的承诺，写出新的故事与视觉落点。",
            ),
            (
                "director",
                "marketing",
                "用一个与实际记录内容直接相关的日常问题开场，提炼无需解释的短文案。",
            ),
        ],
    )


async def run(r):
    t = Project(r)
    try:
        await pre(t)
        print(r, len(table(t)))
    finally:
        await t.closeall()


if __name__ == "__main__":

    async def main():
        await asyncio.gather(*(run(r) for r in sys.argv[1:]))

    asyncio.run(main())
