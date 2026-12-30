"""Run locally without network or project API keys."""

import tempfile, unittest, os
from hub import Ledger, Path, load, save


class Faults(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.f = Path(self.tmp.name)
        self.l = Ledger(self.f)

    def tearDown(self):
        self.l.db.close()
        self.tmp.cleanup()

    def test_ack_replay(self):
        l = self.l
        with l.db:
            l.event("finding", "motion", "builder", dict(scope="take-2", reason="clip"))
        a = l.dispatch("builder", -1)
        l.db.close()
        l = self.l = Ledger(self.f)
        b = l.dispatch("builder")
        with self.assertRaises(ValueError):
            l.ack(a)
        l.ack(b)
        self.assertIsNone(l.dispatch("builder"))
        self.assertEqual(l.db.execute("select count(*) from findings").fetchone()[0], 1)

    def test_parallel_local_rework(self):
        l = self.l
        n = l.intent("motion", "builder", "reshoot")
        l.intent("builder", "review", "does it match?", parents=(n,))
        l.intent("director", "music", "keep mixing")
        j = l.claim("builder", -1)
        self.assertIsNone(l.claim("review"))
        m = l.claim("music")
        l.deliver(m, "mix")
        l.review(m["id"], "director", True, "ok")
        k = l.claim("builder")
        with self.assertRaises(ValueError):
            l.deliver(j, "expired")
        l.deliver(k, "take-2")
        with self.assertRaises(ValueError):
            l.review(n, "director", True, "incorrect actor")
        l.review(n, "motion", True, "received")
        self.assertEqual(l.claim("review")["goal"], "does it match?")

    def test_idempotency_and_budget(self):
        l = self.l
        self.assertEqual(
            l.intent("director", "builder", "a"), l.intent("director", "builder", "a")
        )
        self.assertIsNone(l.intent("director", "builder", "x", parents=(8,)))
        self.assertIsNone(l.intent("director", "director", "loop"))
        self.assertIsNone(l.intent("music", "motion", "hint", limit=1))
        self.assertEqual(l.db.execute("select count(*) from intents").fetchone()[0], 5)

    def test_cas(self):
        l = self.l
        ver = l.put("row", 1)
        l.put("shot", 2, ["row"])
        m = l.put("score", 4)
        l.put("release", 5, ["shot", "score"])
        with self.assertRaises(ValueError):
            l.put("row", 5, ["release"])
        l.put("row", 6, expected=ver)
        self.assertFalse(l.head("release"))
        self.assertFalse(l.head("shot"))
        self.assertEqual(l.head("score"), m)
        with self.assertRaises(ValueError):
            l.put("row", 3, expected=ver)

    def test_roll_back(self):
        l = self.l
        with self.assertRaises(RuntimeError):
            with l.db:
                l.event("save", "director", "builder", {})
                raise RuntimeError()
        self.assertIsNone(l.dispatch("builder"))

    def test_progress_hides_worker_output(self):
        import service
        from unittest.mock import patch
        p=dict(state="running",path=str(self.f))
        for message in ("private exception details","motion · private file location"):
            with patch.object(service,"latest_message",return_value=message):
                self.assertNotIn("private",service.project_message(p,False))
        with patch.object(service,"latest_message",return_value="builder · take"):
            self.assertIn("录制",service.project_message(p,False))

    def test_application(self):
        from fastapi.testclient import TestClient
        from unittest.mock import patch
        import service as s

        with (
            patch.object(s, "REG", self.f / "test.db"),
            patch.object(s, "ROOT", self.f),
            patch.object(s, "start") as launch,
            TestClient(s.app) as c,
        ):
            payload = dict(url="https://github.com/test/fixture", prompt="", nonce="A")
            p = c.post("/projects", json=payload).json()
            i = p["id"]
            path = "/projects/" + i
            self.assertEqual(c.post("/projects", json=payload).json()["id"], i)
            self.assertEqual(
                c.post(
                    "/projects", json=dict(payload, url="https://github.com/test/other")
                ).status_code,
                409,
            )
            launch.assert_called_once_with(i)
            self.assertEqual(s.find(i)["brief"],"")
            self.assertEqual(c.post(path + "/cancel").json()["state"], "cancelled")
            self.assertEqual(c.post(path + "/resume").json()["state"], "queued")
            self.assertEqual(c.get(path + "/media/service.py").status_code, 404)
            self.assertEqual(
                c.post(
                    "/projects", json=dict(payload, url="http://localhost")
                ).status_code,
                422,
            )
            self.assertEqual(
                c.get(
                    "/projects", headers={"Origin": "https://external.example"}
                ).status_code,
                403,
            )
            self.assertEqual(
                c.post(
                    path + "/feedback", json=dict(at=1, version="old", reason="cut")
                ).status_code,
                409,
            )
            self.assertEqual(c.get("/").status_code, 200)


if __name__ == "__main__":
    unittest.main()
