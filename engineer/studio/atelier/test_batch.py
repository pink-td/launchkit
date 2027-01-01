import asyncio
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from check_batch import check_first, register, request_sample


class Batch(TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.record = dict(repo="a/b", batch="one", version="v1", media="sha", source="s",
                           kind="first", official=True, prompt=False, sample=dict(request="q"))
        self.first = register(self.db, self.record)

    def test_first_cannot_be_replaced_or_reclassified(self):
        for change in [dict(repo="other", prompt=True), dict(official=False), dict(sample=None)]:
            with self.assertRaises(ValueError):
                register(self.db, dict(self.record, **change))
        with self.assertRaises(ValueError):
            register(self.db, self.record, edits="manual")
        with self.assertRaises(sqlite3.IntegrityError):
            register(self.db, dict(self.record, repo="A/B", batch="two"))
        with self.assertRaises(sqlite3.IntegrityError):
            register(self.db, dict(self.record, kind="control"), edits="manual")

    def test_linked_exports_and_interventions(self):
        for kind in ("control", "development", "pickup"):
            row = dict(self.record, kind=kind, batch=kind, media=kind)
            parent = self.first if kind == "pickup" else None
            with self.assertRaises(ValueError):
                register(self.db, row, parent)
            register(self.db, row, parent, "changed action")
        offline = dict(self.record, kind="offline", version="assembly")
        register(self.db, offline, self.first)
        for change in (dict(source="wrong"), dict(repo="wrong"), dict(batch="new")):
            with self.assertRaises(ValueError):
                register(self.db, dict(offline, **change), self.first)
        with self.assertRaises(ValueError):
            register(self.db, dict(offline, kind="pickup"), edits="retake")
        self.assertEqual(self.db.execute("select count(distinct kind) from runs").fetchone()[0], 5)

    def test_injected_target_does_not_match_frozen_request(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        (folder / "baseline").mkdir()
        with ZipFile(folder / "baseline/source.zip", "w") as z:
            z.writestr("r/src/main.js", "export function apply() {}")
        events = sqlite3.connect(folder / "events.db")
        with events:
            events.execute("create table events(id,body,kind,sender,target)")
            events.execute("insert into events values(1,?,'request','runtime','research')",
                           (json.dumps("changed objective"),))
        events.close()
        self.db.execute("create table requests(id,model,signature,role,task,ts)")
        self.db.execute("insert into requests values(1,'model','different','research','understanding',1)")
        with self.assertRaisesRegex(ValueError, "research request changed"):
            asyncio.run(request_sample(folder, self.db))

    def test_first_uses_original_project_order_and_feedback(self):
        self.db.execute("create table projects(id,path,brief,state,repo)")
        self.db.execute("create table feedback(project)")
        for job in ("original", "rerun"):
            path = Path.cwd() / job / "film"
            self.db.execute("insert into projects values(?,?,'','review','a/b')", (job, str(path)))
        original = Path.cwd() / "original" / "film"
        check_first(self.db, original, "a/b")
        with self.assertRaises(ValueError):
            check_first(self.db, path, "a/b")
        self.db.execute("insert into feedback values('original')")
        with self.assertRaises(ValueError):
            check_first(self.db, original, "a/b")
