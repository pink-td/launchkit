import tempfile
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from camera_repair import apply, evidence
from writers import Crew, Ledger
from picture import check_frames
from premiere import classify_repair, revise


class CameraRepair(IsolatedAsyncioTestCase):
    async def test_local_steady_revision_and_stale_finding(self):
        with tempfile.TemporaryDirectory() as root:
            t=Crew.__new__(Crew)
            ledger=t.ledger=Ledger(Path(root))
            t.scene_db=ledger.db
            try:
                for k in ("take","cut","blocking","scene.0","scene.1","mixA"):
                    ledger.put(k,dict(value=k))
                ledger.put("cameraRepair",{},["blocking","cut"])
                scene=dict(id=0,start=0,end=60,events=[dict(id=2,begin=0,stop=60)])
                p=dict(direction={},scenes=[scene],paths={"2":dict(turn=25),"4":dict(turn=72)})
                logs=[dict(i=i,used=True,text=[],marks=[dict(projection=2,matrix=[i])]) for i in range(60)]
                stats=check_frames(p,logs)
                self.assertEqual(stats[0]["camera"][0]["changes"],59)
                before=ledger.put("assembly",dict(scenes=stats),["cameraRepair","scene.0","scene.1"])
                ledger.put("candidate",{},["assembly"])
                from repair_guard import evidence as attempt_id
                first=dict(event=2,returnTo="motion",kind="camera")
                self.assertNotEqual(attempt_id(t,first,scene),attempt_id(t,dict(first,event=3),scene))
                unchanged={k:ledger.head(k) for k in ("take","mixA","scene.0","scene.1","blocking")}
                order=dict(kind="camera",returnTo="builder",scene=0,task="protect output",
                           event=2,evidence=dict(assembly=before))
                route=classify_repair(order,scene,stats[0],True)
                self.assertEqual(route["returnTo"],"motion")
                with patch("premiere.plan_for",return_value=p):
                    self.assertTrue(await revise(t,route))
                    with self.assertRaisesRegex(ValueError,"stale"):
                        await revise(t,route)
                self.assertFalse(ledger.head("candidate"))
                self.assertFalse(ledger.head("assembly"))
                self.assertEqual(unchanged,{k:ledger.head(k) for k in unchanged})
                apply(p,t.snapshot("cameraRepair"))
                self.assertEqual(p["paths"],{"2":dict(camera="locked",turn=25),"4":dict(turn=72)})
                with self.assertRaises(ValueError):
                    evidence(dict(event=4),scene,stats[0])
                with self.assertRaises(ValueError):
                    evidence(order,scene,dict(camera=[dict(event=2,changes=0)]))
            finally:
                ledger.db.close()

    def test_audio_does_not_request_a_take(self):
        order=dict(returnTo="builder",kind="audio",task="reduce accents")
        for events in ([],[dict(id=1)]):
            self.assertEqual(classify_repair(order,dict(events=events),{},False)["returnTo"],"music")
