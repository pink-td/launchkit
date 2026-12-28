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
        with patch.object(premiere,"effective_story",return_value={}):
            data=await premiere.approve(self.t,"")
        self.assertFalse(data["humanApproved"])
        self.assertTrue(data["decision"]["releaseBlockers"])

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
