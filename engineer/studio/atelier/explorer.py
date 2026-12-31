"""Secondary path for non-table projects. Produce authentic raw takes, never synthesize evidence."""

from record import *
from brain import TOOLS
from contextlib import ExitStack


def normalize_action(a):
    a = dict(a)
    if a.get("op") == "key":
        raw = str(a.get("text") or a.get("key") or "").strip()
        if not raw:
            raise ValueError("missing key")
        keys = raw.split("+")
        mask = int(a.get("modifiers", 0))
        mods = {"ctrl": 2, "control": 2, "alt": 1, "shift": 8, "meta": 4}
        while len(keys) > 1 and keys[0].lower() in mods:
            mask |= mods[keys.pop(0).lower()]
        key = "+".join(keys)
        names = {
            k.lower(): k
            for k in "Enter Tab Escape Delete Backspace Home End ArrowRight ArrowLeft ArrowDown ArrowUp".split()
        }
        a.update(
            text=names.get(key.lower(), key.lower() if len(key) == 1 else key),
            modifiers=mask,
        )
        a.pop("key", None)
    return a


def select_run(actions):
    # A repeated navigation to the identical test entry is a new rehearsal.
    if not actions:
        return []
    runs = []
    for x in actions:
        if x.get("op") == "open" and (
            not runs or runs[0][0].get("url") == x.get("url")
        ):
            runs.append([])
        if runs:
            runs[-1].append(normalize_action(x))

    def points(run):
        return (
            len(
                {
                    (x.get("op"), x.get("x"), x.get("y"), x.get("text"))
                    for x in run
                    if x["op"] in ("click", "drag", "button", "key", "type", "fill")
                }
            ),
            -len(run),
        )

    return max(reversed(runs), key=points, default=[])


def page_delta(previous,current):
    """Pair nodes by unique screen position. Ambiguous matches remain add/remove."""
    old = list(previous["nodes"])
    added, changed = [], []
    for node in current["nodes"]:
        if node in old:
            old.remove(node)
        else:
            added.append(node)
    def identity(row):
        return row[0], tuple(row[2:6])
    for node in added.copy():
        matches = [r for r in old if identity(r)==identity(node)]
        if len(matches)==1 and sum(identity(r)==identity(node) for r in added)==1:
            changed.append([matches[0],node])
            old.remove(matches[0])
            added.remove(node)
    delta = dict(added=added[:18], removed=old[:10], changed=changed[:14])
    omitted = len(added)+len(old)+len(changed)-sum(len(rows) for rows in delta.values())
    if omitted:
        delta["omittedNodes"] = omitted
    for key in ("commands","text","controls","error"):
        a,b=previous.get(key),current.get(key)
        if a==b:
            continue
        if isinstance(a,str) and isinstance(b,str) and len(b)>300:
            prefix=0
            while prefix<min(len(a),len(b)) and a[prefix]==b[prefix]:
                prefix+=1
            suffix=0
            while suffix<min(len(a),len(b))-prefix and a[-suffix-1]==b[-suffix-1]:
                suffix+=1
            delta[key]=dict(start=prefix, removed=len(a)-prefix-suffix,
                            inserted=b[prefix:len(b)-suffix])
        else:
            delta[key]=b
    return delta


class Expedition:
    def __init__(self, t, archive, stage="exploration"):
        self.t = t
        self.archive = archive
        self.steps = []
        self.shells = []
        self.v = None
        self.f = t.path / stage
        self.f.mkdir(exist_ok=True)
        self.lock = asyncio.Lock()
        self.stage = stage
        self.last_state = None

    def execute(self, name, a):
        if name == "shell":
            cmd = a["command"]
            if re.search(r"\bsleep\s+(?:[6-9]|\d\d+)\b", cmd):
                return "不可用长时间sleep等待。用短命令查看启动日志，或转到其他入口。"
            if self.stage == "component" and (
                re.search(r"(^|[;& ])sleep\s+[1-9]\d", cmd)
                or re.search(r"(pnpm|yarn|npm) (ci|install)(\s*($|[;&]))", cmd)
            ):
                return "此任务只安装独立挂载的最小依赖。不要在仓库根目录全量安装或原地睡眠。"
            if len(cmd) > 9000:
                raise ValueError("too long")
            self.shells.append(a)
            return self.v.shell(
                cmd,
                max(1, min(28, int(a.get("seconds", 5)))),
                bool(a.get("background")),
            )
        if name != "browser":
            raise ValueError("unavailable")
        actions = a.get("steps") or []
        if isinstance(actions, str):
            actions = json.loads(actions)
        if not self.steps and not any(s.get("op") == "open" for s in actions):
            return "请先在浏览器打开本地应用地址"
        for act in map(normalize_action, actions):
            if act.get("op") not in (
                "open",
                "wait",
                "reload",
                "drag",
                "click",
                "hover",
                "key",
                "scroll",
                "fill",
                "type",
                "button",
            ):
                raise ValueError("input type")
            s = op(self.v, "step", actions=[act])
            self.steps.append(s["actions"][0])
            save(
                self.f / "progress.json",
                dict(
                    commands=self.shells,
                    actions=select_run(self.steps),
                    conclusion="未完成排练，仅用于重演验证",
                ),
            )
        frame = op(self.v, "step", actions=[])
        current = frame["state"]
        previous = self.last_state
        self.last_state = current
        if not actions or not previous or current["url"] != previous["url"]:
            return summary(frame)
        return "当前视图变化，空步骤重新观察，变化不等于业务成功。" + J(page_delta(previous,current))

    async def invoke(self, op, a):
        async with self.lock:
            try:
                result = await asyncio.to_thread(self.execute, op, a)
            except Exception as exc:
                result = repr(exc)[:280]
            self.t.emit("builder", op, "observation", str(result)[:2300])
            return str(result)

    def rebuild(self):
        """Replay the saved guest commands in a fresh VM, never on the host."""
        recipe = load(self.f / "recipe.json")
        if not recipe.get("actions"):
            raise ValueError("missing recorded inputs")
        with vm(1500) as v:
            self.v = v
            v.serve(self.f/"dependencies.jsonl")
            if v.load(self.archive)["status"] != 0:
                raise ValueError("source unpack")
            op(v, "init")
            for x in recipe["commands"]:
                self.execute("shell", x)
            self.playback(v)

    def playback(self, v):
        recipe = load(self.f / "recipe.json")
        attempts = recipe["actions"]
        if not attempts or not any(
            x["op"] in ("click", "fill", "type", "drag", "key", "button")
            for x in attempts
        ):
            return
        i = next(i for i, x in enumerate(attempts) if x["op"] == "open")
        if recipe.get("mount"):
            from showcase import await_sample
            await_sample(v,recipe["mount"])
        before = op(v, "step", actions=[attempts[i]])
        trace = self.stage == "component" or bool(recipe.get("mount"))
        if trace:
            op(v,"scriptActivity",start=True)
            op(v,"step",actions=[])
            idle = op(v,"scriptActivity",start=False)
            op(v,"scriptActivity",start=True)
        op(v, "startCamera")
        views = [before["state"]]
        try:
            for a in attempts[i + 1 : 60]:
                r = op(v, "step", actions=[a])
                views.append(r["state"])
        finally:
            stopped=op(v, "stopCamera")
        if not stopped.get("frames"):
            from capture_scope import MissingEvidence
            raise MissingEvidence("隔离浏览器未输出源帧，检查页面加载和录制状态")
        if trace:
            active = op(v,"scriptActivity",start=False)
            recipe["activity"] = dict(idle=idle,active=active)
        for k in ["video.bin", "time.json"]:
            pull(v, k, self.f / k, 185000000)
        save(self.f / "evidence.json", views)
        encode(self.f)
        if trace:
            recipe["activity"]["video"] = sha(self.f/"video.bin")
            save(self.f/"recipe.json",recipe)

    async def resume_pickup(self):
        """Restore in the active isolated guest. Stop at the first divergent state."""
        recipe, views = self.pickup
        self.mount = recipe.get("mount")
        issue = ""
        try:
            for command in recipe["commands"]:
                await asyncio.to_thread(self.execute, "shell", command)
            for action, expected in zip(recipe["actions"], views):
                # Compare the state returned by the original step, before any extra observation.
                frame = await asyncio.to_thread(op, self.v, "step", actions=[normalize_action(action)])
                self.steps.append(frame["actions"][0])
                self.last_state = frame["state"]
                if any(self.last_state.get(k) != expected.get(k)
                       for k in ("url", "title", "text", "controls", "error")):
                    issue = "页面与原记录有差异，暂停自动操作"
                    break
        except (KeyError, ValueError, RuntimeError, TimeoutError) as exc:
            issue = "恢复失败 " + str(exc)[:160]
        self.t.note("builder", "director", "pickupReplay",
                    dict(steps=len(self.steps), planned=len(views), issue=issue))
        observed = summary({"state":self.last_state})[:1800] if self.last_state else ""
        return ("已在当前隔离机恢复原拍摄步骤 " + str(len(self.steps)) + "/" + str(len(views))
                + "。" + issue + "。仅检查差异和补拍缺口，不要重复已完成的探索。"
                + "回放不代表新目标已达成。当前实测状态：" + observed + "\n补拍任务：")

    async def run(self, goal):
        t = self.t
        with vm(1500) as v:
            self.v = v
            v.serve(self.f/"dependencies.jsonl")
            if v.load(self.archive)["status"] != 0:
                raise RuntimeError("cannot unpack")
            await asyncio.to_thread(op, v, "init")
            for menu in TOOLS:
                name = menu["function"]["name"]
                if name in ["shell", "browser"]:
                    t.extra[name] = (menu, lambda a, k=name: self.invoke(k, a))
            try:
                sample=None
                if getattr(self, "pickup", None):
                    goal = await self.resume_pickup() + goal
                elif self.stage == "component":
                    from showcase import try_sample
                    try:
                        sample=await try_sample(self,goal)
                    except (ValueError,KeyError,TypeError) as exc:
                        t.note("builder","director","mountFailure",dict(error=str(exc)[:200]))
                    goal = (
                        "本单按真实组件挂载或仓库自带示例取材。不要安装整个项目，不要重复等待。先定位所需独立原始模块，接着直接写一个最小挂载器（可用标准库http.server + 原生 ES module，或Node.js v22.24 的 --experimental-strip-types，或隔离 /tmp 下仅安装esbuild等必需小依赖），直接加载真实仓库文件！若核心是计算函数可以用简洁输入输出测试夹具连真实函数，明确标注为测试夹具，不可自写业务算法或仿制原UI。最后务必调用browser工具在127.0.0.1实操一次，例如填入参数并观察真实返回。工具未返回真实状态必须报告失败。禁止编造。\\n项目资料："
                        + goal
                    )
                result = sample or await t.ask(
                    "builder",
                    """用隔离虚拟机运行原软件或仓库附带的真实示例，并在 Chromium 完成一个有意义的输入→反馈→结果。shell 仅在隔离机 /work，绝对禁止改产品代码、伪造UI/结果、访问外网或实际账号。可写最小加载器引用仓库已有库。只有本地回环和受控依赖代理。优先仓库已有构建文件、示例和原生启动脚本，长服务使用background=true。browser 仅执行 open 本地地址、click、fill、drag、key、scroll 等真实操作。末尾简明说明证实了什么和没能证明什么。没有成功必须明确失败。"""
                    + goal
                    + "\n环境已自动录制动作，完成后用自然语言只总结本次实际操作和限制，禁止重复前面规划JSON。尽量把连续动作合成一次 browser steps。遇到原生对话框自动取消，不要反复点击或长时间等待。",
                    "director",
                    turns=16,
                )
                save(
                    self.f / "recipe.json",
                    dict(
                        commands=self.shells,
                        actions=select_run(self.steps),
                        mount=getattr(self,"mount",None),
                        conclusion=result,
                    ),
                )
                await asyncio.to_thread(self.playback, v)
            except ValueError as exc:
                if getattr(self, "pickup", None) or not self.steps or (self.f / "recipe.json").exists():
                    raise
                result = "部分排练待核验 " + str(exc)[:100]
                save(
                    self.f / "recipe.json",
                    dict(
                        commands=self.shells,
                        actions=select_run(self.steps),
                        conclusion=result,
                    ),
                )
                await asyncio.to_thread(self.playback, v)
            finally:
                t.extra.clear()
        return dict(
            attempted=True,
            recorded=(self.f / "measure.json").exists(),
            actions=len(self.steps),
            claims="not qualified",
            conclusion=result,
        )


async def holdouts():
    sem = asyncio.Semaphore(2)

    async def launch(row):
        repo = row["repo"]
        f = ROOT / "_blind" / repo.replace("/", "--")
        if row.get("stage") != "preflight":
            return
        async with sem:
            p = get(("holdout", repo, row["sha"])) / "source.zip"
            t = Team("https://github.com/" + repo, f, p)
            stage = "component" if "--component" in sys.argv else "exploration"
            try:
                r = await Expedition(t, p, stage).run(row["strategy"][:1800])
            except Exception as ex:
                r = dict(attempted=True, recorded=False, reason=str(ex)[:360])
            finally:
                t.db.close()
                t.z.close()
                await t.client.aclose()
            save(
                f / ("runtime.json" if stage == "exploration" else "component.json"), r
            )
            print(repo, r["recorded"], r.get("actions"), flush=True)

    await asyncio.gather(*(launch(q) for q in load(ROOT / "_blind/survey.json")))


if __name__ == "__main__":
    asyncio.run(holdouts())
