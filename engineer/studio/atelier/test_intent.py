from copy import deepcopy
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

import intent
import sequence
import studio_room
from phrasing import constraints, conform
from writers import register_story


class IntentTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.scout = dict(routes=[], proposal="inspect the output",
                          feasibility=dict(visible="file delta",limit="no UI",
                                           alternative="show the diff",stop="after readback"))
        self.story = dict(brief="compare", requests=["show output"],motion="hold", music="rest",
                          intent=dict(audience="editors",subject="the changed line",arc="relief",
                                      image="keep input in view",sound="let the click lead",
                                      avoid="a push obscures the cause"))
        self.data = dict(brand="demo",idea="proof",art={},durationReason="read",
                         ruling=dict(decision="use output",alternative="show the source",
                                     motion="fixed",sound="delay the beat"),
                         scenes=[dict(seconds=8,visual="input",purpose="see input",use=[],
                                      focus="cause",camera="hold",readFrames=225),
                                 dict(seconds=8,visual="result",purpose="read output",use=[],
                                      focus="effect",camera="reframe",readFrames=175)])

    async def test_production_contract_without_model(self):
        jobs, snapshots = {}, dict(understanding={},position={},assets=dict(duration=0,events=[]),
                                   design=dict(concept="comparison"),inspection=dict(usable=[]),
                                   plates={},soundBrief={},take=dict(unavailable=True))
        def register(key, role, deps, work, *args, **kwargs):
            jobs[key] = work
        async def decide(role, prompt, required, **kw):
            if role=="builder":
                self.assertIn(intent.SCOUT,prompt)
                result=self.scout
            elif "brief requests" in required:
                self.assertIn("file delta",prompt)
                self.assertIn(intent.PITCH,prompt)
                result=self.story
            else:
                self.assertIn("comparison",prompt)
                self.assertIn(intent.EDIT,prompt)
                result=self.data
            kw["valid"](result)
            return result
        t=SimpleNamespace(register=register,files={},repo="any/repo",brief="",ledger=Mock(head=str),
                          snapshot=snapshots.get,decide=decide,baseline=dict(direction="director"))
        with patch("working_set.overview",return_value={}),patch.object(sequence,"register_capture"):
            register_story(t)
            sequence.attach(t)
        for name in ("scout","story","cut"):
            snapshots[name]=await jobs[name]("")
        plan=snapshots["cut"]
        self.assertEqual(plan["events"],[])
        self.assertEqual(plan["direction"]["inputs"]["story"],"story")
        material=studio_room.compact(studio_room.facts(t))
        self.assertEqual(material["direction"]["intent"]["subject"],"the changed line")
        self.assertNotIn("inputs",material["direction"])
        self.assertEqual(constraints(plan)[0][2],225)
        with self.assertRaisesRegex(ValueError,"evidence limits"):
            conform(plan,dict(timing=dict(before=[240,240],frames=[224,256])))
        self.assertEqual(conform(plan,dict(timing=dict(before=[240,240],frames=[225,255])))
                         ["scenes"][0]["attention"]["focus"],"cause")

    def test_sound_plan_and_real_action_clock(self):
        early=dict(role="quiet",arc="resolve",fixed="release",elastic="intro",rest="read",contrast="density")
        intent.sound_plan(dict(options=["a","b"],soundPlan=early))
        for bad in [dict(options=["a","a"],soundPlan=early),
                    dict(options=["a","b"],soundPlan=dict(early,rest=""))]:
            with self.assertRaises(ValueError):
                intent.sound_plan(bad)
        plan=dict(direction=dict(soundPlan=early),events=[dict(id=1,time=.4),dict(id=5,time=2)])
        vote=dict(hits=[5],decisions=dict(music="only release"))
        clock=studio_room.sound_clock(plan,vote)
        self.assertEqual([x["hard"] for x in clock["anchors"]],[False,True])
        self.assertEqual(clock["role"],early)
        for invalid in [[0],[1,1],[True]]:
            with self.assertRaises(ValueError):
                studio_room.sound_clock(plan,dict(vote,hits=invalid))

    def test_no_silent_rebinding(self):
        self.data["scenes"][0]["use"]=[0]
        assets=dict(duration=4,events=[dict(id=0,op="type",at=1,until=3)])
        plan=sequence.compile_cut(self.data,assets)
        decision=intent.decision(self.data,plan,self.story)
        self.assertEqual(decision["attention"][0]["events"],[0])
        plan["scenes"][0]["events"][0]["id"]=5
        with self.assertRaises(ValueError):
            intent.attach(plan,decision)

    def test_missing_evidence_and_invalid_duration(self):
        for obj,field,validate in [(self.story,"intent",intent.pitch),
                                   (self.scout,"feasibility",intent.scout)]:
            with self.assertRaises(ValueError):
                validate({field:{"reject":True}})
        for frames in (False,-1,241,3.14):
            data=deepcopy(self.data)
            data["scenes"][0]["readFrames"]=frames
            with self.assertRaises(ValueError):
                intent.decision(data,sequence.compile_cut(data,dict(events=[])),self.story)
