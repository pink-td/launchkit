"""Offline counterexamples for collaborative planning, return routing, and sound."""

from writers import Crew, Ledger
from premiere import classify_repair, revise
from studio_room import evidence, validate
from unittest import IsolatedAsyncioTestCase
from pathlib import Path
import tempfile, json, asyncio
from unittest.mock import patch
from instruments import Mixer, np
from arrangement import build_ensemble


class Collaboration(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.t = Crew.__new__(Crew)
        t.board = {}
        t.claims = {}
        t.active = set()
        t.guard = asyncio.Lock()
        t.path = Path(self.tmp.name)
        t.ledger = Ledger(t.path)
        t.scene_db = t.ledger.db
        t.notify = lambda _: None
        t.ledger.put("root", 1)

    async def asyncTearDown(self):
        self.t.ledger.db.close()
        self.tmp.cleanup()

    async def test_concurrent_subscribers(self):
        t = self.t
        calls = []

        async def run(goal):
            calls.append(goal)
            await asyncio.sleep(0.02)
            return dict(ok=True)

        t.register("render", "motion", ["root"], run)
        a, b = await asyncio.gather(
            t.execute("render", "director", "same"),
            t.execute("render", "music", "same"),
        )
        self.assertEqual(a, b)
        self.assertEqual(calls, ["same"])
        self.assertEqual(
            {
                r[0]
                for r in t.scene_db.execute(
                    "select dst from events where kind='receipt'"
                )
            },
            {"director", "music"},
        )

    async def test_receipts_survive_exit_before_callers_resume(self):
        t = self.t
        async def run(goal):
            await asyncio.sleep(0)
            return {"motion": 7}

        t.register("render", "motion", ["root"], run)
        # Simulate exit between publication and resuming both waiting callers.
        with patch.object(t.ledger, "cached_receipt", side_effect=InterruptedError):
            results = await asyncio.gather(
                t.execute("render", "director"), t.execute("render", "music"),
                return_exceptions=True,
            )
        self.assertTrue(all(isinstance(e, InterruptedError) for e in results))
        t.scene_db.close()
        t.ledger = Ledger(t.path)
        t.scene_db = t.ledger.db
        self.assertEqual(t.snapshot("render"), {"motion": 7})
        self.assertEqual(t.scene_db.execute(
            "select count(*) from events where kind='undelivered'").fetchone()[0], 0)
        for role in ("director", "music"):
            receipts = []
            while (msg := t.ledger.dispatch(role)):
                if msg["kind"] == "receipt":
                    receipts.append(json.loads(msg["body"])["version"])
                t.ledger.ack(msg)
            self.assertEqual(receipts, [t.ledger.head("render")])
        self.assertEqual(await t.execute("render", "review"), {"motion": 7})
        self.assertEqual(t.scene_db.execute("select count(*) from jobs").fetchone()[0], 1)
        self.assertEqual(t.scene_db.execute(
            "select count(distinct receipt) from subscriptions").fetchone()[0], 3)

    async def test_director_restart_rejects_late_camera_edit(self):
        t=self.t
        ledger=t.ledger
        first=ledger.put("cut",dict(direction={"subject":"initial"}))
        ledger.intent("director","motion","delayed")
        late=ledger.claim("motion")
        ledger.put("cut",dict(direction={"subject":"readback"}))
        calls=[]
        async def frame(goal):
            calls.append(goal)
            return dict(camera="locked",subject=t.snapshot("cut")["direction"]["subject"])
        t.register("blocking","motion",["cut"],frame)
        with patch.object(ledger,"cached_receipt",side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                await t.execute("blocking","director")
        approved=ledger.head("blocking")
        self.assertTrue(approved)
        t.scene_db.close()
        t.ledger=Ledger(t.path)
        t.scene_db=t.ledger.db
        with self.assertRaisesRegex(ValueError,"stale inputs"):
            t.ledger.commit_task(late,"blocking",dict(camera="move"),["cut"],[first],approved)
        self.assertEqual(t.ledger.head("blocking"),approved)
        recovered=await t.execute("blocking","music")
        self.assertEqual(recovered,dict(camera="locked",subject="readback"))
        self.assertEqual(len(calls),1)
        self.assertEqual(t.scene_db.execute(
            "select count(*) from versions where scope='blocking'").fetchone()[0],1)
        for role in ("director","music"):
            received=[]
            while (msg:=t.ledger.dispatch(role)):
                if msg["kind"]=="receipt":
                    received.append(json.loads(msg["body"])["version"])
                t.ledger.ack(msg)
            self.assertEqual(received,[approved])

    async def test_outbox_failure_rolls_back_publication_and_retry(self):
        t = self.t
        async def run(goal):
            await asyncio.sleep(0)
            return 8
        t.register("render", "motion", ["root"], run)
        t.scene_db.execute(
            "create trigger interrupt before insert on events "
            "when new.kind='receipt' and new.dst='music' "
            "begin select raise(abort, 'no space'); end"
        )
        results = await asyncio.gather(
            t.execute("render", "director"), t.execute("render", "music"),
            return_exceptions=True,
        )
        self.assertTrue(all("no space" in str(e) for e in results))
        self.assertFalse(t.ledger.head("render"))
        self.assertEqual(t.scene_db.execute(
            "select count(*) from events where kind='receipt'").fetchone()[0], 0)
        self.assertEqual(t.scene_db.execute(
            "select count(*) from versions where scope='render'").fetchone()[0], 0)
        t.scene_db.execute("drop trigger interrupt")
        self.assertEqual(await t.execute("render", "director"), 8)
        self.assertEqual(t.scene_db.execute(
            "select dst from events where kind='receipt'").fetchall()[0][0], "director")
        self.assertEqual(t.scene_db.execute(
            "select count(*) from events where kind='receipt'").fetchone()[0], 1)

    async def test_runtime_cycle_and_parallel_task(self):
        t = self.t

        async def a(goal):
            return await t.execute("b", "builder")

        async def b(goal):
            return await t.execute("a", "motion")

        async def c(goal):
            return 42

        for k, who, fn in [("a", "builder", a), ("b", "motion", b), ("c", "music", c)]:
            t.register(k, who, ["root"], fn)
        ret = await asyncio.wait_for(
            asyncio.gather(t.execute("a"), t.execute("c"), return_exceptions=True), 1
        )
        self.assertIn("cyclic wait", str(ret[0]))
        self.assertEqual(ret[1], 42)
        self.assertFalse(t._awaiting)

    async def test_cycle_does_not_starve_independent_scene(self):
        t = self.t
        # A guest process waits for its next input. Only the independent scene can release it.
        import sys
        started = asyncio.Event()
        guest = await asyncio.create_subprocess_exec(
            sys.executable, "-S", "-c", "print(input().upper(), flush=True)",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        async def capture(goal):
            started.set()
            return {"result":(await guest.stdout.readline()).decode().strip()}

        async def inspect(goal):
            await started.wait()
            return {"usable":[2]}

        async def paint(goal):
            self.assertFalse(t.ledger.head("pickup"))
            return {"frames":72, "event":t.snapshot("inspection")["usable"][0]}

        async def signal(goal):
            guest.stdin.write(b"recorded\n")
            await guest.stdin.drain()
            return {"ready":True}

        t.register("pickup","builder",["root"],capture)
        t.register("inspection","review",["root"],inspect)
        t.register("scene.2","motion",["inspection"],paint)
        t.register("release","director",["scene.2"],signal)
        t.register("a","motion",["b"],None)
        t.register("b","builder",["a"],None)
        try:
            with self.assertRaisesRegex(RuntimeError, "cyclic dependency"):
                await asyncio.wait_for(t.complete(["a","pickup","release"]),5)
            self.assertEqual(t.snapshot("pickup"), {"result":"RECORDED"})
            self.assertEqual(t.snapshot("scene.2"), {"frames":72,"event":2})
            self.assertFalse(t.ledger.head("a"))
            self.assertFalse(t.ledger.head("b"))
            self.assertTrue(t.scene_db.execute("select 1 from events where kind='cycle'").fetchone())
            await t.complete(["release"])
        finally:
            guest.stdin.close()
            await guest.wait()

    async def test_dynamic_cycle_allows_later_ready_work(self):
        t = self.t
        async def a(goal):
            return await t.execute("b","builder")
        async def b(goal):
            return await t.execute("a","motion")
        async def source(goal):
            await asyncio.sleep(.03)
            return 7
        async def finish(goal):
            return t.snapshot("source")+1
        for k,who,needs,fn in [("a","builder",["root"],a), ("b","motion",["root"],b),
                               ("source","review",["root"],source),("scene","motion",["source"],finish)]:
            t.register(k,who,needs,fn)
        with self.assertRaisesRegex(ValueError,"cyclic wait"):
            await t.complete(["a","scene"])
        self.assertEqual(t.snapshot("scene"),8)

    async def test_unequal_goals_not_coalesced(self):
        t = self.t
        wake = asyncio.Event()

        async def run(goal):
            await wake.wait()
            return goal

        t.register("unit", "motion", ["root"], run)
        task = asyncio.create_task(t.execute("unit", "director", "one"))
        await asyncio.sleep(0.01)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            await t.execute("unit", "music", "two")
        wake.set()
        self.assertEqual(await task, "one")

    async def test_repair_ownership(self):
        def route(kind, proved, live=True, target="builder", off=0):
            return classify_repair(
                dict(returnTo=target, kind=kind, task="inspect", scene=0),
                dict(events=[1] if live else []),
                dict(missing=[], offscreenPointer=off),
                proved,
            )["returnTo"]

        self.assertEqual(route("composition", True), "motion")
        self.assertEqual(route("source", True), "motion")
        self.assertEqual(route("source", False), "builder")
        self.assertEqual(route("source", None), "director")
        self.assertEqual(route("copy", False), "marketing")
        self.assertEqual(route("source", False, False), "motion")
        self.assertEqual(route("none", None, False, "none"), "none")

    async def test_unproved_copy_removed_without_retake(self):
        t = self.t
        l = t.ledger
        l.put("take", dict(raw="same"))
        l.put("cut", dict(scenes=[dict(events=[2])]), ["take"])
        l.put("artDirection", {}, ["cut"])
        l.put("typeMap", dict(copy={"0": "unproved"}), ["artDirection"])
        l.put("assembly", {}, ["typeMap"])
        l.put("candidate", {}, ["assembly"])
        before = [l.head(k) for k in ("take", "cut", "artDirection")]
        order = dict(returnTo="marketing", scene=0, kind="copy", task="withdraw")
        self.assertTrue(await revise(t, order))
        self.assertFalse(await revise(t, order))
        self.assertEqual(t.snapshot("typeMap")["copy"]["0"], "")
        self.assertEqual(before, [l.head(k) for k in ("take", "cut", "artDirection")])
        self.assertFalse(l.head("candidate"))

    async def test_graphic_claim_withdrawal_is_local(self):
        t = self.t
        l = t.ledger
        l.put("cut", dict(scenes=[dict(events=[])]))
        l.put("artDirection", {}, ["cut"])
        l.put("typeMap", dict(copy={}), ["artDirection"])
        l.put("assembly", {}, ["typeMap"])
        order = dict(returnTo="builder", scene=0, kind="copy", task="remove unverified benefit")
        decision = classify_repair(order, dict(events=[]),dict(missing=[],used=0),None)
        self.assertEqual(decision["returnTo"], "marketing")
        self.assertTrue(await revise(t,decision))
        self.assertEqual(t.snapshot("typeMap")["withdrawn"],["0"])
        self.assertFalse(l.head("assembly"))
        self.assertFalse(await revise(t,decision))

    async def test_no_capture_requirement_for_graphic_scene(self):
        order=dict(returnTo="builder",scene=0,kind="source",task="used=0")
        result=classify_repair(order,dict(events=[],words=""),dict(used=0,missing=[]),None)
        self.assertEqual(result["returnTo"],"none")

    async def test_evidence_overrides_incorrect_reviewer(self):
        scene=dict(events=[dict(id=3)])
        order=dict(returnTo="motion",scene=0,kind="source",task="missing result")
        failed=dict(missing=[3],offscreenPointer=0)
        self.assertEqual(classify_repair(order,scene,failed,False)["returnTo"],"builder")
        self.assertEqual(classify_repair(order,scene,failed,True)["returnTo"],"motion")
        self.assertEqual(classify_repair(order,scene,failed,None)["returnTo"],"director")

    async def test_stale_audio_and_lease(self):
        t = self.t
        l = t.ledger
        l.put("cut", 450)
        l.put("mixA", 1, ["cut"])
        l.put("mixB", 2, ["cut"])
        l.put("soundLock", 1, ["mixA", "mixB"])
        l.put("candidate", 1, ["soundLock"])
        l.put("cut", 451)
        for key in ("candidate", "mixA", "mixB", "soundLock"):
            self.assertFalse(l.head(key))

    async def test_ground_target_not_guessed(self):
        self.assertEqual(
            evidence(
                dict(
                    x=9,
                    y=9,
                    layers=[
                        [0, "toolbar", "all", 0, 0, 99, 99],
                        [1, "button", "publish", 8, 8, 4, 4],
                    ],
                )
            )["control"],
            "button publish",
        )
        self.assertIsNone(evidence(dict(op="key"))["control"])

    async def test_vote_rejects_missing_action(self):
        with self.assertRaisesRegex(ValueError, "unrecorded"):
            validate(
                dict(
                    idea="motion",
                    A=dict(bpm=90, arc="a"),
                    B=dict(bpm=100, arc="b"),
                    hits=[11],
                ),
                "music",
                dict(events=[dict(id=9)]),
            )

    async def test_arrangement_follows_evidence(self):
        def run(event):
            m = Mixer(1)
            p = Mixer(1)
            plan = dict(
                frames=30,
                scenes=[dict(id=0, start=0, end=30, events=[dict(time=event, id=1)])],
            )
            score = dict(parts=[dict(tracks={"sub": [], "felt": []})], sync=[1])
            items, beats = build_ensemble(
                m,
                p,
                plan,
                score,
                [[0.02, 0, "sub", 40, 0.4], [0.1, 0, "felt", 67, 0.3]],
                0.5,
            )
            return items, m.buf, p.buf

        a, m, p = run(0.3)
        b, n, q = run(0.3)
        np.testing.assert_array_equal(m, n)
        np.testing.assert_array_equal(p, q)
        self.assertEqual(a, b)
        self.assertGreater(np.abs(m).max(), 0)
        self.assertGreater(np.abs(p).max(), 0)
        self.assertNotEqual(a, run(0.5)[0])

    async def test_handoff_metadata(self):
        from studio_room import register
        from unittest.mock import AsyncMock, patch

        t = self.t
        for key in ("assets", "take", "plates"):
            t.ledger.put(key, {})
        t.ledger.put(
            "cut", dict(brand="test", idea="illustration", events=[], frames=510,
                        scenes=[dict(id=0,events=[],start=0,end=510,seconds=17,purpose="demo",words="")],
                        clips=[[0,510,0,0]])
        )

        async def answer(team, who, prompt, check, cap=1800):
            if who == "director":
                obj = dict(
                    decisions={k: "ok" for k in ("motion", "music", "builder")},
                    reason="bounds",
                    adopt=["reply-motion.0"],
                    native=[],
                    hits=[],
                )
            elif "alternative" in prompt:
                obj = dict(
                    decision="counter", reason="recording absent", alternative="brief",
                    edits=[[0,456,"remove unsupported hold"]]
                )
            elif who == "motion":
                obj = dict(idea="focus", to="builder", question="available?",
                           shots=[dict(treatment="ink",base="#111111",light="#ffffff",x=.5,y=.4,reveal=.5)])
            elif who == "music":
                obj = dict(
                    idea="intro",
                    to="none",
                    A=dict(bpm=90, arc="fade"),
                    B=dict(bpm=150, arc="punch"),
                    hits=[],
                )
            else:
                obj = dict(idea="no source", limits=["no image"], to="none")
            check(obj)
            return obj

        with patch("studio_room.ask", side_effect=answer) as mock:
            register(t)
            await t.complete(["concert"])
            self.assertEqual(len(t.snapshot("concert")["replies"]), 1)
            from phrasing import performed
            self.assertEqual(performed(t)["frames"],456)
            self.assertEqual(t.snapshot("cut")["frames"],510)
            self.assertEqual(mock.await_count, 5)
            register(t)
            await t.complete(["concert"])
            self.assertEqual(mock.await_count, 5)

    async def test_dispatch_ignores_internal_events(self):
        from service import latest_message

        with self.t.scene_db:
            l = self.t.ledger
            l.event("progress", "runtime", "client", dict(message="next"))
            l.event("assignment", "builder", "music", dict(goal="proposal"))
        self.assertEqual(latest_message(self.t.path), "next")
