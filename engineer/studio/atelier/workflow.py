"""Event-driven project supervisor. Run via service.py, one process for each URL."""

import asyncio, os, sys, json, traceback, contextlib
from revision import *
import uuid
from discover import research, contracts, mock
from proof import clean_take
from build import prepare, build
from collective import pre, post
from retake import refilm

from audit import certify


class Supervisor:
    def __init__(self, r):
        self.r = r
        self.f = area(r)
        self.f.mkdir(parents=True, exist_ok=True)
        self.l = Ledger(self.f)
        self.running = {}
        self.failed = {}

    def tell(self, kind, msg):
        with self.l.db:
            self.l.event(kind, "supervisor", "client", dict(message=msg))
        print(kind, msg, flush=True)

    def cancelled(self):
        return (ROOT / "cancel").exists()

    async def fallback(self, why):
        from explorer import Expedition

        self.tell("alternative", "尝试运行仓库中的原始示例")
        src = pinned(self.r)
        t = Team("https://github.com/" + self.r, self.f, src)
        try:
            cap = Expedition(t, src)
            a = await cap.run(
                "查找已有原始组件、可运行样例或原应用入口。只验证可证明的交互，生成后续拍摄诊断。"
                + str(why)[:320]
            )
            b = None
            if not a["recorded"] and not self.cancelled():
                self.tell("alternative", "切换到原组件最小挂载试验")
                b = await Expedition(t, src, "component").run(
                    str(a["conclusion"])[:1400]
                )
            save(
                self.f / "salvage.json",
                dict(
                    reason=str(why)[:450],
                    attempt=a,
                    component=b,
                    status="evidence only, not approved for release",
                ),
            )
        finally:
            t.db.close()
            t.z.close()
            await t.client.aclose()

    async def work(self):
        l = self.l
        f = self.f
        self.tell("source", "分析源代码与可运行入口")
        try:
            await asyncio.to_thread(prepare, self.r)
        except Exception as exc:
            await self.fallback(exc)
            raise
        t = self.t = Project(self.r)

        async def compile_web():
            await asyncio.to_thread(build, self.r)
            l.put("compiled", load(f / "build.json"), ["source"])

        async def operate():
            t.store("shoot-brief.md", notes(t))
            await shoot(self.r)
            l.put(
                "rehearsed",
                sha(f / "recipe.json"),
                ["compiled", "service", "room/pitch"],
            )

        async def capture():
            try:
                await clean_take(t)
            except (ValueError, AssertionError, KeyError, IndexError) as exc:
                with l.db:
                    l.event(
                        "finding",
                        "review",
                        "builder",
                        dict(scope="recipe", reason=str(exc)[:230]),
                    )
                diagnosis = await t.ask(
                    "builder",
                    "核查预演和正式拍摄不一致，指出最可能的原因并给出一次重新探索策略。不要猜测成功。"
                    + J(load(f / "master/proof.json"))[:1400]
                    + str(exc)[:270]
                    + t.text("recipe.json")[:1400],
                    "review",
                    turns=1,
                )
                previous = f / ("rejected-" + uuid.uuid4().hex[:10])
                previous.mkdir()
                for key in (
                    "recipe.json",
                    "take.json",
                    "first",
                    "repeat",
                    "master",
                    "safety",
                ):
                    if (f / key).exists():
                        (f / key).rename(previous / key)
                t.store("shoot-brief.md", notes(t)[-430:] + diagnosis[:650])
                await shoot(self.r)
                await clean_take(t)
            l.put("verified", load(f / "master/proof.json"), ["first", "compiled"])

        async def pull_music():
            await proposals(t)

        async def discussion():
            await pre(t)
            t.store("shoot-brief.md", notes(t))

        async def execute(k, fn):
            self.tell("start", steps[k][2])
            with l.db:
                l.event(
                    "start",
                    "runtime",
                    k,
                    dict(inputs={x: l.head(x) for x in steps[k][0]}),
                )
            await fn()
            if not l.head(k):
                raise RuntimeError("missing output: " + k)
            with l.db:
                l.event("complete", k, "runtime", dict(hash=l.head(k)))

        # Tasks become eligible on accepted artifact revisions. Multiple ready outputs
        # can run independently, e.g. a failed take does not revoke original scores.
        steps = {
            "compiled": (["source"], compile_web, "构建原始应用"),
            "pitch": (["source"], lambda: research(t), "研究使用场景"),
            "contract": (["facts"], lambda: contracts(t), "核对界面与接口"),
            "room/pitch": (["pitch"], discussion, "协商拍摄与创意方向"),
            "scoreB": (["room/pitch"], pull_music, "创作两版配乐"),
            "service": (
                ["contract", "room/pitch"],
                lambda: mock(t),
                "在隔离环境准备演示数据",
            ),
            "rehearsed": (
                ["service", "compiled", "room/pitch"],
                operate,
                "试走原生操作",
            ),
            "verified": (["rehearsed"], capture, "拍摄并在独立环境复核"),
            "room/first": (["verified"], lambda: post(t), "依据实拍修订故事"),
            "export": (["room/first", "scoreB"], lambda: final(t), "试剪、配乐和预览"),
            "movie": (["export"], lambda: publish(t), "核对文案和画面"),
            "spot": (["movie"], lambda: revise(t), "锁定成片"),
        }
        try:
            while True:
                if not self.cancelled():
                    for k, (needed, fn, title) in steps.items():
                        if (
                            k not in self.failed
                            and k not in self.running
                            and not l.head(k)
                            and all(l.head(x) for x in needed)
                        ):
                            self.running[k] = asyncio.create_task(execute(k, fn))
                if not self.running:
                    break
                done, _ = await asyncio.wait(
                    self.running.values(), return_when=asyncio.FIRST_COMPLETED
                )
                for task in done:
                    k = next(n for n, h in self.running.items() if h == task)
                    del self.running[k]
                    try:
                        task.result()
                    except Exception as ex:
                        traceback.print_exception(ex)
                        self.failed[k] = str(ex)[:600]
                        with l.db:
                            l.event("fault", k, "director", dict(error=self.failed[k]))
            if self.cancelled():
                return "cancelled"
            if self.failed:
                save(f / "failures.json", self.failed)
                if set(self.failed) & {
                    "compiled",
                    "contract",
                    "service",
                    "rehearsed",
                    "verified",
                }:
                    await self.fallback(self.failed)
                return "incomplete"
            if not l.head("spot"):
                return "incomplete"
            report = await asyncio.to_thread(certify, self.r)
            first = report["proof"][0]["actionSampling"]
            plan = load(f / "campaign-lock.json")
            times = [x["time"] for x in plan["evidence"]["events"]]
            if report["verified"] and any(
                q["time"] in times
                and (q["maxGap"] > 0.1 or q["first"] is None or q["first"] > 0.1)
                for q in first
            ):
                self.tell("pickup", "补拍操作区间并复核")
                await refilm(t)
                from partial import splice

                await asyncio.to_thread(splice, f)
                from deliver import bundle

                await asyncio.to_thread(bundle, self.r)
            return "review" if report["verified"] else "incomplete"
        finally:
            await t.closeall()


async def main(r):
    actor = Supervisor(r)
    try:
        state = await actor.work()
    except Exception:
        traceback.print_exc()
        state = "incomplete"
    actor.tell("end", state)
    actor.l.db.close()
    save(ROOT / "state.json", dict(state=state))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
