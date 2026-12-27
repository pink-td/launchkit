import unittest, tempfile, asyncio, sqlite3, os
from pathlib import Path
from unittest.mock import patch
import writers
from writers import Crew, Ledger
from sequence import compile_cut, editorial_ids, unique_actions
from picture import check_frames, validate_preview
from score import check_score
from choreography import validate_type


class Timelines(unittest.TestCase):
    def setUp(self):
        self.data = dict(
            duration=4,
            events=[
                dict(id=i, op="click", at=1 + i, until=1.7 + i, x=20, y=30)
                for i in range(2)
            ],
        )

    def edit(self, shots):
        return compile_cut(
            dict(
                brand="Example",
                idea="proof",
                art={},
                scenes=[
                    dict(seconds=d, use=use, visual="art", purpose="result")
                    for d, use in shots
                ],
            ),
            self.data,
        )

    def test_independent_lengths(self):
        for seconds in [15, 28.5, 49, 86, 120]:
            p = self.edit([(seconds - 3, []), (3, [0, 1])])
            self.assertEqual(p["frames"], round(seconds * 30))
            self.assertEqual(
                [a[1] for a in p["clips"][:-1]], [a[0] for a in p["clips"][1:]]
            )
            for e in p["events"]:
                self.assertLessEqual(e["begin"], 30 * e["time"])
                self.assertLess(30 * e["time"], e["stop"])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            self.edit([(12, []), (2, [1]), (2, [1])])

    def test_unknown(self):
        with self.assertRaises(ValueError):
            self.edit([(13, []), (2, [9])])

    def test_real_proof_before_admission(self):
        data = {
            "events": [
                dict(op=k, id=i, transitionKey=h)
                for i, (k, h) in enumerate(
                    [("open", 1), ("drag", 2), ("drag", 2), ("reload", 3), ("drag", 4)]
                )
            ]
        }
        self.assertEqual(editorial_ids(data, list(range(5))), [1, 4])

    def test_no_double_count(self):
        a = unique_actions(
            [
                dict(seconds=3, use=[1]),
                dict(seconds=4, use=[1]),
                dict(seconds=12, use=[]),
            ],
            [1],
        )
        self.assertEqual(len(a), 2)

    def test_concept_minimum(self):
        with self.assertRaises(ValueError):
            unique_actions([dict(seconds=12, use=[1]), dict(seconds=12, use=[1])], [1])

    def test_review_notice(self):
        from review_export import disputed

        self.assertEqual(
            disputed({"issues": [{"scene": "Scene 3/4"}, {"scene": 0}]}), {0, 3, 4}
        )

    def test_local_library(self):
        import wave, score

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "silent.wav"
            with wave.open(str(path), "wb") as wav:
                wav.setparams((1, 2, 12000, 0, "NONE", ""))
                wav.writeframes(bytes(12000 * 2 * 16))
            self.assertEqual(score.describe(path)["seconds"], 16)
            with patch.dict(os.environ, {"LK_MUSIC": d}):
                self.assertFalse(score.catalog())

    def test_stereo_mix(self):
        from mastering import space
        import numpy as np

        sample = np.zeros((24000, 2), np.float32)
        sample[100] = 0.7
        result = space(sample, 106)
        np.testing.assert_array_equal(result, space(sample, 106))
        self.assertEqual(sample.shape, result.shape)
        self.assertTrue(np.isfinite(result).all())
        self.assertGreater(abs(result[1700:]).max(), 0)

    def test_reject_wait(self):
        self.data["events"][1]["op"] = "wait"
        with self.assertRaises(ValueError):
            self.edit([(13, []), (2, [1])])

    def test_too_short_or_long(self):
        for d in [8, 120]:
            with self.assertRaises(ValueError):
                self.edit([(d, []), (2, [1])])

    def test_no_fake_ui(self):
        p = self.edit([(13, []), (2, [1])])
        with self.assertRaises(ValueError):
            validate_preview(dict(scenes=check_frames(p, [])))

    def test_credit_is_not_an_operation(self):
        p = self.edit([(13, []), (2, [1])])
        report = check_frames(
            p, [dict(i=410, used=True, text=[], marks=[dict(copy="Title")])]
        )
        self.assertTrue(all(x["missing"] == [] for x in report))

    def test_broken_audio(self):
        with self.assertRaises(ValueError):
            check_score(dict(parts=[dict(tracks={"bass": []})]), 1)

    def test_bad_color(self):
        with self.assertRaises(ValueError):
            validate_type(dict(typeMap={"0": dict(size=100, ink="#FFFNaN")}))


class Projects(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.t = Crew.__new__(Crew)
        t.path = Path(self.tmp.name)
        t.board = {}
        t.claims = {}
        t.active = set()
        t.guard = asyncio.Lock()
        t.ledger = Ledger(t.path)
        t.scene_db = t.ledger.db
        t.notify = lambda _: None
        t.ledger.put("root", 1)

    async def asyncTearDown(self):
        self.t.scene_db.close()
        self.tmp.cleanup()

    async def test_artifact_gate(self):
        async def empty(goal):
            return {"decision": "will deliver later"}

        self.t.register("proof", "builder", ["root"], empty, lambda v: "frames" in v)
        with self.assertRaises(ValueError):
            await self.t.complete(["proof"])
        self.assertFalse(self.t.ledger.head("proof"))

    async def test_payment_pause_preserves_attempts(self):
        async def blocked(goal):
            raise RuntimeError("DeepSeek HTTP 402")

        self.t.register("meter", "director", ["root"], blocked)
        with self.assertRaisesRegex(RuntimeError, "402"):
            await self.t.complete(["meter"])
        self.assertEqual(
            self.t.scene_db.execute("select attempt from jobs").fetchone()[0], 0
        )

    async def test_direct_request(self):
        from unittest.mock import AsyncMock

        self.t.ledger.put("repository", "source")
        self.t.ledger.put("request", "")
        self.t.ask = AsyncMock(return_value="checked")
        answer = await self.t.consult("motion", "music", "cue?", "context")
        self.assertIn("checked", answer)
        self.assertEqual(
            tuple(self.t.scene_db.execute("select src,dst,state from jobs").fetchone()),
            ("motion", "music", "accepted"),
        )

    async def test_parallel_with_rework(self):
        t = self.t
        pending = asyncio.Event()

        async def take(goal):
            await asyncio.wait_for(pending.wait(), 2)
            return dict(record=goal)

        async def score(goal):
            pending.set()
            return dict(wav="hash")

        t.register("gold", "builder", ["root"], take)
        t.register("track", "music", ["root"], score)
        await t.complete(["gold", "track"])
        before = t.ledger.head("track")
        t.ledger.put("edit", "old", ["track", "gold"])
        await t.execute("gold", "motion", "retake", True)
        self.assertFalse(t.ledger.head("edit"))
        self.assertEqual(t.ledger.head("track"), before)
        self.assertEqual(t.snapshot("gold")["record"], "retake")

    async def test_cycle(self):
        t = self.t
        t.register("A", "builder", ["B"], None)
        t.register("B", "research", ["A"], None)
        with self.assertRaises(RuntimeError):
            await t.complete(["A"])

    async def test_repeated_resume(self):
        values = []

        async def deliver(goal):
            values.append(goal)
            return {"ready": True}

        self.t.register("test", "director", ["root"], deliver)
        for i in range(3):
            await self.t.complete(["test"])
        self.assertEqual(len(values), 1)


if __name__ == "__main__":
    unittest.main()
