import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import build
from source import save, sha, load
from writers import Crew


class FrozenJob(unittest.IsolatedAsyncioTestCase):
    repo = "sample/demo"

    def publish(self, revision):
        z = self.root / "source.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("root/sample.py", revision)
            f.comment = revision.encode("ascii")
        save(self.root / "info.json", dict(repo=self.repo, ref=revision,
             bytes=z.stat().st_size, hash=sha(z), errors=["not persisted"]))

    async def asyncSetUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.enterContext(patch.dict(os.environ, LK_OFFLINE="1", LK_DIRECTION="director",
                                     LK_BRIEF="", LK_CALL_LIMIT="21", LK_REPOSITORY=""))
        self.enterContext(patch.object(build, "ROOT", self.root / "first"))
        self.fetch = self.enterContext(patch.object(build, "get", return_value=self.root))
        self.publish("a"*40)

    async def run_job(self):
        t = Crew(self.repo)
        try:
            manifest = t.snapshot("baseline")
            self.assertEqual(manifest["source"]["ref"], t.read("sample.py"))
            self.assertEqual(build.pinned(self.repo), t.src)
            self.assertEqual(t.snapshot("repository"), manifest["source"])
            self.assertEqual(t.scene_db.execute("select max_calls from cost_policy").fetchone()[0],
                             manifest["calls"])
            return manifest
        finally:
            await t.close()

    async def test_changed_head_and_clean_revision(self):
        a = await self.run_job()
        self.publish("b"*40)
        os.environ["LK_CALL_LIMIT"] = "999"
        self.assertEqual(a, await self.run_job())
        self.assertEqual(self.fetch.call_count, 1)
        self.assertEqual(a["calls"], 21)
        self.assertNotIn("errors", a["source"])
        with patch.object(build, "ROOT", self.root / "next"):
            b = await self.run_job()
            self.assertEqual(b["source"]["ref"], "b"*40)
            self.assertNotEqual(a["source"]["hash"], b["source"]["hash"])

    async def test_refuse_mismatch(self):
        await self.run_job()
        for env in (dict(LK_REPOSITORY=self.repo, LK_REV="b"*40),
                    dict(LK_DIRECTION="legacy"), dict(LK_BRIEF="other")):
            with patch.dict(os.environ, **env), self.assertRaises(ValueError):
                Crew(self.repo)
        z = build.pinned(self.repo)
        z.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            Crew(self.repo)
        self.assertEqual(self.fetch.call_count, 1)

    async def test_manifest_budget_cannot_be_rewritten(self):
        await self.run_job()
        path = build.area(self.repo) / "baseline" / "manifest.json"
        save(path, dict(load(path), calls=999))
        with self.assertRaisesRegex(ValueError, "original ledger"):
            Crew(self.repo)

    async def test_bad_metadata(self):
        p = self.root / "info.json"
        save(p, dict(load(p), ref="b"*40))
        with self.assertRaisesRegex(ValueError, "archive revision"):
            Crew(self.repo)
        self.assertFalse((build.area(self.repo) / "baseline").exists())
