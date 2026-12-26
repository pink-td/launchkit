"""Rehearse two creative directions. Preserve contrast and the reviewable timeline."""

from editfilm import *


def target(t, meta):
    p = t.path / "master"
    proof = load(p / "proof.json")
    nodes = load(p / "evidence.json")["views"][-1]["nodes"]
    rows = {}
    for n in nodes:
        if n[0] == "DIV" and n[1]:
            rows.setdefault(n[3], []).append(n)
    row = next(v for v in rows.values() if [x[1] for x in v] == proof["result"])
    return row[proof["delta"][0][0]][2:]


async def commission(t, scores, meta):
    f = t.path
    if (f / "locked.json").exists():
        return load(f / "locked.json")
    brief = """作为广告总导演，自行批准新一版剪辑。选择真正让第一次见到这个产品的人秒懂的表达，产品类别和名称必须出现，传达修改这个具体对象的用户利益。不要提本地读回、模拟、测试或未经演示的效果。用动词和具体名词，不能写流程说明。避免写任何字幕。唯一文案是一个像户外广告的大字创意，开场一句受众痛点，结束一句简洁结论，品牌落版。设计一个代表该业务的原创矢量主角，对象从开场的难题到落版发生一场有趣的因果变化。不要画假界面。要有强烈的品牌个性，极佳的构图和戏剧性的明暗色彩与节奏转折。想出两个大胆且根本不同的创意，用消费者眼光选择。输出 JSON
{"alternatives":["创意1","创意2"],"decision":"具体艺术方向，几何图形细节、材质、镜头设计","brand":"实际品牌名","category":"产品类别，8字以内","hook":"开场一句12字内","result":"结尾一句12字内","hero":"表达关键业务变化的具体主角形象与变形细节","primary":"#十六进制","accent":"#十六进制","score":"A或B","in":主操作开始秒,"out":主操作结束秒,"hold":操作后清晰展示结果秒数,"frames":全片帧数整数以30fps,"cues":[[秒数,"音效",0到0.6的力度],...]}。音效选 slide lift reverse drop sweep ping win switch press tick，不必加点击。自行根据内容决定15-120秒，禁止空等。in之前有创意开场，in到out是实际操作，全程不盖字，out到out+hold给结果，最后剩余时间给主角回归和品牌。抓紧节奏，UI时长不超过实际的1.8倍。配乐有两种选择，动作跟节拍配合。
"""
    delta = meta["refresh"] - meta["start"]
    info = J(
        dict(
            identity=t.repo,
            film=t.text("facts.md")[:650],
            before=meta["before"],
            after=meta["after"],
            change=meta["change"],
            field=meta["field"],
            seconds=delta,
            tracks=[(s["bpm"], s["concept"][:125]) for s in scores],
        )
    )
    task = (
        brief
        + info
        + "\n团队讨论（若和实际修改矛盾，以最终修改为准）"
        + notes(t)[-1350:]
        + "\n最终证据"
        + info
    )
    for i in range(5):
        try:
            a = parsed(await t.ask("director", task, "review", turns=1))
            n = int(a["frames"])
            j, k = [round(float(a[h]) * 30) for h in ["in", "out"]]
            assert (
                a["score"] in "AB"
                and 450 <= n <= 3600
                and j > 30
                and (n - k) / 30 - float(a["hold"]) > 1.2
                and 0.5 < (k - j) / 30 / delta < 1.86
            )
            start = meta["start"]
            stop = meta["refresh"] - 0.1
            a.update(
                frames=n,
                clips=[
                    [0, j, start, start],
                    [j, k, start, stop],
                    [k, n, meta["end"], meta["end"]],
                ],
                events=[
                    dict(
                        e,
                        time=round(
                            (j + (k - j) * (e["time"] - start) / (stop - start)) / 30, 4
                        ),
                    )
                    for e in meta["events"]
                    if e["time"] < stop
                ],
                hot=target(t, meta),
                evidence=meta,
            )
            save(f / "locked.json", a)
            return a
        except (ValueError, AssertionError, TypeError, KeyError):
            task += (
                "\n修正时长，需给开场和结尾各留足吸引人的运动图形空间。主操作时长应接近"
                + str(round(delta, 1))
                + "秒。"
            )
    raise ValueError("invalid creative timing")


async def art(t, a, issue=""):
    f = t.path
    b = {k: v for k, v in a.items() if k not in ("clips", "events", "evidence")}
    task = (
        """你是高级动态视觉设计师。创作两段有相同主角的广告艺术短片，交付可执行的 JavaScript（总长4500 tokens以内）。实现 intro(u,t,d) 和 outro(u,t,d)，分别对应广告开头和结尾，两段之间已有工程师剪好的原生交互实拍。u=各段归一进度0到1，t段内秒，d段长。画布1920×1080，开头和结尾都要铺满屏。你只负责两段。时间推进必须完整：每秒都有运动设计，形状、景深、动作衔接，有突然的推近和有意留白，避免缓慢漂移或从头至尾固定构图。画面主体像昂贵的品牌视觉识别系统，图形逐层生长、旋转、被拆解、沿透视轨道高速运动，在节奏重音时聚合。场景有光泽、高反差、精细边缘、有材质和设计语言的背景、连续变形的大幅画面切换，拒绝呆板扁平图标和漂浮卡片。让少量字也变成超级图形参与运动和转场。第一帧就要吸引人，不能从空白或黑屏淡入。
绝不模拟界面，不要小标签、参数、细字、注释性语言或字幕。唯一可用中文为 plan.hook、plan.result 和 plan.category，必须逐一出现，不得同时出现。用120-190px粗体清晰完整展示各句至少1秒，品牌落幅展示 plan.brand 显眼的大字和类别，结尾最后一帧保持。开场图形和文案有独立空间，禁止重叠或出界，保证对比。所有字用提供的type，限制宽度在1600以内。中文按每字1em预留宽度。主体图形占主要面积，要有具体独特细节，切忌元素粗糙。不要保守。时间函数独立，禁止全局可变状态，使用原生Canvas，可定义自己的高级几何辅助函数，勿重复已有常量；不要写 paint()，不用任何DOM、图片、外部资源、宏或无穷循环。这里是引擎已提供的函数，仅供调用：
"""
        + (HERE / "stage.js").read_text("utf8").split("function image(")[0]
        + "\n本片导演决定："
        + J(b)
        + "\n修正："
        + issue
    )
    code = await t.ask("motion", task, "director", turns=1, code=True)
    return t.artifact("graphics.js", code)


async def final(t):
    f = t.path
    l = t.ledger
    if not l.head("room/first"):
        await post(t)
    meta = facts(f)
    scores = await proposals(t)
    a = await commission(t, scores, meta)
    l.put("approved", a, ["room/first", "first", "score" + a["score"]])
    print(t.repo, a["frames"], a["brand"], a["hook"], a["result"], flush=True)
    d = f / "release"
    d.mkdir(exist_ok=True)

    async def sound():
        for v, s in zip("AB", scores):
            if not (d / ("master" + v + ".wav")).exists():
                await asyncio.to_thread(arrange, d, s, a, v)
            l.put(
                "mix" + v, sha(d / ("master" + v + ".wav")), ["approved", "score" + v]
            )

    music = asyncio.create_task(sound())
    g = t.text("graphics.js") or await art(t, a)
    for j in range(4):
        js = (HERE / "lens.js").read_text("utf8") + "\n" + g
        try:
            logs = await asyncio.to_thread(
                project, f, a, js, "preview", "master", None, "contact"
            )
            if sum(r["sigma"] < 3 for r in logs) > 2:
                raise ValueError("empty frames")
            if not any(a["brand"] in str(r["text"]) for r in logs):
                raise ValueError("brand absent")
            break
        except Exception as exc:
            print("revision", str(exc)[:240], flush=True)
            if j == 3:
                raise
            t.store("graphics-" + digest(g)[:10] + ".js", g)
            g = await art(t, a, str(exc)[:420])
    l.put("art", js, ["approved"])
    await music
    print("contact ready", t.repo, flush=True)
    # Two original soundtracks, same locked picture, selectable without a video re-encode.
    for v in ["A", "B"]:
        shutil.copyfile(d / ("master" + v + ".wav"), f / ("selected" + v + ".wav"))
    a = dict(a, track="selected")
    await asyncio.to_thread(project, f, a, js, "final", "master", None, "launch")
    l.put("export", sha(f / "launch.mp4"), ["art", "mix" + a["score"], "master"])


async def main(r):
    t = Project(r)
    try:
        await final(t)
    finally:
        await t.closeall()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
