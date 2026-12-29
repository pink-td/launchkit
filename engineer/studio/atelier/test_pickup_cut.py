from unittest import TestCase
from pickup_cut import match_inputs,apply_pickup,render_internal,digest


class Pickup(TestCase):
    def test_split_requires_exact_action(self):
        original=dict(op="type",text="abc")
        match_inputs(original,[dict(op="type",text="a"),dict(op="type",text="bc")])
        for other in ([],[dict(op="type",text="ab")],
                      [dict(op="key",text="a"),dict(op="type",text="bc")]):
            with self.assertRaises(ValueError):
                match_inputs(original,other)

    def test_bind_only_neighbours_and_fail_closed(self):
        plan=dict(scenes=[dict(id=0,start=0,end=60,words="title",events=[dict(id=1)])],
                  sourceJoins=[dict(cut=60),dict(cut=250)])
        binding=dict(planHash=digest(plan),scene=0,event=1,title="title",object=None,
                     actions=[1,1],joins=[dict(cut=60)])
        new=apply_pickup(plan,binding)
        self.assertNotIn("pickup",plan["scenes"][0])
        self.assertIn("pickup",new["sourceJoins"][0])
        self.assertNotIn("pickup",new["sourceJoins"][1])
        with self.assertRaisesRegex(ValueError,"6 to 12"):
            render_internal(None,None,plan,None,None,None,binding,None,[0])
        for updated in (dict(plan,cues=[[2,"tap"]]),dict(plan,sourceJoins=[])):
            with self.assertRaisesRegex(ValueError,"edit changed"):
                apply_pickup(updated,binding)

    def test_pickup_observes_approved_result_time(self):
        scene=dict(id=0,start=0,end=96,words="",events=[dict(id=1)],
                   attention=dict(readFrames=40))
        plan=dict(scenes=[scene])
        binding=dict(planHash=digest(plan),scene=0,event=1,title="",object=None,
                     completion=56,actions=[1,1],joins=[])
        self.assertIn("pickup",apply_pickup(plan,binding)["scenes"][0])
        with self.assertRaisesRegex(ValueError,"reading time"):
            apply_pickup(plan,dict(binding,completion=57))

    def test_repair_limit_from_persisted_heads_prevents_render(self):
        import asyncio
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from hub import Ledger
        from premiere import revision_stop
        from repair_guard import attempt
        import costs
        with TemporaryDirectory() as tmp:
            ledger=Ledger(Path(tmp))
            costs.initialise(ledger.db)
            ledger.put("assembly",dict(diagnostic=True,verified=False))
            for i in range(3):
                ledger.put("repair."+str(i),dict(index=i))
            ledger.db.close()
            ledger=Ledger(Path(tmp))
            try:
                prior=ledger.head("assembly")
                reason=revision_stop(ledger.db,"builder")
                self.assertTrue(reason)
                worker=AsyncMock()
                result=asyncio.run(attempt(SimpleNamespace(ledger=ledger,scene_db=ledger.db),
                    dict(returnTo="builder",kind="source",task="repeat"),
                    dict(id=0,events=[dict(id=1)]),worker,reason))
                self.assertFalse(result)
                worker.assert_not_awaited()
                self.assertEqual(prior,ledger.head("assembly"))
            finally:
                ledger.db.close()
