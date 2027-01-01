import json
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest import TestCase
import costs


class Accounting(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"ledger.db"
        self.db=sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        costs.initialise(self.db,{"tokens":300,"calls":8})

    def test_simultaneous_last_reservation(self):
        barrier=Barrier(6)
        def send(i):
            with closing(sqlite3.connect(self.path)) as db:
                barrier.wait(5)
                try:
                    return costs.reserve(db,"director","m",dict(max_tokens=50,index=i))
                except costs.Halt:
                    return None
        with ThreadPoolExecutor(6) as ex:
            winners=list(filter(None,ex.map(send,range(6))))
        self.assertEqual(len(winners),1)
        self.assertEqual(self.db.execute("select count(*) from request_attempts").fetchone()[0],1)

    def test_duplicate_reply_race_and_receipt_check(self):
        self.db.execute("update cost_policy set max_tokens=3000")
        self.db.commit()
        ids=[costs.reserve(self.db,"motion","m",dict(max_tokens=30,index=i)) for i in range(2)]
        barrier=Barrier(2)
        def finish(rid):
            with closing(sqlite3.connect(self.path)) as db:
                barrier.wait(5)
                return costs.settle(db,rid,"received",dict(id="same",usage=dict(
                    total_tokens=19,prompt_tokens=14,completion_tokens=5,prompt_cache_hit_tokens=8)))
        with ThreadPoolExecutor(2) as ex:
            self.assertEqual(sum(ex.map(finish,ids)),1)
        rows=costs.report(self.db)
        for key,expected in (("tokens",19),("input_tokens",14),("output_tokens",5),("cache_hits",8)):
            self.assertEqual(sum(row[key] or 0 for row in rows),expected)
        self.db.execute("create table events(sender,body,kind,target)")
        self.assertEqual(costs.reconcile(self.db,self.db)["unresolved"],1)
        self.db.execute("insert into events values('motion',?,'usage','meter')",
                        (json.dumps(["m",19,"same",None]),))
        proof=costs.reconcile(self.db,self.db)
        self.assertEqual(proof["unresolved"],0)
        self.assertEqual(sum(bool(x["duplicate_of"]) for x in proof["requests"]),1)
        self.db.execute("update events set sender='other'")
        self.assertEqual(costs.reconcile(self.db,self.db)["unresolved"],1)

    def test_recovery_vision_and_invalid_totals(self):
        self.db.execute("update cost_policy set max_tokens=20000")
        self.db.commit()
        token=costs.job_scope.set((8,2,"recovery"))
        try:
            rid=costs.reserve(self.db,"review","vision",dict(max_tokens=80,
                messages=[dict(content=[dict(image_url=dict(url="data:image/png;base64,IMAGE"))])]),
                invocation="task",attempt=1,retry_reason="rate_limit")
        finally:
            costs.job_scope.reset(token)
        costs.settle(self.db,rid,"received",dict(id="vision",usage=dict(total_tokens=-10)))
        row=costs.reconcile(self.db)["requests"][0]
        self.assertEqual((row["job"],row["phase"],row["images"],row["attempt"]),(8,"recovery",1,2))
        self.assertIsNone(row["tokens"])
        self.assertGreater(row["reserved"],8192)
        self.assertFalse(costs.settle(self.db,rid,"billing"))
        self.assertFalse(self.db.execute("select 1 from spending_pause").fetchone())


    def test_final_read_outside_scheduler_and_scope_cleanup(self):
        import asyncio
        from unittest.mock import patch
        import premiere

        async def observe(team, path, plan):
            request = costs.reserve(self.db, "review", "vision", {"max_tokens": 1})
            self.assertTrue(costs.settle(self.db, request, "received", dict(
                id=request, usage=dict(total_tokens=17))))
            raise RuntimeError("failed after receipt")

        async def run():
            outer = costs.task_scope.get(), costs.job_scope.get()
            for recovery in (False, True):
                with patch.object(premiere, "watch", observe), self.assertRaisesRegex(RuntimeError, "receipt"):
                    await premiere.final_frame_read(None, None, None, recovery=recovery)
                self.assertEqual((costs.task_scope.get(), costs.job_scope.get()), outer)

        asyncio.run(run())
        proof = costs.reconcile(self.db)
        self.assertEqual(proof["unassigned"], [])
        self.assertEqual({(r["task"], r["phase"]) for r in proof["requests"]},
                         {("finalFrameRead", "initial"), ("finalFrameRead", "recovery")})
        rid = costs.reserve(self.db, "review", "test", {"max_tokens": 1})
        self.assertEqual(costs.reconcile(self.db)["unassigned"], [rid])
