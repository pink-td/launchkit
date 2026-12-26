"""Creative direction and programmable motion. No fixed grid, movie length or scene list."""

from projector import *
from collective import *
from audio_design import proposals, arrange


def facts(f, name="master"):
    p = load(f / name / "proof.json")
    if not all(p["checks"].values()):
        raise ValueError("unverified operation")
    plan = load(f / "take.json")
    a = load(f / name / "time.json")
    ti = [x for x in a["events"] if "input" in x]
    views = [e for e in a["events"] if "view" in e]
    at = sum(len(g) for g in plan["actions"][: plan["capture"]])
    points = [
        dict(
            time=i["time"],
            op=i["input"]["op"],
            **{k: i["input"][k] for k in ["x", "y"] if k in i["input"]},
        )
        for i in ti[at:]
    ]
    start = points[0]["time"] - 0.62
    end = a["end"] - a["start"] - 0.09
    last = points[-1]["time"]

    def desc(e):
        return [
            n[:6]
            for n in e["nodes"]
            if (
                n[1] in p["prior"] + p["result"]
                or n[0] in ("INPUT", "BUTTON", "LI", "P")
            )
            and n[1]
        ][-28:]

    return dict(
        before=p["prior"],
        after=p["result"],
        change=p["delta"],
        field=p["identity"]["field"],
        events=points,
        start=start,
        end=end,
        refresh=last,
        dialog=desc(views[plan["capture"]]),
        result=desc(views[-1]),
    )


async def direction(t, meta, scores):
    f = t.path
    if (f / "direction.json").exists():
        return load(f / "direction.json")
    brief = """请自行创作可直接拍摄的软件广告，基于这次原生界面的真实记录。无用户指定需求。向完全没见过产品的人交代用户遇到的具体麻烦、产品类别、最有意义的行动和新结果。别把验收步骤、技术黑话当卖点。避免千篇一律的改完刷新就好、提效和泛泛价值。开头用故事中的实物或具体关键词制造悬念，画面干净、猛烈，有巧妙的动态图形比喻，视觉指向实际业务。一次只说一件事，避免标题+卡片，一条主线。商标用产品名。检查界面实际修改内容，早期讨论若不符一律作废。禁止以假数据证明用户侧或生产服务有效。
先给出两个根本不同的构思并取舍，再按自己的故事定片长15–120秒。不足不要靠拖慢和重复操作填。主操作素材只使用一次，选择放在片中什么位置。进操作前可以借用首帧，操作后使用结果画面。选择一首音乐，把主动作和重拍对齐。
只返回 JSON {"options":["构思","构思"],"decision":"选定的创意及其对受众的意义","frames":总帧数整数按30fps,"score":"A或B","in":主操作开始秒数,"out":主操作结束秒数,"brand":"产品名","copy":["片中文字，包含准确的产品类别，短且自然"],"art":"美术指导，背景和对象如何运动转换","sequence":"贯穿全片的精确时间安排和导演意图，保证细节变化肉眼可见","cues":[[秒数,"音效",0到0.6的力度],...]}。音效选 slide lift reverse drop sweep ping win switch press tick。无需加操作点击，自动贴合。主操作从start直到refresh，正常原速到1.5倍为佳；随后直接切到重载完成的末帧，不把白屏剪进去。片尾有足够时间展示确实改变的字段。"""
    task = (
        brief
        + "\n产品："
        + t.text("facts.md")[:850]
        + "\n工作室建议："
        + notes(t)[-2600:]
        + "\n曲目："
        + J([(s["concept"], s["bpm"]) for s in scores])
        + "\n最终权威素材："
        + J(meta)
    )
    for i in range(4):
        try:
            a = parsed(await t.ask("director", task, "runtime", turns=1))
            assert a["score"] in ["A", "B"]
            n = int(a["frames"])
            j, k = [round(float(a[h]) * 30) for h in ["in", "out"]]
            assert 450 <= n <= 3600 and 0 < j < k < n - 10
            start = meta["start"]
            stop = meta["refresh"] - 0.08
            assert 0.46 < (k - j) / 30 / (stop - start) < 2.35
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
                evidence=meta,
            )
            save(f / "direction.json", a)
            return a
        except (KeyError, TypeError, ValueError, AssertionError):
            task += "\n刚才时间不合法，in和out用全片绝对秒，out-in应在原操作时长的0.5到2倍内。"
    raise ValueError("director timeline")


def spec(plan):
    lib = (HERE / "stage.js").read_text("utf8").split("async function snap")[0]
    return (
        """你用原生 Canvas 编写最高水准的原创发布广告，输出完整 JavaScript 函数 function paint(t,D) 及其辅助函数。直接可执行，不要 Markdown。t 是全片秒数。1920×1080。可自由编程，时间连续，30fps。给片头片尾投入足够代码设计独特的图形运动海报：高端排版、感性材质、富有业务指向的品牌记忆点，真正利用全屏空间，背景随主角运动发生结构变化。至少有一个有实质运动设计的主体，它要与实录的具体内容相通。图形与主角有空间关系，有遮挡、层次，不得随机飘装饰泡泡、空背景加标题、机械卡片、矩形堆叠或做多页幻灯片。字形有节奏进场和退出，避免字幕式长句。没有小字脚注。任意帧板式都要干净，注意画面四边留足安全区。标题不能遮挡真实演示。用清晰的中文短句。别把长链接、账号或调试信息放大。末尾品牌鲜明。
直接引用全局常量plan和C（CanvasRenderingContext2D），禁止重定义已有库函数或全局变量，不可外部依赖，不得修改全局状态，逐帧纯函数。用 entity 跟踪变换主体。摄像机的源素材是由宿主按时间传入的实际视频，严禁绘制假页面、按钮、虚假操作。素材只有一条，按时间自动换帧。plan.in之前为改之前的原始列表，in到out是点击、编辑、提交连续录像，out之后为刷新读回的新结果。操作期间每一帧都必须调用 camera(t,cx,cy,z,x,y,w,h,r,true)，默认铺满屏幕。源坐标1536×864，cx,cy为画面焦点的源坐标，z=1全景、1.8–3.2细节。相机跟随 plan.events 每次真实点击，避免错过点击，按钮切走后跟随弹窗和反馈，给动作预留时间，不要疯狂移动。画面不要一直缩在边框里。操作结束后对准真实结果节点，给观众看明白的时间，然后让这个结果以有趣方式呼应开场。保证没有白帧、文字重叠和被切掉的字。所有变化于事件和节拍点发生。可自建图形、路径、混合与材质。引擎已提供函数如下，直接调用，不要再复制：
"""
        + lib
        + "\n导演锁定计划和坐标资料："
        + J(plan)
    )


async def program(t, plan, reason="", name="motion.js"):
    task = spec(plan)
    if reason:
        task += "\n修复意见：" + reason + "\n上版代码：" + t.text("motion.js")[:9500]
    raw = await t.ask("motion", task, "director", turns=1, code=True)
    return t.artifact(name, raw)


async def picture(t, a):
    f = t.path
    js = t.text("motion.js") or await program(t, a)
    for step in range(4):
        try:
            logs = await asyncio.to_thread(
                project, f, a, js, "preview", "master", None, "preview"
            )
            visible = [r for r in logs if a["clips"][1][0] <= r["i"] < a["clips"][1][1]]
            if any(not r["used"] for r in visible):
                raise ValueError("真实动作期间遗漏录像帧")
            if sum(r["sigma"] < 3 for r in logs) > 3:
                raise ValueError("检测到多次空白帧")
            return js
        except Exception as ex:
            print("preview repair", str(ex)[:240])
            if step == 3:
                raise
            t.store("before-" + digest(js)[:12] + ".js", js)
            js = await program(t, a, str(ex)[:600])


async def create(t, render=True):
    f = t.path
    l = t.ledger
    assert all(l.head(x) for x in ["master", "safety"])
    if not l.head("room/first"):
        await post(t)
    scores = await proposals(t)
    meta = facts(f)
    a = await direction(t, meta, scores)
    l.put("cut", a, ["room/first", "first", "score" + a["score"]])
    print(t.repo, a["brand"], a["frames"], a["score"], flush=True)

    async def mix():
        for v, s in zip("AB", scores):
            if not (f / ("master" + v + ".wav")).exists():
                await asyncio.to_thread(arrange, f, s, a, v)
            l.put("sound/" + v, sha(f / ("master" + v + ".wav")), ["cut", "score" + v])

    _, js = await asyncio.gather(mix(), picture(t, a))
    l.put("program", js, ["cut"])
    l.put("preview", sha(f / "preview.jpg"), ["program"])
    print(t.repo, "preview", flush=True)
    if render:
        await asyncio.to_thread(project, f, a, js, "final", "master")
        l.put(
            "film", sha(f / "feature.mp4"), ["program", "sound/" + a["score"], "master"]
        )


async def run(r):
    t = Project(r)
    try:
        await create(t, "--preview" not in sys.argv)
    finally:
        await t.closeall()


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))
