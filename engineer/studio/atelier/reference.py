"""Controlled art experiment. Fixture screenshots never count as video acquisition."""

from revision import *


async def study(source):
    src = Path(source)
    f = ROOT / "_reference"
    f.mkdir(exist_ok=True)
    original = (src / "README.md").read_text("utf8")[:920]
    story = (src / "film.py").read_text("utf8")
    p = f / "stills"
    p.mkdir(exist_ok=True)
    t = Team(
        re.search("https://github.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", original)[0],
        f,
        save_assets(src, p),
    )
    try:
        script = story.split("def screen(t):")[-1][:1900]
        task = (
            """同素材同故事对比实验，按原广告15秒和已提供的原镜头、真实操作截图及原声，为新引擎重新创作。自行实现原创 JS function paint(t,D) 全屏1920×1080，t=秒。用扁平矢量透视和光影画出主角包装，给出明确的包装外观细节、字体、标识。以同一个商品对象完成三次大规模、鲜活、非常有冲击力的视觉变形，宏观运动到真实界面，再到数量爆发，画面文字极简。跨场景保持绿色品牌和清爽明亮的印刷品质。不用空泛文案，突出实际数字。必须调用camera(t,cx,cy,z,0,0,1920,1080,0,false)显示素材。原屏幕1440×900，cx cy请换算为1536×864的坐标，z是相机放大倍数。源截图按plan.clips顺序由宿主在对应时间自动换好。无需切换媒体，画面需自己画光标与跟焦。不要修改全局状态，不能使用DOM、网络、动画循环，不要重复定义引擎全局函数和常量。代码4500 tokens内。仅输出JS。
"""
            + (HERE / "stage.js").read_text("utf8").split("async function snap")[0]
            + original
            + "\n源片时间信息："
            + script
            + '\n返回还需要一项独立元数据，第一行严格按 //{"cues":[[0,"素材文件名去除扩展名"],[切换时间秒,"素材名"],...]} 写，全部画面可用素材'
            + J(load(p / "names.json"))
        )
        if (f / "study.mp4").exists() and not (f / "first-attempt.js").exists():
            shutil.copyfile(f / "study.mp4", f / "first-attempt.mp4")
            shutil.copyfile(f / "study.js", f / "first-attempt.js")
            (f / "study.js").rename(f / "v1.js")
            task = (
                task.split('"use strict";')[0]
                + """请针对首版问题重新创作。已有程序出现覆盖主体和错误数值。不要设置C.setTransform，否则破坏宿主画布。绝对不要复制引擎，自己用原生路径绘制物体。提供C画布上下文，W=1920,H=1080, clamp(x),mix(a,b,u), ramp(start,end,t),ease(u),local(x,y,scale,radians,fn,opacity),rect(x,y,w,h,color,radius),fill(color),type(text,x,y,size,color,weight),grad(x,y,x2,y2,...colors),camera(t,cx,cy,z,0,0,1920,1080,0,false)。首镜不要调用 camera，否则会盖住主角。绝不重复条码和文字卡片。实际变动是入库数量和总量，不能混淆。结尾原图一定用结果状态，不用回执。UI原坐标按x*1536/1440 y*864/900 z*0.76变换。要有一次以商品本身从稀疏到满屏成阵列的动态高潮。输出4500 tokens以内。首行 //{"cues":[[0,"素材名"],...]}。"""
                + original
                + script
                + "可用来源"
                + J(load(p / "names.json"))
            )
        if (f / "v1.js").exists():
            task = (
                """重做同素材视觉研究。按现有分镜时码和原始截图名称。第一行请用 //{"cues":[[0,"all"],...]} 提供时间清单，必须来自最后的文件名，按原代码中的各moment列齐所有素材。不要文件扩展名。余下只写独立JavaScript函数 function paint(t,D) 和辅助函数。t是秒。引擎提供全局 C 为 CanvasRenderingContext2D，W=1920,H=1080，camera(t,cx,cy,z,0,0,1920,1080,0,false) 用于在当前时间全屏画出自动切换好的真实素材。它是独立的函数，不是C的方法。禁用window/document/this，禁止定义C和camera。不要改setTransform。除了C W H camera外你只使用自己定义的函数，辅助函数都加前缀fx避免冲突。用原生路径、文字与渐变画出有立体感的商品群和数量变化的运动设计，不允许自己画任何界面。第一帧有物体。不要写长字和标签。全片15秒。故事与时码严格使用参考源，开场拍少量真实商品的矢量示意，演示段用原页面 camera 取景不覆盖文字，数量变化段包装铺满全屏，中间有巨大的新增数字，收尾先在真实结果上放大核对总量，然后品牌。素材原坐标给camera时 x*1536/1440 和 y*864/900，z*0.74。4000 tokens内。"""
                + original
                + script
                + story[story.find("def result(t)") : story.find("def result(t)") + 380]
                + "原始衔接时间"
                + str([s for s in story.splitlines() if "if t<" in s][-5:])
                + "素材名称"
                + J(load(p / "names.json"))
            )
        for k in range(3):
            code = (
                (f / "study.js").read_text("utf8")
                if not k and (f / "study.js").exists() and not (f / "v1.js").exists()
                else await fresh(t, "motion", task)
            )
            js = t.artifact("study.js", code)
            if "const out=document.createElement" in js and "function camera(" in js:
                tail = js.index("function camera(")
                end = re.search(r"\nfunction (?!camera)", js[tail:])
                if end:
                    js = js.splitlines()[0] + "\n" + js[tail + end.start() + 1 :]
                t.store("study.js", js)
            try:
                cues = parsed(js)["cues"]
                frames = load(p / "names.json")
                clips = [
                    [
                        round(30 * float(a)),
                        round(30 * float(b)),
                        frames.index(str(v).removesuffix(".png")) + 0.05,
                        frames.index(str(v).removesuffix(".png")) + 0.05,
                    ]
                    for (a, v), (b, w) in zip(cues, cues[1:] + [[15, ""]])
                ]
                a = dict(clips=clips, frames=450, score="A", events=[])
                save(f / "study-plan.json", a)
                stats = await asyncio.to_thread(
                    project, f, a, js, "preview", "stills", None, "study"
                )
                if any(s["sigma"] < 2 for s in stats):
                    raise ValueError("empty frame")
                break
            except Exception as exc:
                if k == 2:
                    raise
                task += "\n上次出现问题：" + str(exc)[:260]
        shutil.copyfile(src / "shelf.wav", f / "masterA.wav")
        await asyncio.to_thread(project, f, a, js, "final", "stills", None, "study")
        print("reference ready")
    finally:
        t.db.close()
        t.z.close()
        await t.client.aclose()


def save_assets(src, p):
    names = []
    timing = []
    with (
        zipfile.ZipFile(p / "assets.zip", "w") as z,
        (p / "video.bin").open("wb") as dest,
    ):
        z.write(src / "README.md", "media/README.md")
        for im in sorted((src / "frames").glob("*.png")):
            buf = io.BytesIO()
            Image.open(im).convert("RGB").save(buf, "JPEG", quality=96)
            timing.append([len(names), buf.tell()])
            names.append(im.stem)
            dest.write(buf.getvalue())
    save(p / "names.json", names)
    save(p / "time.json", dict(frames=timing))
    return p / "assets.zip"


if __name__ == "__main__":
    asyncio.run(study(sys.argv[1]))
