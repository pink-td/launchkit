from record import *


def problems(e):
    rows = e.get("requests", e.get("traffic", []))
    bad = [r for r in rows if r.get("status", 200) >= 400]
    views = e.get("views") or [e["latest"]["state"]]
    msg = list(
        dict.fromkeys(
            x
            for v in views
            for x in v["text"].splitlines()
            if re.search(
                r"TypeError|连接超时|服务器异常|系统错误|登录失败|undefined|访问错误|请求失败",
                x,
            )
        )
    )
    return (
        ""
        if not bad and not msg
        else "原生页面报错："
        + J(msg)
        + "，未适配的请求："
        + J(bad)[:850]
        + "。已知请求："
        + J(trimlog(rows))
        + "请读取实际调用的源码，特别核对顶层字段和 data 包裹，不能无依据返回成功，必须保留原有演示数据和列表次序、凭据、id、菜单，修复缺失契约。"
    )


async def recover(t, e):
    reason = problems(e)
    if not reason:
        return
    t.store(
        "service-" + digest(t.text("service.py"))[:12] + ".py", t.text("service.py")
    )
    await mock(t, reason)


async def main(r):
    t = Project(r)
    try:
        await recover(t, load(t.path / "inspect.json"))
    finally:
        await t.closeall()


async def project_fields(t, report):
    rows = report["traffic"]
    src = "\n".join(
        t.read(k)
        for k in t.files
        if re.search(r"(store/modules/user|views/login|utils/request)\.(vue|js|ts)$", k)
    )
    opts = {}
    for r in rows:
        if type(r["result"]) == dict:
            opts[r["path"]] = [k for k, v in r["result"].items() if isinstance(v, dict)]
    opts = {k: v for k, v in opts.items() if v}
    if not opts:
        return False
    prompt = (
        "专门核对真实组件响应体路径。前端直接读取 res.xxx，而实测返回为 res.data.xxx 时，必须把该接口 data 对象提升到顶层以满足组件要求。保留本来就读 res.data 的接口。返回 JSON，key 为需要修改的路径，值为要提升的包装字段名。只输出映射。可选项 "
        + J(opts)
        + "\n实测"
        + J(rows)[:2100]
        + "\n"
        + src[:12500]
        + "\n异常"
        + problems(report)[:500]
    )
    a = parsed(await t.ask("builder", prompt, "review", turns=1))
    mapping = {k: v for k, v in a.items() if v in opts.get(k, [])}
    if not mapping:
        return False
    save(t.path / "projection.json", mapping)
    t.ledger.put(
        "service", dict(source=t.text("service.py"), projection=mapping), ["contract"]
    )
    return True


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
