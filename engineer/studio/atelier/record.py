"""Rehearse, reset, record, replay negative and positive controls."""

from hub import *
from build import vm, pull, HERE
from discover import mock
import time, subprocess as sp, imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()


START = "mkdir -p /tmp/www; cd /tmp/www && tar -xzf /tmp/app.tgz && python3 /tmp/server.py"


def deploy(v, f):
    if (f / "projection.json").exists():
        v.upload(f / "projection.json", "/tmp/projection.json")
    for k, p in [
        ("app.tgz", f / "app.tgz"),
        ("server.py", HERE / "server.py"),
        ("service.py", f / "service.py"),
    ]:
        v.upload(p, "/tmp/" + k)
    r = v.shell(
        START,
        4,
    )
    if r["status"] != "running":
        raise ValueError(r)


def op(v, method, **kw):
    r = v.rpc(method, **kw)
    if "error" in r:
        raise ValueError(r["error"])
    return r


def traffic(v):
    return op(v, "traffic")["rows"]


def summary(r):
    s = r["state"]
    return (
        "可定位按钮:"
        + J(s.get("commands"))
        + str(s["url"])[:120]
        + " "
        + ("页面当前位置 scrollY="+str(s["scrollY"])+"，向下查看下一屏用 scroll 的正数 y="
           +str(s.get("nextViewport",0))+"，顶部禁止负数滚动。\n" if "scrollY" in s else "")
        + s["text"][:900]
        + "\n可见同组元素(按页面顺序，文字、中心X、中心Y，不保证可拖):"
        + J(s.get("groups",[]))[:1750]
        + "\n可见控件id:\n"
        + s["controls"][-2400:]
        + "\n可见元素(标签/文本/中心X/Y/宽高)："
        + J(s["nodes"])[-4900:]
        + " errors:"
        + str(s["error"])[:350]
    )


def capture_health(timing, times, signatures):
    import bisect
    duration=timing["end"]-timing["start"]
    count=round(duration*30)
    blocked=[]
    if len(times)<2 or len(times)!=len(signatures) or count<1:
        return dict(blocked=["missing source frames"])
    if timing.get("dialogs"):
        blocked.append("native dialog interrupted capture")
    changed=[t for i,t in enumerate(times) if not i or signatures[i]!=signatures[i-1]]
    intervals=[(a,b) for a,b in zip(changed,changed[1:]+[duration]) if b-a>=.5]
    output=[signatures[max(0,bisect.bisect_right(times,i/30)-1)] for i in range(count)]
    spans=[]
    drags=[e for e in timing["events"] if e.get("input",{}).get("op")=="drag"]
    gestures=timing.get("gestures",[])
    if len(drags)!=len(gestures):
        blocked.append("missing drag timing")
    for g in gestures:
        a,b=g["start"],g["end"]
        if not 0<=a<b<=duration:
            blocked.append("invalid gesture clock")
            continue
        moving=[t for t in changed if a<t<b]
        pts=[a,*moving,b]
        gap=max(y-x for x,y in zip(pts,pts[1:]))
        spans.append(dict(start=a,end=b,changes=len(moving),maxGap=round(gap,6)))
        first,last=round(a*30),round(b*30)
        displayed=output[first:last]
        # Intermediate source updates can disappear when sampled at delivery FPS.
        updates=[i/30 for i in range(max(1,first),last)
                 if a<i/30<b and output[i]!=output[i-1]]
        boundaries=[a,*updates,b]
        delivery_gap=max(y-x for x,y in zip(boundaries,boundaries[1:]))
        spans[-1]["displayedMaxGap"]=round(delivery_gap,6)
        spans[-1]["displayedStates"]=len(set(displayed))
        if len(moving)<3 or max(gap,delivery_gap)>.100001 or len(set(displayed))<3:
            blocked.append("missing drag feedback at %.3f"%a)
    return dict(blocked=blocked,holds=intervals,sourceFrames=len(times),gestures=spans,encodedFrames=count,
                repeatedSource=len(times)-len(changed),
                repeatedOutput=sum(a==b for a,b in zip(output,output[1:])))


def inspect_source(folder,timing):
    import hashlib, io
    from PIL import Image
    signatures=[]
    with (folder/"video.bin").open("rb") as stream:
        for _,size in timing["frames"]:
            frame=stream.read(size)
            if not frame or len(frame)!=size:
                raise ValueError("incomplete capture frame")
            # Freeze detection must ignore metadata changes in otherwise identical JPEGs.
            with Image.open(io.BytesIO(frame)) as image:
                image.draft("RGB",(192,108))
                pixels=image.convert("RGB").resize((192,108)).tobytes()
            signatures.append(hashlib.sha256(pixels).digest())
        if stream.read(1):
            raise ValueError("source index mismatch")
    return capture_health(timing,[t for t,_ in timing["frames"]],signatures)


def encode(f):
    import bisect

    timing = load(f / "time.json")
    frames = timing["frames"]
    end = timing["end"] - timing["start"]
    if timing.get("fault") or len(frames) < 2:
        raise ValueError("capture " + str(timing.get("fault")))
    times = [x[0] for x in frames]
    if times != sorted(times):
        offset = 0
        items = []
        for ts, size in frames:
            items.append((ts, size, offset))
            offset += size
        items.sort(key=lambda x: x[0])
        raw = f / "video.bin"
        raw.replace(f / "arrival.bin")
        with (f / "arrival.bin").open("rb") as a, raw.open("wb") as b:
            for _, n, pos in items:
                a.seek(pos)
                b.write(a.read(n))
        timing["arrival"] = frames
        timing["frames"] = frames = [x[:2] for x in items]
        save(f / "time.json", timing)
        times = [x[0] for x in frames]
    health=inspect_source(f,timing)
    save(f/"capture-health.json",health)
    if health["blocked"]:
        raise ValueError("retake required: "+str(health["blocked"])[:300])
    enc = sp.Popen(
        [
            FF,
            "-loglevel",
            "error",
            "-y",
            "-f",
            "image2pipe",
            "-framerate",
            "30",
            "-vcodec",
            "mjpeg",
            "-i",
            "-",
            "-vf",
            "scale=1920:1080",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "4",
            "-movflags",
            "+faststart",
            str(f / "operation.mp4"),
        ],
        stdin=sp.PIPE,
    )
    with (f / "video.bin").open("rb") as inp:
        j = -1
        for i in range(round(end * 30)):
            idx = max(0, bisect.bisect_right(times, i / 30) - 1)
            while j < idx:
                j += 1
                data = inp.read(frames[j][1])
            enc.stdin.write(data)
    enc.stdin.close()
    if enc.wait():
        raise RuntimeError("ffmpeg")
    gaps = [b - a for a, b in zip(times, times[1:])]
    save(
        f / "measure.json",
        dict(
            native_frames=len(frames),
            health=health,
            output_fps=30,
            seconds=end,
            max_pts_gap=max(gaps),
            method="CDP event driven; repeats preserve elapsed time",
            digest=sha(f / "operation.mp4"),
        ),
    )


def trimlog(rows):
    return [
        str([r["method"], r["path"], r["status"], str(r["result"])[:115]])
        for r in rows[-10:]
    ]


async def explore(t, v):
    f = t.path
    state = op(v, "init")
    steps = []
    hist = []
    plan = None
    for turn in range(22):
        rows = traffic(v)
        context = (
            "导演与动效师的讨论："
            + t.text("shoot-brief.md")[-1050:]
            + "在长表单或弹窗中，一定优先使用op=button且text为可定位按钮列表中的精确文本（包含中间空格），自动滚动并点击最后一个匹配按钮，如取消、更新、确 定等。列表重复编辑按钮则用坐标。绝对禁止用 864 以外的y坐标。弹窗中注意最后面的BUTTON真实坐标，禁止猜坐标，页面若未出现确定可向下滚动。尽量填入后单独观察，再点确定，必须确认实际写请求。不要对图片空白原地停止，先尝试输入登录。优先选择一条不同于登录安全设置的可见值，所有编辑和取消都在同一条上，不要只取消没有修改的弹框。注意节点坐标，禁止编造数字id。"
            + "本轮额外验收目标（有则必须先按条件搜索，确保多条可见，必要时清空筛选再次提交）："
            + t.text("test-goal.md")
            + "演示方案："
            + t.text("contract.md")[:1800]
            + "\n服务接口："
            + t.text("service.py")[:2100]
            + "\n上一轮历史"
            + J(hist[-6:])
            + " 已执行 "
            + J(steps)[-2000:]
            + "\n请求"
            + J(trimlog(rows))
            + "\n最新界面"
            + summary(state)
        )
        raw = await t.ask(
            "builder",
            """你控制隔离中运行的真实前端。用本地模拟身份登录，访问目标业务原生列表。必须编辑同一条记录的一个列表可见文本值（改成明确不同的合理短中文），不要改登录和安全敏感项；先取消并确认还原，再重新打开编辑相同值并提交，刷新后重新读到新值和未变的另一条记录。若没有文本可改，可选一个可读的状态切换。只用原生UI，禁止调用接口或执行脚本。导航可直接已知本地路径。一次只做当前视图允许的一组动作。返回纯JSON，note是简短观察，actions数组：op=click/fill用x,y中心坐标或可见控件数字id，fill加text，key加text，wait加seconds，goto加route如/#/...，reload刷新。同组若点击会改变页面请结束本组先获取新状态。若模拟服务有误请返回repair字符串具体描述。完成读回才可返回done=true和old,new,control三个唯一可见原值/新值/另一条记录独有值，cancelStep为取消后所在组序号从0开始。"""
            + context,
            "director",
            turns=1,
        )
        try:
            a = parsed(raw)
        except ValueError:
            continue
        print(t.repo, turn, str(a.get("note"))[:90], flush=True)
        save(
            f / "inspect.json",
            dict(actions=steps, history=hist, latest=state, traffic=rows),
        )
        if a.get("repair"):
            raise ValueError(str(a["repair"])[:900] + " " + J(trimlog(rows)))
        if a.get("done") and any(x["op"] == "reload" for g in steps for x in g):
            plan = dict(
                actions=steps,
                history=hist,
                old=str(a["old"]),
                new=str(a["new"]),
                control=str(a["control"]),
                cancelStep=int(a["cancelStep"]),
            )
            save(f / "recipe.json", plan)
            return plan
        actions = [dict(op="reload")] if a.get("done") else a.get("actions", [])
        if not actions:
            hist.append("无操作，核对真实界面和请求")
            continue
        if any(
            x.get("op")
            not in (
                "click",
                "fill",
                "wait",
                "goto",
                "key",
                "reload",
                "scroll",
                "hover",
                "button",
            )
            for x in actions
        ):
            continue
        completed = []
        for action in actions:
            try:
                state = op(v, "step", actions=[action])
                completed.extend(state["actions"])
            except ValueError as err:
                state = op(v, "step", actions=[])
                a["note"] = str(a.get("note", "")) + " 步骤中止：" + str(err)[:90]
                break
        if not completed:
            continue
        steps.append(completed)
        hist.append([len(steps) - 1, a.get("note", ""), state["state"]["text"][:220]])
        if (
            len(hist) > 3
            and len({str(x[2]) for x in hist[-3:] if isinstance(x, list)}) == 1
            and len({J(x) for x in steps[-3:]}) == 1
        ):
            raise ValueError("No progress " + str(hist[-1]) + " " + J(trimlog(rows)))
    raise ValueError("exploration unresolved")


def check(plan, snapshots, rows):
    old, new, ctrl = plan["old"], plan["new"], plan["control"]
    c = plan["cancelStep"]

    def view(i):
        s = snapshots[i]
        return s["text"] + " " + J(s["nodes"])

    final = view(-1)
    writes = [
        i
        for i, r in enumerate(rows)
        if r["method"] in ["POST", "PATCH", "PUT"]
        and new in J(r["body"])
        and r["status"] == 200
    ]
    markers = [
        i for i, g in enumerate(plan["actions"]) if any(a["op"] == "reload" for a in g)
    ]
    return dict(
        changed=bool(old and new and old != new and new in final and old not in final),
        untouched=bool(
            ctrl
            and ctrl in final
            and any(ctrl in view(i) for i in range(len(snapshots) - 1))
        ),
        cancelled=0 <= c < len(snapshots) and old in view(c) and new not in view(c),
        submitted=len(writes) == 1,
        read_back=bool(
            writes
            and any(
                new in J(r["result"]) and r["method"] == "GET"
                for r in rows[writes[-1] + 1 :]
            )
        ),
        refresh=bool(markers),
    )


def replay(f, plan, name):
    out = f / name
    out.mkdir(exist_ok=True)
    with vm(1320) as v:
        deploy(v, f)
        state = op(v, "init")
        snap = []
        op(v, "startCamera")
        for g in plan["actions"]:
            state = op(v, "step", actions=g)
            snap.append(state["state"])
        op(v, "stopCamera")
        rows = traffic(v)
        for k in ["time.json", "video.bin"]:
            pull(v, k, out / k, 180000000)
        save(
            out / "evidence.json",
            dict(views=snap, requests=rows, heuristics=check(plan, snap, rows)),
        )
    encode(out)
    print(f.name, name, "recorded, awaiting identity checks", flush=True)


async def shoot(r):
    t = Project(r)
    f = t.path
    try:
        if not (f / "build.json").exists():
            raise RuntimeError("build incomplete")
        plan = load(f / "recipe.json")
        if (
            plan
            and any(not isinstance(i, list) for i in plan.get("history", []))
            and not (f / "first/evidence.json").exists()
        ):
            save(f / ("interrupted-" + digest(plan)[:9] + ".json"), plan)
            plan = {}
        for attempt in range(5):
            if plan:
                break
            try:
                with vm(1250) as v:
                    deploy(v, f)
                    plan = await explore(t, v)
            except (ValueError, KeyError, TypeError) as exc:
                print(r, repr(exc)[:230], flush=True)
                if attempt >= 4:
                    raise
                from remedy import problems

                report = load(f / "inspect.json")
                if report and problems(report) and not (f / "projection.json").exists():
                    from remedy import project_fields

                    if await project_fields(t, report):
                        continue
                await mock(
                    t,
                    "必须重新读取实际的 src/store/modules/user.js 等调用处来检查认证、菜单、列表是否在顶层或 data 属性返回，逐个核对，不能一律包在 data 下。请结合以下异常修复服务模块，保持原前端原封不动："
                    + repr(exc)[:1200]
                    + (problems(report) if report else ""),
                )
        t.ledger.put("recipe", plan, ["service"])
        for k in ("first", "repeat"):
            if not (f / k / "measure.json").exists():
                await asyncio.to_thread(replay, f, plan, k)
            t.ledger.put(
                "rehearsal/" + k, load(f / k / "evidence.json")["checks"], ["recipe"]
            )
    finally:
        await t.closeall()


if __name__ == "__main__":

    async def main():
        res = await asyncio.gather(
            *(shoot(r) for r in sys.argv[1:]), return_exceptions=True
        )
        for err in res:
            if err:
                print(repr(err)[:450])
        if any(x is not None for x in res):
            raise SystemExit(1)

    asyncio.run(main())
