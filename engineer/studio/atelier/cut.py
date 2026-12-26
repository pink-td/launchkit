"""Fact-checked picture pass, explicitly submitted to director after first motion preview."""

from finish import *


async def copy_review(t, a):
    f = t.path
    if (f / "approved.json").exists():
        return load(f / "approved.json")
    p = load(f / "master/proof.json")
    issue = "只能证明后台编辑前后，不能声称任何用户端效果、实际排名、访问策略生效或后台算法成功。只宣传能通过实际操作验证的卖点。"
    qa = await t.ask(
        "review",
        issue
        + "严格批判现有宣传，给出需纠正的文案。回复150字以内。"
        + J(p)[:1450]
        + J(a)[:860],
        "director",
        turns=1,
    )
    l = t.ledger
    with l.db:
        l.event(
            "finding", "review", "director", dict(base=l.head("approved"), reason=qa)
        )
    task = (
        issue
        + "审片发现："
        + qa
        + "\n实际证据"
        + J(p)[:1700]
        + """
只输出 JSON {"hook":"吸引人具体的开头提问，10字内","result":"准确而生动的结果短句，10字内","confirm":"10字内用普通人能听懂的话写明改了什么，避免Y/N等技术术语","category":"6字以内，明确这是哪种管理工具","motif":"一个贴合主题、具有张力的平面设计物象，不画开关，不要做模型，讲明如何冲入屏幕再变为结果","token":"演示中特别值得放大为主视觉的原词或单个字母，5字以内","primary":"十六进制#颜色","accent":"十六进制#颜色"}。
所有句子都要紧扣真实字段在产品中的价值，像一个具体的人在说话。避免空泛口号和技术解释。重点是拍商业产品，不能超出证据范围。禁止鼓励降低安全性。不要给用户承诺外部效果。采用大胆鲜艳、有高级感、对比强的印刷色和光影颜色，不要暗蓝渐变。"""
    )
    rev = parsed(await t.ask("director", task, "review", turns=1))
    for k in [
        "hook",
        "result",
        "confirm",
        "category",
        "token",
        "motif",
        "primary",
        "accent",
    ]:
        a[k] = str(rev[k])
    start = a["in"]
    stop = a["out"]
    ev = a["events"]
    ev[0]["time"] = round(start + min(1.09, (ev[1]["time"] - start) * 0.58), 4)
    # Use true PTS, with extra time for context, trim empty wait before reload.
    timecodes = (
        [(a["clips"][1][0], a["clips"][1][2])]
        + [
            (round(e["time"] * 30), raw["time"])
            for e, raw in zip(ev, a["evidence"]["events"])
        ]
        + [
            (
                a["clips"][1][1],
                min(
                    a["evidence"]["refresh"] - 0.1,
                    a["evidence"]["events"][-2]["time"] + 0.48,
                ),
            )
        ]
    )
    a["clips"] = (
        [a["clips"][0]]
        + [[i, j, ts, te] for (i, ts), (j, te) in zip(timecodes, timecodes[1:])]
        + [a["clips"][-1]]
    )
    a["beforeFocus"] = [795, ev[0]["y"], 1.46]
    save(f / "approved.json", a)
    return a


async def new_art(t, a, err=""):
    common = (HERE / "optics.js").read_text("utf8")
    data = {
        k: a[k]
        for k in (
            "brand",
            "hook",
            "result",
            "category",
            "token",
            "motif",
            "primary",
            "accent",
        )
    }
    task = (
        """你是平面视觉大师、动效设计师，来实现色彩大胆精美的商业软件广告。输出完整原创Canvas JavaScript代码，实现 function intro(u,t,d) 和 function outro(u,t,d)，不再写paint。两段分别为开场、结尾，中间已经有原界面的真实交互影片。每段独立，u是本段进度0~1，t是本段秒数，d是本段长度。每段都必须每帧完整覆盖1920x1080画布，从第一帧就有大体量的视觉重心。两段不要一个构图，禁止整个镜头只是静态文字加图标、悬浮小球或者晃动模型。这里要的是密集、有章法的二维动态设计，扑面而来的实体对象群，像高端时尚品牌动效，前景、远景、巨大字形、印刷品般的排版、饱满鲜艳的颜色、精致渐变材质、边缘高光、斜向流动的几何图案，可自由画复杂的矢量景观。与文案含义对应的物象要有强烈特征，在全画面尺度复制、聚合、分裂，体现用户面对的麻烦和解决后的利落变化。设计精准而简短的色彩骤变、爆发时刻和大胆的动势，主体不被字压着。全程背景参与变化。开场至少三个有因果的构图演变，有节奏地铺满整个屏幕，然后切到产品。
文案唯有 plan.hook、plan.token、plan.result、plan.brand 和 plan.category，禁止其他字和小标签，实际绑定变量。开场先用 kinetic 给出完整hook的高对比度巨型排版，清晰停留1.5秒，物象和token随后接力；结尾先让物象回归和结果文案以超大特写铺满，最后独立使用 wordmark 露出品牌，wordmark 是单独的干净落版，不能与其他内容重叠。每次只出现一句话，保证对比度和中文长度。注意库的参数，foil只在暗背景使用，kinetic 文字建议size=155。禁止做PPT卡片、弹窗、按钮、图表、手机和模拟界面。所有变换限于当前帧，无 DOM 无外部素材，无随机依赖，代码4000 tokens内。不要重定义工具，使用下列已提供全局函数：
"""
        + (HERE / "stage.js").read_text("utf8").split("function image(")[0]
        + common
        + "\n导演决定"
        + J(data)
        + "\n需要修复"
        + err
    )
    code = await t.ask("motion", task, "director", turns=1, code=True)
    return t.artifact("campaign.js", code)


async def publish(t):
    f = t.path
    l = t.ledger
    a = await copy_review(t, load(f / "locked.json"))
    print(t.repo, [a[k] for k in ["hook", "confirm", "result", "token"]], flush=True)
    l.put("pictureLock", a, ["approved"])
    code = t.text("campaign.js") or await new_art(t, a)
    path = f / "cut.js"
    for j in range(4):
        js = "\n".join(
            [(HERE / x).read_text("utf8") for x in ["lens.js", "optics.js"]] + [code]
        )
        try:
            logs = await asyncio.to_thread(
                project, f, a, js, "preview", "master", None, "review"
            )
            if sum(r["sigma"] < 3 for r in logs) > 2 or not any(
                a["brand"] in str(r["text"]) for r in logs
            ):
                raise ValueError("Missing brand or blank frames")
            break
        except Exception as exc:
            print(str(exc)[:240], flush=True)
            if j == 3:
                raise
            t.store("campaign-" + digest(code)[:10] + ".js", code)
            code = await new_art(t, a, str(exc)[:420])
    path.write_text(js, "utf8")
    l.put("composite", js, ["pictureLock"])
    print(t.repo, "preview ready", flush=True)
    # Re-fit Foley after the last editorial change.
    for v in "AB":
        await asyncio.to_thread(arrange, f, load(f / ("score" + v + ".json")), a, v)
        l.put(
            "audio" + v, sha(f / ("master" + v + ".wav")), ["pictureLock", "score" + v]
        )
    await asyncio.to_thread(project, f, a, js, "final", "master", None, "film")
    l.put("movie", sha(f / "film.mp4"), ["composite", "audio" + a["score"], "master"])


async def main(repo):
    t = Project(repo)
    try:
        await publish(t)
    finally:
        await t.closeall()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
