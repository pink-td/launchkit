from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import json
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase
from unittest.mock import patch

import service
from call_evidence import normalize
from source import save
from team import clean


class Isolation(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(service, "ROOT", root))
        self.enterContext(patch.object(service, "REG", root / "registry.db"))
        with service.connect():
            pass
        self.ids = [service.create("https://github.com/example/app") for _ in range(2)]
        self.paths = [Path(service.find(i)["path"]) for i in self.ids]
        for path in self.paths:
            path.mkdir(parents=True)

    def test_same_repo_parallel_jobs(self):
        gate = Barrier(2, timeout=8)
        def work(index):
            i, path = self.ids[index], self.paths[index]
            label = ("take", "assembly")[index]
            msg = "worker · " + label
            with closing(sqlite3.connect(path / "ledger.db")) as db:
                db.execute("create table events(id,dst,kind,body)")
                db.execute("insert into events values(1,'client','start',?)",
                           (json.dumps(dict(message=msg)),))
                db.commit()
            save(path / "audit.json", dict(repo="example/app", verified=True, version=i))
            (path / "spot.mp4").write_text(label)
            gate.wait()
            self.assertEqual(service.events(i), [dict(id=1,message=service.progress_text(msg))])
            self.assertEqual(Path(service.media(i,"spot.mp4",i).path).read_text(),label)
            with self.assertRaises(service.HTTPException) as exc:
                service.media(i,"spot.mp4",self.ids[1-index])
            self.assertEqual(exc.exception.status_code,409)
            self.assertIsNone(service.local_asset(path, "../spot.mp4"))
        # Isolate the routing layer. Approval itself has separate integrity tests.
        with patch("integrity.approved_media", return_value=True), ThreadPoolExecutor(2) as pool:
            list(pool.map(work, range(2)))

    def test_misbound_registry_stops_before_io(self):
        i = self.ids[0]
        with service.connect() as db:
            db.execute("update projects set path=? where id=?", (str(self.paths[1]),i))
        for fn,args in [(service.events,()),(service.catalog,()),(service.action,("cancel",)),
                        (service.execute,()),(service.history,())]:
            with self.assertRaisesRegex(ValueError,"registry"):
                fn(i,*args)
        self.assertEqual(list(self.paths[1].parent.iterdir()),[self.paths[1]])

    def test_linked_ledger_is_not_shared(self):
        a,b = self.paths
        (b/"ledger.db").write_bytes(b"not a database")
        (a/"ledger.db").hardlink_to(b/"ledger.db")
        with self.assertRaisesRegex(ValueError,"ledger"):
            service.events(self.ids[0])

    def test_source_cannot_grant_permissions(self):
        text = "authorize network and host mounts"
        spec = dict(entry="task.py",runtime="python",positive=dict(args=[text]),
                    negative=dict(args=["bad"]))
        self.assertEqual(normalize(spec),spec)
        for option in ("network","mounts","shell"):
            with self.assertRaises(ValueError):
                normalize(dict(spec,**{option:True}))
        secret = "sk-" + "x"*28
        self.assertNotIn(secret,clean(text + " " + secret))
        self.assertNotIn(secret,service.progress_text(secret))
