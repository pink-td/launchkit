import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
import costs
import premiere
from hub import Ledger
from repair_guard import attempt


class Guard(IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.open()
        self.order = dict(scene=1, returnTo="motion", kind="composition", task="标题遮挡")
        self.scene = dict(id=1, purpose="修改", events=[dict(id=3)])

    def open(self):
        ledger = Ledger(Path(self.tmp.name))
        costs.initialise(ledger.db)
        self.t = SimpleNamespace(ledger=ledger, scene_db=ledger.db)

    def tearDown(self):
        self.t.scene_db.close()
        self.tmp.cleanup()

    async def test_duplicate_restart_and_refusal(self):
        first = AsyncMock(return_value=False)
        self.assertFalse(await attempt(self.t,self.order,self.scene,first))
        self.t.scene_db.close()
        self.open()
        self.assertFalse(await attempt(self.t,dict(self.order,task="重做遮挡构图"),self.scene,first))
        first.assert_awaited_once()
        row = self.t.scene_db.execute("select state,detail from repair_attempts").fetchone()
        self.assertEqual(row[0],"noProgress")
        self.assertIn("remaining",json.loads(row[1]))
        self.t.snapshot = lambda k: self.order if k=="critique" else {"profile":{}}
        self.t.decide=AsyncMock(return_value=dict(summary="ok",releaseBlockers=[]))
        with patch.object(premiere,"plan_for",return_value=dict(
                frames=450,clips=[[0,450,0,0]],events=[],score="A",brand="demo",
                scenes=[dict(id=0,seconds=15,start=0,end=450,events=[],words="")])):
            data=await premiere.approve(self.t,"")
        self.assertFalse(data["humanApproved"])
        self.assertTrue(data["decision"]["releaseBlockers"])

    async def test_independent_camera_findings_and_repeated_dispute(self):
        scene=dict(self.scene,events=[dict(id=3),dict(id=5)])
        finding=dict(self.order,kind="camera",event=3)
        worker=AsyncMock(return_value=True)
        self.assertTrue(await attempt(self.t,finding,scene,worker))
        self.t.scene_db.close()
        self.open()
        # New wording and a revised render are not new capture evidence.
        self.t.ledger.put("assembly",dict(hash="next"))
        self.assertFalse(await attempt(self.t,dict(finding,task="another description"),scene,worker))
        self.assertTrue(await attempt(self.t,dict(finding,event=5),scene,worker))
        self.assertEqual(worker.await_count,2)
        rows=self.t.scene_db.execute("select body from events where kind='repairBlocked'").fetchall()
        self.assertEqual(len(rows),1)
        self.assertTrue(json.loads(rows[0][0])["nextStep"])
        self.assertFalse(self.t.ledger.head("candidate"))

    async def test_simultaneous_return_then_new_evidence(self):
        async def repair(t, order):
            await asyncio.sleep(0)
            return True
        worker=AsyncMock(side_effect=repair)
        async def run():
            return await attempt(self.t,self.order,self.scene,worker)
        self.assertEqual(sorted(await asyncio.gather(run(),run())),[False,True])
        self.assertFalse(await run())
        self.t.ledger.put("take",{"folder":"different"})
        self.assertTrue(await run())
        self.assertEqual(worker.await_count,2)

    async def test_limit_and_unknown_cost(self):
        worker=AsyncMock(side_effect=costs.Halt("uncertain"))
        with self.assertRaises(costs.Halt):
            await attempt(self.t,self.order,self.scene,worker)
        self.assertFalse(await attempt(self.t,self.order,self.scene,worker))
        with self.t.scene_db as db:
            db.execute("update cost_policy set max_calls=0")
        self.assertFalse(await attempt(self.t,dict(self.order,kind="audio"),self.scene,worker))
        worker.assert_awaited_once()

    async def test_deferred_pickup_survives_clean_critique_and_restart(self):
        t = self.t
        t.ledger.put("take", {"raw":"original"})
        t.ledger.put("inspection", {"pickup":"record persisted result"}, ["take"])
        with t.scene_db as db:
            db.execute("update cost_policy set max_calls=0")
        worker = AsyncMock()
        order = dict(self.order, returnTo="builder", kind="source", task="record persisted result")
        self.assertFalse(await attempt(t, order, self.scene, worker))
        worker.assert_not_awaited()
        t.scene_db.close()
        self.open()
        t = self.t
        rows = t.scene_db.execute(
            "select id,kind,body from events where kind like 'repair%' order by id").fetchall()
        self.assertEqual([r[1] for r in rows], ["repairIntent","repairBlocked"])
        intent, blocked = [json.loads(r[2]) for r in rows]
        self.assertEqual(intent["inspection"], t.ledger.head("inspection"))
        self.assertEqual(intent["remaining"]["calls"], 0)
        self.assertEqual(blocked["request"], rows[0][0])
        self.assertTrue(blocked["nextStep"])
        def snapshot(key):
            if key == "inspection":
                return json.loads(t.scene_db.execute("select content from versions where hash=?",
                                  (t.ledger.head(key),)).fetchone()[0])
            return {"returnTo":"none", "profile":{}}
        t.snapshot = snapshot
        t.decide = AsyncMock(side_effect=lambda *a, **kw: dict(summary="ok",releaseBlockers=[]))
        with patch.object(premiere,"plan_for",return_value=dict(
                frames=450,clips=[[0,450,0,0]],events=[],score="A",brand="demo",
                scenes=[dict(id=0,seconds=15,start=0,end=450,events=[],words="")])):
            result = await premiere.approve(t,"")
            self.assertEqual(result["decision"]["releaseBlockers"][0]["unresolved"],order["task"])
            t.ledger.put("inspection", {"pickup":""}, ["take"])
            self.assertFalse((await premiere.approve(t,""))["decision"]["releaseBlockers"])
