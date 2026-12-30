from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import service
from source import load,save


class Restart(TestCase):
    def setUp(self):
        root=Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(service,"ROOT",root))
        self.enterContext(patch.object(service,"REG",root/"registry.db"))
        self.start=self.enterContext(patch.object(service,"start"))
        self.i=service.create("https://github.com/example/app")
        self.path=Path(service.find(self.i)["path"])
        self.path.mkdir(parents=True)
        self.folder=self.path.parent
        self.token="a"*32

    def running(self):
        with service.connect() as db:
            db.execute("update projects set state='running',pid=?,lease=? where id=?",
                       (os.getpid(),self.token,self.i))

    def test_wrong_worker_and_inventory_are_rejected(self):
        self.running()
        self.assertFalse(service.claim_worker(self.i,self.token,54,"other/app",self.path))
        self.assertFalse(service.claim_worker(self.i,self.token,54,"example/app",self.folder))
        self.assertEqual(service.find(self.i)["pid"],os.getpid())
        self.assertEqual(len(service.inventory(self.i)["missing"]),3)
        save(self.folder/"worker-entry.json",dict(job="old",repo="example/app",folder=str(self.path)))
        with self.assertRaisesRegex(ValueError,"another job"):
            service.inventory(self.i)
        with service.connect() as db:
            db.execute("update projects set path=? where id=?",(str(self.folder),self.i))
        with self.assertRaisesRegex(ValueError,"registry"):
            service.inventory(self.i)

    def test_two_cancel_calls_then_restart(self):
        self.running()
        with ThreadPoolExecutor(2) as pool:
            states=list(pool.map(lambda _:service.action(self.i,"cancel")["state"],range(2)))
        self.assertEqual(states,["stopping","stopping"])
        with patch("service.alive",return_value=False):
            self.assertEqual(service.status(self.i)["state"],"cancelled")
        self.start.assert_not_called()
        self.assertFalse(service.claim_worker(self.i,self.token,55,"example/app",self.path))
        self.assertEqual(service.action(self.i,"resume")["state"],"queued")
        self.start.assert_called_once_with(self.i)
        self.assertFalse((self.folder/"cancel").exists())

    def test_stale_owner_and_pid_handoff(self):
        self.running()
        old=service.find(self.i)
        self.assertTrue(service.claim_worker(self.i,self.token,888,"example/app",self.path))
        with patch("service.alive",return_value=False):
            service.recover(old)
        self.assertEqual(service.find(self.i)["pid"],888)
        stale="b"*32
        save(self.folder/("state-"+stale+".json"),dict(state="review"))
        self.assertFalse(service.finish(self.i,stale,self.folder))
        self.assertFalse((self.folder/"state.json").exists())
        self.assertTrue(service.finish(self.i,self.token,self.folder))
        self.assertEqual(service.find(self.i)["state"],"incomplete")

    def test_billing_pause_preserves_work_and_requires_explicit_resume(self):
        import costs,sqlite3
        from contextlib import closing
        self.running()
        with closing(sqlite3.connect(self.path/"ledger.db")) as db:
            costs.initialise(db)
            rid=costs.reserve(db,"motion","model",dict(max_tokens=50))
            costs.settle(db,rid,"billing")
            save(self.folder/("state-"+self.token+".json"),dict(state="incomplete",failure="billing"))
            with patch("service.alive",return_value=False):
                self.assertTrue(service.status(self.i)["billing"])
            self.start.assert_not_called()
            self.assertTrue(db.execute("select 1 from spending_pause").fetchone())
            service.action(self.i,"resume")
            self.assertIsNone(db.execute("select 1 from spending_pause").fetchone())
            self.assertEqual(db.execute("select status from requests where id=?",(rid,)).fetchone()[0],"billing")
        self.start.assert_called_once_with(self.i)
