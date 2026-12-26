"""Run a separate targeted capability test. Cannot feed the cold creative run."""

import os, sys, shutil
from pathlib import Path

base = Path(os.environ["LK_FILMS"])
os.environ["LK_FILMS"] = str(base / "_qualification")
from record import *
from discover import contracts, sourcepack


async def test(repo, objective):
    f = area(repo)
    f.mkdir(parents=True, exist_ok=True)
    for k in ["source.json", "app.tgz", "build.json", "lock.json"]:
        if not (f / k).exists():
            shutil.copyfile(base / f.name / k, f / k)
    t = Project(repo)
    try:
        t.store("test-goal.md", objective)
        facts = await t.draft(
            "facts.md",
            "research",
            "这次只做独立工程核验。查阅原前端真实源码，给出路由和API路径、字段及响应格式，严格围绕这个业务验收目标："
            + objective
            + sourcepack(t)[:11500],
            7,
        )
        t.ledger.put("facts", facts, ["source"])
        await contracts(t)
        if (f / "inspect.json").exists() and not (f / "recipe.json").exists():
            a = load(f / "inspect.json")
            await mock(
                t,
                "上版出现以下问题。模拟登录统一采用本地测试身份，不要要求必须携带 token，保证目标场景导航成功，仍按实际组件校验业务状态。请逐项核对用户对象顶层和分页响应，不能随意包装 data。根据以下最新运行结果修复。"
                + J(trimlog(a["traffic"]))
                + a["latest"]["state"]["text"][-630:],
            )
        else:
            await mock(t)
    finally:
        await t.closeall()
    await shoot(repo)
    from proof import run

    await run(repo)


if __name__ == "__main__":
    asyncio.run(test(*sys.argv[1:]))
