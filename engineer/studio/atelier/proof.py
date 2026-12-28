"""Verify identity in API snapshots and UI rows. Generate a clean paired counterfactual."""

from remedy import *


def objects(x):
    if isinstance(x, list):
        for y in x:
            yield from objects(y)
    elif isinstance(x, dict):
        yield x
        for y in x.values():
            yield from objects(y)


def successful(request):
    if not 200 <= request["status"] < 300:
        return False
    result = request.get("result")
    if not isinstance(result, dict):
        return True
    return (result.get("success", True) is True and not result.get("error")
            and str(result.get("errno", 0)) == "0"
            and str(result.get("code", 0)) in ("0", "200", "201", "204"))


def same(a, b):
    return type(a) is type(b) and a == b


def unique_rows(request, key):
    index = {}
    for row in objects(request["result"]):
        value = row.get(key)
        if type(value) in (str, int) and value != "":
            index[value] = row if value not in index else None
    return index


def changes(e):
    rows = e["requests"]
    out = []
    for i, write in enumerate(rows):
        if write["method"] not in ("PUT", "POST", "PATCH") or not successful(write):
            continue
        for body in objects(write["body"]):
            for key, identity in body.items():
                if not key.lower().endswith("id") or type(identity) not in (str, int):
                    continue
                # Only the nearest baseline and final read on each endpoint count.
                before = {}
                after = {}
                for j, r in enumerate(rows):
                    if r["method"] == "GET":
                        (before if j < i else after)[r["path"]] = r
                    elif j < i and any(same(o.get(key), identity)
                                       for o in objects(r.get("body"))):
                        before.clear()
                    elif j > i and any(same(o.get(key), identity)
                                       for o in objects(r.get("body"))):
                        after.clear()
                        break
                for path in sorted(before.keys() & after.keys()):
                    v, u = before[path], after[path]
                    if not (successful(v) and successful(u)
                            and v["ts"] < write["ts"] < u["ts"]):
                        continue
                    old, new = unique_rows(v, key), unique_rows(u, key)
                    a, b = old.get(identity), new.get(identity)
                    if not a or not b:
                        continue
                    controls = {}
                    for prior in rows[:i]:
                        if (prior["method"] == "GET" and prior["path"] == path
                                and successful(prior) and prior["ts"] <= v["ts"]):
                            controls.update(unique_rows(prior, key))
                    ctrl = next((row for k, row in controls.items()
                                 if k != identity and row and J(row) == J(new.get(k))), None)
                    if not ctrl:
                        continue
                    for field in sorted(a.keys() & body.keys() & b.keys()):
                        if (field == key or type(a[field]) not in (bool, str, int)
                                or type(body[field]) is not type(a[field])
                                or same(a[field], body[field])
                                or not same(b[field], body[field])):
                            continue
                        out.append(dict(key=key, id=identity, field=field,
                            old=a[field], new=b[field], control=ctrl[key],
                            row=a, other=ctrl, write=write["path"], read=path,
                            prior=v["ts"], stamp=write["ts"], again=u["ts"]))
    if not out:
        raise ValueError("No unique read/write/read with stable control")
    return out


def verify(f, recipe):
    e = load(f / "evidence.json")
    timing = load(f / "time.json")
    p = max(changes(e), key=lambda c: c["again"])
    events = timing["events"]
    times = [x["time"] + timing["start"] for x in events if "view" in x]
    marker = next(
        x["time"] + timing["start"]
        for x in events
        if x.get("input", {}).get("op") == "reload"
    )

    def rows(i):
        vs = e["views"][i]
        result = {}
        for tag, text, x, y, w, h in vs["nodes"]:
            if tag in ("DIV", "SPAN") and text:
                result.setdefault(round(y), []).append(text)
        return list(result.values())

    def group(i, record):
        tokens = {
            str(x)
            for x in record.values()
            if type(x) in (str, int) and len(str(x)) >= 2
        }
        return max(rows(i), key=lambda r: len(set(r) & tokens), default=[])

    c = recipe["cancelStep"]
    before, negative, after = [group(i, p["row"]) for i in (recipe["focus"] - 1, c, -1)]
    finalOther = group(-1, p["other"])
    other = [
        next(
            (
                group(i, p["other"])
                for i in range(recipe["focus"])
                if group(i, p["other"]) == finalOther
            ),
            [],
        ),
        finalOther,
    ]
    diff = [(i, x, y) for i, (x, y) in enumerate(zip(before, after)) if x != y]
    checks = dict(
        cancel=bool(before and before == negative and p["stamp"] > times[c]),
        changed=bool(before and after and diff),
        control=bool(other[0] and other[0] == other[1] and other[0] != before),
        writeOnce=sum(
            x["path"] == p["write"] and x["method"] in ("POST", "PUT", "PATCH")
            for x in e["requests"]
        )
        == 1,
        readBack=p["again"] > marker > p["stamp"],
        noErrors=not problems(e),
    )
    if checks["changed"] and not isinstance(p["old"], bool):
        checks["changed"] = any(
            str(p["old"]) in a and str(p["new"]) in b for i, a, b in diff
        )
    proof = dict(
        identity=p,
        prior=before,
        cancelled=negative,
        result=after,
        control=other,
        delta=diff,
        checks=checks,
        hash=sha(f / "operation.mp4"),
    )
    save(f / "proof.json", proof)
    print(f.name, checks, diff[:2], flush=True)
    return proof


async def plan_again(t):
    f = t.path
    if (f / "take.json").exists():
        take = load(f / "take.json")
        if (f / "master/evidence.json").exists() and not (
            f / "master/proof.json"
        ).exists():
            orig = load(f / "recipe.json")
            seq = [x for a in orig["actions"] for x in a]
            g = take["actions"][take["focus"]][0]
            idx = seq.index(g)
            if idx > take["focus"]:
                archive = f / ("superseded-" + digest(take)[:10])
                archive.mkdir(exist_ok=True)
                (f / "master").rename(archive / "master")
                (f / "take.json").rename(archive / "take.json")
                take["actions"] = [[x] for x in seq[:idx]] + take["actions"][
                    take["focus"] :
                ]
                diff = idx - take["focus"]
                for k in ["focus", "capture", "cancelStep"]:
                    take[k] += diff
                save(f / "take.json", take)
        return take
    original = load(f / "recipe.json")
    e = load(f / "first/evidence.json")
    actions = original["actions"]
    for c, g in enumerate(actions):
        if any(
            x["op"] == "button"
            and re.search(
                "取消|返回|关闭|cancel", x.get("text", "").replace(" ", ""), re.I
            )
            for x in g
        ):
            edit = next(
                (
                    i
                    for i in range(c - 1, -1, -1)
                    if actions[i] and actions[i][0]["op"] == "click"
                ),
                None,
            )
            if (
                edit is not None
                and edit < c - 1
                and c + 1 < len(actions)
                and actions[edit][0].get("x") == actions[c + 1][0].get("x")
            ):
                candidate = dict(original, cancelStep=c, focus=edit, capture=c + 1)
                try:
                    if all(
                        all(verify(f / k, candidate)["checks"].values())
                        for k in ["first", "repeat"]
                    ):
                        save(f / "take.json", candidate)
                        return candidate
                except (ValueError, IndexError, StopIteration):
                    pass
    if any(
        len(g) > 1
        and any(x["op"] == "fill" for x in g)
        and any(x["op"] == "click" for x in g)
        for g in actions
    ) or any(x["op"] == "button" for g in actions for x in g):
        flat = [x for g in actions for x in g]
        ids = []
        idx = 0
        for i, g in enumerate(actions):
            ids.append(
                [
                    i,
                    str(original["history"][i][1])[:94]
                    if i < len(original["history"])
                    else "",
                    [
                        [
                            idx + j,
                            x["op"],
                            x.get("text", "")[:20],
                            x.get("x"),
                            x.get("y"),
                        ]
                        for j, x in enumerate(g)
                    ],
                    [
                        [x[1], x[2], x[3]]
                        for x in e["views"][i]["nodes"]
                        if x[0] == "BUTTON" and re.search("取|确", x[1])
                    ],
                ]
            )
            idx += len(g)
        prompt = (
            "从实际已执行原子动作中选择下次拍摄的动作编号（各动作数组第一项，切勿用组序号），让状态从初始记录改变一次。原始视频可能先改了又改回去了，仅使用首次成功修改之前的动作，取消按钮可以借用第二次打开同一弹框时的坐标。只返回 JSON，prefix数组选从登录直到目标列表含必要搜索步骤，edit数组包括打开弹窗和修改值，不能含确认按钮，cancel是取消按钮的真实中心坐标[x,y]，finish数组仅选提交确认和必要的返回完整列表操作，刷新将自动追加。会自动先试编辑和取消，再次编辑和提交。"
            + J(ids)
        )
        a = parsed(await t.ask("builder", prompt, "review", turns=1))

        def seq(k):
            return [[flat[j]] for j in a[k] if flat[j]["op"] != "reload"]

        edit = seq("edit")
        start = flat.index(edit[0][0])
        prefix = [[x] for x in flat[:start]]
        assert len(edit) > 1 and edit[0][0]["op"] in ("click", "button")
        cancelButton = next(
            (
                z
                for z in flat
                if z["op"] == "button"
                and re.search(
                    "取消|返回|关闭|cancel", z.get("text", "").replace(" ", ""), re.I
                )
            ),
            None,
        )
        p = dict(
            original,
            actions=prefix
            + edit
            + [[cancelButton or dict(op="click", x=a["cancel"][0], y=a["cancel"][1])]]
            + edit
            + seq("finish")
            + [[dict(op="reload")]],
            focus=len(prefix),
            cancelStep=len(prefix) + len(edit),
            capture=len(prefix) + len(edit) + 1,
        )
        save(f / "take.json", p)
        return p
    logs = []
    for i, g in enumerate(actions):
        view = e["views"][i]
        logs.append(
            [
                i,
                [(a["op"], a.get("x"), a.get("y")) for a in g],
                view["text"][-145:],
                [
                    (n[1], n[2], n[3])
                    for n in view["nodes"]
                    if n[0] == "BUTTON" and re.search("取消|返回|关闭", n[1])
                ],
            ]
        )
    prompt = (
        """你是负责补拍的工程师。已成功保存的操作里混入多余尝试，要用相同原生动作，构造两次一致的编辑，先改再取消，再改再提交，最后刷新。根据实际记录选组索引(0起算)，只输出 JSON。prefix是登录到目标列表的必要组索引数组，edit是点击编辑打开最终提交的那一行到完成表单修改为止的组索引数组，不含确定，cancel为弹窗取消按钮真实中心坐标[x,y]，finish是点击确定直到刷新读回的组索引数组。不要选其他行。坐标必须来自同一弹窗可见的控件。"""
        + J(logs)
        + "\n步骤备注："
        + J([x[:2] for x in original["history"]])
        + "\n读回数据库对比："
        + J(changes(e)[0])[:620]
    )
    a = parsed(await t.ask("builder", prompt, "review", turns=1))

    def take(name):
        return [actions[i] for i in a[name]]

    pre = take("prefix")
    edit = take("edit")
    cancel = [dict(op="click", x=a["cancel"][0], y=a["cancel"][1])]
    seq = pre + edit + [cancel] + edit + take("finish")
    p = dict(
        original,
        actions=seq,
        focus=len(pre),
        cancelStep=len(pre) + len(edit),
        capture=len(pre) + len(edit) + 1,
    )
    save(f / "take.json", p)
    return p


async def clean_take(t):
    l = t.ledger
    f = t.path
    e = load(f / "first/evidence.json")
    if (
        problems(e)
        and not (f / "take.json").exists()
        and not list(f.glob("service-*.py"))
    ):
        await recover(t, e)
    plan = await plan_again(t)
    l.put("recipe", plan, ["service"])
    for k in ["master", "safety"]:
        out = f / k
        if not (out / "measure.json").exists():
            prior = f / ("first" if k == "master" else "repeat")
            if (
                (prior / "proof.json").exists()
                and load(f / "recipe.json")["actions"] == plan["actions"]
                and all(load(prior / "proof.json")["checks"].values())
            ):
                import shutil

                out.mkdir(exist_ok=True)
                for item in [
                    "time.json",
                    "video.bin",
                    "operation.mp4",
                    "measure.json",
                    "evidence.json",
                ]:
                    shutil.copy2(prior / item, out / item)
            elif (out / "evidence.json").exists():
                encode(out)
            else:
                await asyncio.to_thread(replay, f, plan, k)
        proof = verify(out, plan)
        l.put(k, proof, ["recipe"])
        if not all(proof["checks"].values()):
            with l.db:
                l.event(
                    "finding",
                    "review",
                    "builder",
                    dict(scope=k, checks=proof["checks"]),
                )
            raise ValueError("retake required " + k)
    l.put("first", load(f / "master/proof.json"), ["master", "safety"])


async def run(r):
    t = Project(r)
    try:
        await clean_take(t)
    finally:
        await t.closeall()


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))
