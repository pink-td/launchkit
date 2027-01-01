"""Stateful B route. Rehearse against the original frontend, then shoot on a new guest."""
import capture_scope

from record import *
from build import prepare, build, module_id
from discover import sourcepack
from state_replay import restore, environment, assertions, detail


async def tour(t, v, brief):
    state = await asyncio.to_thread(op, v, "init")
    history = []
    for turn in range(24):
        report = J(trimlog(traffic(v))[-9:])[-1700:]
        task = (
            """执行导演的场景需求，不要固定为单字段编辑。只能操作隔离机中当前真实前端与演示服务。先根据可见状态验证入口、必要时演示账号登录，排练核心任务。操作必须有明确结果。涉及列表修改时，先让目标与一条对照记录同屏，打开并修改后取消，核对未变，再对同一记录重做相同步骤并提交，等待列表结果可辨，再 reload 核对同一身份及对照。禁止执行脚本或改DOM。返回JSON {"note":"看到的变化","actions":[{"op":"click","x":整数,"y":整数}]}。支持click/fill(加text)/key(text)/button(text)/scroll/drag(增加x2,y2)/reload/goto(route本地相对路径)。视图1536x864。页面变化等下一轮观察。结束给 {"done":true,"result":"可见结果和限制"}，服务缺陷给 {"repair":"具体证据"}。"""
            + capture_scope.assignment(brief,3400)
            + " 服务摘要 "
            + t.text("service.py")[:2100]
            + "历史"
            + J(history)[-1600:]
            + "状态"
            + summary(state)
            + "流量"
            + report
        )
        a = parsed(await t.ask("builder", task, "director", turns=1))
        if a.get("repair"):
            raise ValueError(str(a["repair"])[:530] + report)
        if a.get("done") and any(
            x["op"] in ["click", "fill", "drag", "button", "key"] for x in history
        ):
            return dict(actions=history, conclusion=a.get("result", ""))
        for x in a.get("actions", [])[:6]:
            if x.get("op") not in (
                "goto",
                "click",
                "button",
                "fill",
                "key",
                "scroll",
                "drag",
                "reload",
                "wait",
            ):
                continue
            try:
                state = await asyncio.to_thread(op, v, "step", actions=[x])
                history.extend(state["actions"])
            except ValueError:
                state = await asyncio.to_thread(op, v, "step", actions=[])
                break
    raise ValueError("incomplete rehearsal " + report)


def state_proof(rows):
    from proof import changes

    try:
        hits = changes(dict(requests=rows))
    except (KeyError, ValueError, IndexError, TypeError):
        hits = []
    return dict(
        readWriteRead=bool(hits),
        transitions=[{k: v for k, v in h.items() if k not in ("row", "other")}
                     for h in hits],
        fields=sorted({h["field"] for h in hits}),
        limits="只证明模拟服务的记录读写读，取消、刷新和界面仍需独立核实"
        if hits
        else "仅界面交互，未核实写入及读回",
    )


def film_b(t, name, recipe):
    f = t.path / name
    env = environment(t.path)
    if recipe.get("environment", env) != env:
        raise ValueError("B environment changed before replay")
    f.mkdir(exist_ok=False)
    with vm(1460) as v:
        deploy(v, t.path)
        state = op(v, "init")
        op(v, "startCamera")
        views = [state["state"]]
        try:
            for x in recipe["actions"]:
                state = op(v, "step", actions=[x])
                views.append(state["state"])
        finally:
            op(v, "stopCamera")
        for key in ["time.json", "video.bin"]:
            pull(v, key, f / key, 185000000)
        rows = traffic(v)
    if not rows or not any(200 <= int(r["status"]) < 300 for r in rows):
        raise ValueError("no service response")
    checks = state_proof(rows)
    expected = assertions(checks)
    if environment(t.path) != env or recipe.get("assertions", expected) != expected:
        raise ValueError("B replay environment or state transition mismatch")
    save(f / "recipe.json", dict(recipe, environment=env, assertions=expected))
    save(f / "evidence.json", dict(views=views, requests=rows, checks=checks))
    encode(f)
    from evidence_bundle import transitions
    matched, gaps = transitions(load(f/"evidence.json"),load(f/"time.json"))
    return dict(
        stateEvidence=dict(verifiedSource=matched,gaps=gaps),
        folder=name,
        mode="stateful",
        module=env["module"],
        sourceHash=env["source"],
        briefHash=recipe.get("briefHash"),
        detail=detail(f, views, expected[-1]) if recipe.get("resultDetail") else None,
        recipeHash=sha(f / "recipe.json"),
        viewHash=sha(f / "evidence.json"),
        measure=load(f / "measure.json"),
        raw=sha(f / "video.bin"),
        events=sha(f / "time.json"),
        notes=recipe["conclusion"],
        route=dict(
            path="B",
            proof=checks,
            boundary="原始前端与本地模拟服务，不能证明生产后端行为、权限、性能或持久化",
        ),
    )


async def model_service(t, crew, brief):
    """Keep a verified contract when a separate compile or rehearsal is interrupted."""
    from costs import task_scope
    facts=J(crew.snapshot("understanding"))
    identity=digest([t.info,brief,facts,sha(HERE/"discover.py"),sha(HERE/"location_unit.py")])
    contract=t.path/"contract.md"
    stamp=t.path/"service-input.json"
    cache=load(stamp)
    t.store("facts.md",facts)
    t.store("shoot-brief.md",brief)
    original=task_scope.get()
    scope=task_scope.set(original+"/contract")
    try:
        if cache.get("input")==identity and contract.is_file() and sha(contract)==cache.get("contract"):
            req=t.text("contract.md")
        else:
            req=await t.ask("builder",
                "查阅原前端真实调用与后端契约，根据操作目标设计有状态模拟协议。列出认证、路由、数据结构、请求响应、异常与关联状态。仅在本地演示。"
                "请将相关读取合并在一轮，已核对时直接交付。"+brief+sourcepack(t)[:8400],
                "director",turns=7)
            if not req.strip():
                raise ValueError("empty service contract")
            t.store("contract.md",req)
            save(stamp,dict(input=identity,contract=sha(contract)))
        t.ledger.put("contract",req,["source"])
    finally:
        task_scope.reset(scope)
    scope=task_scope.set(original+"/simulation")
    try:
        await mock(t,"根据实际场景生成数据和接口，关键状态必须可以通过页面读回。"
                   +capture_scope.assignment(brief,2100),initial=digest([identity,sha(contract)]))
    finally:
        task_scope.reset(scope)


async def stateful(crew, brief, source, spec, goal, module=None, revision=None):
    prior = crew.snapshot("take") or {}
    if prior.get("mode") == "stateful" and (not goal or goal.strip() == "追加结果特写"):
        try:
            recipe = await asyncio.to_thread(restore, crew.path, prior, source, spec)
        except (ValueError, KeyError, OSError):
            recipe = None
        if recipe and module and "::" in module and (
                not revision or recipe["environment"].get("client")!=revision):
            recipe = None
        if recipe and (module is None or module_id(load(crew.path/"build.json"))==module):
            order = dict(recipe, resultDetail=bool(goal))
            try:
                return await asyncio.to_thread(film_b, crew, "raw-" + digest(time.time_ns())[:14], order)
            except (ValueError, KeyError) as exc:
                crew.note("builder", "director", "replayGap", dict(reason=str(exc)[:300]))
                # Rehearse only the changed actions against the existing service.
                with vm(1440) as v:
                    deploy(v, crew.path)
                    patch = await tour(crew, v, brief + " 仅修复差异 " + str(exc)[:300]
                                       + J([x["op"] for x in recipe["actions"]]))
                return await asyncio.to_thread(film_b, crew, "raw-" + digest(time.time_ns())[:14],
                                               dict(order, **patch))
    info = await asyncio.to_thread(prepare, crew.repo, module)
    if revision and info["client"]["hash"]!=revision:
        raise ValueError("frontend changed since scope selection")
    if info["source"]["hash"] != source:
        raise ValueError("source changed before B build")
    t = Project(crew.repo)
    t.llm = crew.llm
    try:

        async def web():
            await asyncio.to_thread(build, crew.repo, module)

        for x in await asyncio.gather(web(), model_service(t,crew,brief), return_exceptions=True):
            if isinstance(x, Exception):
                raise x
        for i in range(3):
            failed_rows=[]
            try:
                with vm(1440) as v:
                    deploy(v, t.path)
                    try:
                        recipe = await tour(t, v, brief)
                    except (KeyError,ValueError):
                        failed_rows=traffic(v)
                        raise
                return await asyncio.to_thread(
                    film_b, t, "raw-" + digest(time.time_ns())[:14], dict(recipe, briefHash=spec)
                )
            except (KeyError, ValueError) as exc:
                if i == 2:
                    raise
                from simulation_transport import repair
                if i==0 and failed_rows and await repair(t,failed_rows):
                    continue
                await mock(t, str(exc)[:1700])
    finally:
        await t.closeall()
