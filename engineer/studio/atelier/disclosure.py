"""Describe recorded material independently of the route requested by the director."""
from hub import load, sha
from sequence import verified_mount, editorial_ids


LIMIT = {
    "A": "原模块或仓库示例，仅证明所示操作，未验证整套部署",
    "B": "原前端，后端与数据由本地服务模拟，未验证真实权限及持久化",
    "C": "仅作示意，不能据此断言产品交互或业务结果",
    "D": "原应用隔离运行，仅限已拍摄路径",
}


def origin(t, take, inspection):
    if not take.get("folder"):
        return "C", {}
    folder = t.path / take["folder"]
    recipe = load(folder / "recipe.json")
    mode = take.get("mode")
    if take.get("workOrder") and (mode=="component" or take.get("route",{}).get("path")=="A"
                                  or take.get("mount") or recipe.get("mount")):
        from showcase import original_sample
        if (sha(folder/"recipe.json")!=take.get("recipeHash") or not take.get("actionSources")
                or original_sample(t,recipe,take.get("raw"))!=take["actionSources"]):
            return "C", dict(replaced="无可核验的原页面和同仓脚本调用")
    if take.get("mount") or recipe.get("mount"):
        verified = verified_mount(t, take, recipe)
        if verified:
            return "A", dict(verified, replaced="同仓依赖包挂载" if verified["bundle"] else "仅启动示例页")
        return "C", dict(replaced="未核实的挂载壳")
    if not take.get("recipeHash") or sha(folder/"recipe.json") != take["recipeHash"]:
        return "C", dict(replaced="启动配方未核实")
    if mode == "stateful":
        env = recipe.get("environment") or {}
        if (env.get("source") and env["source"] == take.get("sourceHash") and env.get("app")
                and env.get("seed") and take["route"].get("proof",{}).get("readWriteRead")):
            return "B", dict(app=env["app"], seed=env["seed"], replaced="API、服务状态和演示数据")
        return "C", dict(replaced="模拟状态未核实")
    check = inspection.get("routeCheck") or {}
    if not isinstance(check, dict):
        return "C", {}
    entry = check.get("entry")
    actual = check.get("path")
    if (not isinstance(entry, str) or entry not in t.files or not recipe.get("commands")
            or actual != take.get("route", {}).get("path")):
        return "C", dict(replaced="未核实启动入口")
    if actual == "A" or (actual == "D" and mode == "exploration"
                         and not entry.lower().endswith((".md", ".rst"))
                         and not set(entry.lower().split("/")) & {"demo","demos","example","examples","sandbox"}):
        return actual, dict(entry=entry, recipe=take["recipeHash"],
                            replaced="无" if actual == "D" else "仅启动组件或示例")
    return "C", dict(replaced="未核实原应用运行")


def disclose(t, plan, shots, frames):
    take = t.snapshot("take") or {}
    inspection = t.snapshot("inspection") or {}
    assets = t.snapshot("assets") or dict(events=[])
    usable = set(editorial_ids(assets, inspection.get("usable", [])))
    events = {e["id"]: e for e in assets["events"]}
    route, support = origin(t, take, inspection)
    index = (t.snapshot("understanding") or {}).get("sourceIndex", [])
    sources = [r["path"] for r in index if isinstance(r, dict)
               and isinstance(r.get("path"), str) and r["path"] in t.files] if isinstance(index,list) else []
    repo = (t.snapshot("repository") or {}).get("hash")
    if not repo:
        repo = sha(t.src)
    if take.get("sourceHash") and repo != take["sourceHash"]:
        raise ValueError("capture belongs to another source revision")
    invocation = None
    if take.get("mode")=="invocation":
        import call_evidence
        from writers import filming_spec
        proof=take["invocation"]
        call_evidence.verify(proof,sha(t.src),filming_spec(t))
        invocation=call_evidence.summary(proof)
        if inspection.get("invocation")!=invocation:
            raise ValueError("unreviewed invocation record")
    recorded=False
    for scene, shot in zip(plan["scenes"], shots, strict=True):
        if shot["scene"] != scene["id"]:
            raise ValueError("scene attribution mismatch")
        live = [r for r in frames if scene["start"] <= r["i"] < scene["end"] and r["used"]]
        media = "graphics"
        if live:
            media = "video" if len({r.get("media") for r in live}) > 1 else "still"
        fragments = sorted({m["fragment"] for r in live for m in r.get("marks",[])
                            if isinstance(m,dict) and m.get("illustrative")})
        actual = route if live and not fragments else "C"
        verified = []
        if actual != "C" and media == "video":
            for clip in scene["events"]:
                eid = clip["id"]
                if eid not in usable or not events[eid].get("changed"):
                    continue
                samples = {r["media"] for r in live if clip["begin"] <= r["i"] < clip["stop"]}
                if len(samples) >= 2:
                    verified.append(dict(id=eid, op=events[eid]["op"]))
        shot["provenance"] = dict(requested=take.get("requestedRoute","unknown"),
            path=actual, media=media, verifiedActions=verified, boundary=LIMIT[actual],
            repository=repo, sources=sources, raw=take.get("raw") if live else None,
            scope=(dict(replaced="原帧裁片重新构图，仅作概念引子",
                        fragments=fragments, frame=scene["study"]["frame"],
                        source=support) if fragments else
                   support if live else dict(replaced="原创图形解释")))
        if "observedCall" in scene:
            item=scene["observedCall"]
            if (not invocation or live or scene["events"] or
                    call_evidence.binding(invocation,item["case"])!=item):
                raise ValueError("invocation cannot be attributed to this scene")
            recorded |= item["case"]=="positive"
            shot["provenance"].update(nonUI=dict(ref=item["ref"],case=item["case"],entry=item["entry"]),
                                      boundary="原始调用的图形解释，仅证明所列样本，非界面实拍")
    if invocation and not recorded:
        raise ValueError("missing illustrated invocation")
    paths = list(dict.fromkeys(s["provenance"]["path"] for s in shots))
    if invocation:
        return dict(path="C",paths=paths,evidenceKind="nonUI",invocation=invocation["ref"],
                    boundary="原始调用结果的图形解释，非界面实拍；仅限本次输入输出")
    return dict(path=paths[0] if len(paths)==1 else "mixed", paths=paths,
                boundary=" · ".join(LIMIT[k] for k in paths))
