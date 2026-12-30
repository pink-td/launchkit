"""Offline-only checks. Fake HTTP client, synthetic source, no user keys."""

import asyncio, io, json, sqlite3, tempfile, unittest, zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import costs, working_set, httpx
from writers import Ledger, Crew
from sequence import compile_cut, unique_actions


class Checks(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.p = Path(self.root.name)
        self.ledger = Ledger(self.p)
        self.db = self.ledger.db
        self.t = SimpleNamespace(
            ledger=self.ledger,
            billing_blocked=False,
            path=self.p,
            notify=lambda x: None,
            emit=lambda *a: None,
            client=SimpleNamespace(post=AsyncMock()),
        )
        self.t.client.post.return_value = httpx.Response(
            200,
            json=dict(
                id="test",
                usage=dict(total_tokens=88, prompt_tokens=76, completion_tokens=12),
                choices=[dict(message=dict(content="OK"), finish_reason="stop")],
            ),
        )
        costs.initialise(self.db)
        self.offline = patch.dict("os.environ", LK_OFFLINE="0")
        self.offline.start()

    async def asyncTearDown(self):
        self.offline.stop()
        self.db.close()
        self.root.cleanup()

    async def call(self):
        return await costs.invoke(
            self.t,
            "motion",
            [dict(content="fake")],
            [],
            50,
            ("unused", "test", "fixture"),
        )

    async def test_offline_disables_calls(self):
        with patch.dict("os.environ", LK_OFFLINE="1"):
            with self.assertRaises(costs.Halt):
                await self.call()
        self.t.client.post.assert_not_awaited()
        self.assertEqual(
            self.db.execute("select count(*) from requests").fetchone()[0], 0
        )

    async def test_throttle_is_bounded(self):
        self.t.client.post.return_value = httpx.Response(429)
        with patch("costs.asyncio.sleep", new_callable=AsyncMock) as sleeper:
            with self.assertRaisesRegex(costs.Halt, "429"):
                await self.call()
        self.assertEqual(sleeper.await_count, 2)
        attempts=sorted(costs.reconcile(self.db)["requests"],key=lambda r:r["attempt"])
        self.assertEqual([a["retry_reason"] for a in attempts],[None,"rate_limit","rate_limit"])
        self.assertEqual(len({a["invocation"] for a in attempts}),1)
        self.assertEqual(
            [a.kwargs["json"]["model"] for a in self.t.client.post.await_args_list],
            ["fixture"] * 3,
        )
        self.assertEqual(
            tuple(
                self.db.execute(
                    "select count(*),sum(total) from requests where status='rate_limit'"
                ).fetchone()
            ),
            (3, 0),
        )

    async def test_truncation_accounts_both_requests(self):
        partial = httpx.Response(
            200,
            json=dict(
                id="partial",
                usage=dict(total_tokens=33),
                choices=[dict(finish_reason="length", message=dict(content="cut"))],
            ),
        )
        self.t.client.post.side_effect = [partial, self.t.client.post.return_value]
        self.assertEqual((await self.call())["content"], "OK")
        self.assertEqual(
            tuple(
                self.db.execute("select count(*),sum(total) from requests").fetchone()
            ),
            (2, 121),
        )
        self.assertEqual(self.t.client.post.await_count, 2)
        self.assertEqual(self.db.execute("select retry_reason from request_attempts where attempt=2").fetchone()[0],"length")
        self.assertTrue(
            all(
                x.kwargs["json"]["model"] == "fixture"
                for x in self.t.client.post.await_args_list
            )
        )

    async def test_read_error_persists_on_restart(self):
        self.t.client.post.side_effect = httpx.ReadError("interrupted")
        with self.assertRaises(costs.Halt):
            await self.call()
        self.db.close()
        self.t.ledger = self.ledger = Ledger(self.p)
        self.db = self.ledger.db
        costs.initialise(self.db)
        with self.assertRaises(costs.Halt):
            await self.call()
        self.assertEqual(self.t.client.post.await_count, 1)
        self.assertEqual(costs.report(self.db)[0]["unknown"], 1)

    async def test_duplicate_and_unknown_cache(self):
        await self.call()
        await self.call()
        self.assertEqual(
            tuple(
                self.db.execute(
                    "select sum(total),sum(cached) from requests"
                ).fetchone()
            ),
            (88, None),
        )

    async def test_restart_after_402(self):
        self.t.client.post.return_value = httpx.Response(402)
        with self.assertRaisesRegex(costs.Halt, "402"):
            await self.call()
        self.t.billing_blocked = False
        self.db.close()
        self.ledger = self.t.ledger = Ledger(self.p)
        self.db = self.ledger.db
        costs.initialise(self.db)
        with self.assertRaisesRegex(costs.Halt, "402"):
            await self.call()
        self.assertEqual(self.t.client.post.await_count, 1)

    async def test_timeout_never_retried(self):
        self.t.client.post.side_effect = httpx.ReadTimeout("fixture")
        for _ in range(2):
            with self.assertRaises(costs.Halt):
                await self.call()
        self.assertEqual(self.t.client.post.await_count, 1)
        self.assertEqual(costs.report(self.db)[0]["unknown"], 1)

    async def test_parallel_spend(self):
        with self.db:
            self.db.execute("update cost_policy set max_tokens=300")
        first = costs.reserve(self.db, "director", "m", {"max_tokens": 50})
        other = Ledger(self.p)
        try:
            with self.assertRaises(costs.Halt):
                costs.reserve(other.db, "music", "m", {"max_tokens": 51})
        finally:
            other.db.close()
        costs.settle(
            self.db, first, "received", dict(id="x", usage=dict(total_tokens=20))
        )
        self.assertTrue(costs.reserve(self.db, "music", "m", {"max_tokens": 51}))

    async def test_stale_claim_never_publishes(self):
        l = self.ledger
        l.put("x", 1)
        l.intent("director", "motion", "test")
        job = l.claim("motion", ttl=-1)
        with self.assertRaisesRegex(ValueError, "expired"):
            l.commit_task(job, "x", 2, [], [], l.head("x"))
        self.assertEqual(
            self.db.execute("select count(*) from versions where scope='x'").fetchone()[
                0
            ],
            1,
        )

    async def test_context_reference(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as z:
            z.writestr("x/a.js", "z" * 4800 + "needle")
            self.t.z = z
            self.t.files = working_set.readable(z.infolist())
            ws = working_set.Workspace(self.t)
            r = ws.remember("read", ws.read("a.js", 0))
            ws.pack()
            self.assertEqual(json.loads(ws.read("a.js", 120))["start"], 3500)
            self.assertIn("needle", ws.read("a.js", 3500))
            self.assertIn("a.js", ws.search("needle"))
            ws.remember("debug", "x" * 8000)
            ws.pack()
            self.assertEqual(json.loads(ws.read("a.js", 0))["start"], 0)
            self.assertIn("zzz", ws.expand(r))

    async def test_duration(self):
        shots = [
            dict(seconds=n, use=u, purpose="result", visual="proof")
            for n, u in [(2, []), (7, [0]), (43, [])]
        ]
        events = [dict(id=0, op="drag", at=1, until=6)]
        actual = unique_actions(shots, [0])
        plan = compile_cut(
            dict(brand="X", idea="story", art={}, scenes=actual),
            dict(duration=7, events=events),
        )
        self.assertEqual(plan["frames"], 1560)
        self.assertEqual(plan["scenes"][0]["end"], 60)

    async def test_restart_scoped_context(self):
        self.t.scene_db = self.db
        first = working_set.Workspace(self.t)
        first.bind("research", "task")
        ref = first.remember("read", "example" * 4000)
        self.assertLess(len(first.pack(500)), 900)
        second = working_set.Workspace(self.t)
        second.bind("research", "task")
        self.assertIn("example", second.expand(ref, 51))
        second.bind("research", "other")
        third = working_set.Workspace(self.t)
        third.bind("motion", "task")
        with self.assertRaises(KeyError):
            third.expand(ref)
        self.ledger.put("request", "changed")
        third.bind("research", "task")
        with self.assertRaises(KeyError):
            third.expand(ref)

    async def test_layer_integrity(self):
        from plates import assess
        from PIL import Image

        plate = Image.new("RGBA", (100, 100), "white")
        obj = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        obj.paste((0, 30, 80, 255), (30, 20, 60, 70))
        before = Image.alpha_composite(plate, obj)
        self.assertEqual(assess(before, plate, obj, (30, 20, 60, 70))[3], 0)
        with self.assertRaises(ValueError):
            assess(before, before, obj, (30, 20, 60, 70))
        with self.assertRaises(ValueError):
            assess(before, plate, obj, (0, 0, 8, 8))
        plate.paste("red", (0, 0, 25, 25))
        with self.assertRaises(ValueError):
            assess(before, plate, obj, (30, 20, 60, 70))

    async def test_spatial_track(self):
        from plates import tracks

        p = dict(
            scenes=[
                dict(events=[dict(id=2, time=1, stop=90)], end=90),
                dict(events=[], end=140),
            ]
        )
        a = dict(
            objects=[
                dict(id="a", event=2, bounds=[20, 30, 100, 180], subject="a", plate="b")
            ]
        )
        track = tracks(p, a, dict(carry=[dict(id="a", x=0.5, y=540)]))[0]
        self.assertEqual(
            (track["x"], track["y"], track["crossScene"]), (960, 540, True)
        )
        self.assertFalse(tracks(p, a, dict(carry=[dict(id="unknown")])))
        p["scenes"][0]["events"][0]["time"] = 2.96
        self.assertFalse(tracks(p, a, dict(carry=[dict(id="a")])))

    async def test_business_identity(self):
        from location_unit import state_proof

        def row(ts, method, path, result=None, body=None):
            return dict(
                method=method,
                status=200,
                path=path,
                body=body or {},
                result=result or [],
                ts=ts,
            )

        a, b, c = dict(id=1, flag=True), dict(id=2, flag=True), dict(id=1, flag=False)
        rows = [row(1, "GET", "inventory", [a, b]), row(2, "PATCH", "update", body=c)]
        self.assertFalse(state_proof(rows)["readWriteRead"])
        self.assertFalse(
            state_proof(rows + [row(3, "GET", "inventory", [c])])["readWriteRead"]
        )
        self.assertTrue(
            state_proof(rows + [row(3, "GET", "inventory", [c, b])])["readWriteRead"]
        )

    async def test_pickup_is_additive(self):
        from writers import lost_actions

        a = dict(id=0, op="click", changed=[1, 2, 3, 4])
        b = dict(a, id=1, op="type")
        self.assertTrue(lost_actions({"events": [a, b]}, {"events": [a, a]}))
        self.assertFalse(lost_actions({"events": [a]}, {"events": [a, b]}))

    async def test_review_budget_survives_restart(self):
        from premiere import revision_stop

        self.ledger.intent("review", "director", "cut recompose")
        self.assertTrue(revision_stop(self.db, "director"))
        self.assertFalse(revision_stop(self.db, "motion"))
        for n in range(3):
            self.ledger.put("repair." + str(n), dict(scene=n))
        self.assertTrue(revision_stop(self.db, "motion"))


if __name__ == "__main__":
    unittest.main()
