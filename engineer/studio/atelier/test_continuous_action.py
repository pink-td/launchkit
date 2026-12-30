import unittest
from sequence import compile_cut, selection_record
from intent import decision, attach, check_landings
from timeline_lock import seal, match


def example():
    e = dict(id=0,op="drag",at=1,until=2.8,x2=910,y2=315,
             releaseAt=1.6,changed=[100,250,980,390],pointerPath=[[6,910,315,.03]])
    shot = dict(use=[0],seconds=2,purpose="move",visual="drag",focus="path",
                camera="steady",readFrames=15,landingDetail="show destination label")
    title = dict(use=[],seconds=13,purpose="fixture",visual="fixture",focus="title",
                 camera="steady",readFrames=15)
    data = dict(brand="Demo",idea="move",art={},scenes=[shot,title],
                ruling=dict(decision="keep",alternative="wide",motion="path",sound="one cue"))
    return data,dict(duration=4,events=[e])


def compile_example(data,assets):
    plan = compile_cut(data,assets)
    return attach(plan,decision(data,plan,dict(intent={})))


class ContinuousAction(unittest.TestCase):
    def test_one_input_and_one_clock(self):
        data,assets = example()
        p = compile_example(data,assets)
        self.assertEqual(len(p["events"]),1)
        self.assertEqual(p["clips"][0][3],2.8)
        approved = seal(p,{},int)
        del data["scenes"][0]["landingDetail"]
        q = compile_example(data,assets)
        with self.assertRaisesRegex(ValueError,"invalidated"):
            match(approved,seal(q,{},int))
        p["scenes"][0]["attention"]["readFrames"]=59
        with self.assertRaisesRegex(ValueError,"truncated"):
            check_landings(p)

    def test_reject_false_or_obscured_results(self):
        for override in [dict(op="click"),dict(cancel=True),dict(cancelFrame=0),dict(changed=[]),
                         dict(x2=-1),dict(pointerPath=[]),dict(releaseAt=2.9)]:
            data,assets = example()
            assets["events"][0].update(override)
            with self.assertRaises(ValueError):
                compile_example(data,assets)
        plan = compile_example(*example())
        plan["actorTracks"]=[dict(start=14,end=30)]
        with self.assertRaisesRegex(ValueError,"overlay"):
            check_landings(plan)

    def test_cropping_is_not_new_evidence(self):
        clicks=[dict(id=i,op="click",transitionKey=k,crop=i) for i,k in enumerate(["a","a","b"])]
        proof = selection_record(dict(events=clicks),[0,1,2])
        self.assertEqual(proof["kept"],[0,2])
        self.assertEqual(proof["removed"],[dict(event=1,reason="same-input-and-states",retained=0)])
        data,assets=example()
        data["scenes"][1]["use"]=[0]
        with self.assertRaisesRegex(ValueError,"duplicate"):
            compile_example(data,assets)


class EditReview(unittest.IsolatedAsyncioTestCase):
    async def test_recut_needs_new_decision_with_selection_record(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, Mock, patch
        import premiere
        data,assets=example()
        p=compile_example(data,assets)
        p.update(score="A")
        p["direction"]["selection"]=dict(proposed=[0,1],kept=[0],selected=[0],
            removed=[dict(event=1,reason="same-input-and-states",retained=0)])
        team=SimpleNamespace(snapshot=lambda k:dict(profile={},returnTo="none"),
                             ledger=Mock(head=str),decide=AsyncMock(return_value=dict(releaseBlockers=[],editVerdict=dict(approved=False,reason="repeat"))))
        with patch.object(premiere,"plan_for",return_value=p):
            close=await premiere.approve(team,"")
        self.assertIn("same-input-and-states",team.decide.await_args.args[1])
        self.assertEqual(close["decision"]["releaseBlockers"][0]["kind"],"edit")
        self.assertIn("continuousViews",team.decide.await_args.args[1])
        del data["scenes"][0]["landingDetail"]
        wide=compile_example(data,assets)
        wide.update(score="A")
        with patch.object(premiere,"plan_for",return_value=wide):
            recut=await premiere.approve(team,"")
        self.assertEqual(team.decide.await_count,2)
        self.assertFalse(recut["humanApproved"])
        with self.assertRaisesRegex(ValueError,"invalidated"):
            match(close["timeline"],recut["timeline"])
