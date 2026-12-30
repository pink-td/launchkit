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
        self.story = dict(brief="compare", requests=[dict(
            value="see edit",subject="file",before="old",action="write",after="new",proof="diff",
            fallback="read back",priority="must",readFrames=24)],motion="hold", music="rest",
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


    def test_full_shooting_order_reaches_short_route_prompts(self):
        import capture_scope
        story = deepcopy(self.story)
        intent.pitch(story)
        order = story["requests"][0]
        for bad in (dict(priority="maybe"),dict(before=order["after"]),
                    dict(readFrames=False),dict(proof="")):
            with self.assertRaises(ValueError):
                intent.pitch(dict(story,requests=[dict(order,**bad)]))
        orders = [dict(order,value=str(i)+" goal") for i in range(10)]
        orders[-1]["fallback"]="retain final proof"
        text=capture_scope.brief(dict(requests=orders,layers=["retain condition"]))
        prompt=capture_scope.assignment(text+"\n完整工单 "+"extra"*900,1400)
        self.assertIn("retain final proof",prompt)
        self.assertIn("retain condition",prompt)
        self.assertNotIn("extra",prompt)


    def test_source_bound_order_preserves_conflict_without_assuming_one_configuration(self):
        claim=dict(status="source_only",claim="edit",example="local",pending="read back",evidence=[])
        index=dict(repository="v",claims=[claim,dict(claim,status="contested",
                   evidence=[dict(kind="against",quote="only if online")])])
        short=intent.pitch_sources(dict(sourceIndex=index))
        self.assertEqual(short["sourceIndex"]["claims"][1]["against"],["only if online"])
        order=self.story["requests"][0]
        for i in (1,-1,True,None):
            with self.assertRaises(ValueError):
                intent.pitch(dict(self.story,requests=[dict(order,sourceId=i)]),index)
        order.update(sourceId=0,sourceExample="unverified")
        intent.pitch(self.story,index)
        self.assertNotIn("sourceExample",self.story["requests"][0])
        self.assertEqual(self.story["requests"][0]["sourceClaim"],"edit")


    def test_framing_cannot_add_an_action_or_reassign_a_shot(self):
        orders=self.story["requests"]
        row=dict(shot=0,view="wide",focus="proof",camera="steady")
        intent.framing(dict(capture=[row]),orders)
        for change in (dict(action="substitute"),dict(shot=1),dict(shot=False),
                       dict(focus="unrelated"),dict(camera="spin")):
            with self.assertRaises(ValueError):
                intent.framing(dict(capture=[dict(row,**change)]),orders)


    def test_brief_uses_own_precondition_even_with_same_source(self):
        first = dict(self.story["requests"][0],sourceId=2)
        second = dict(first,before="other configuration",action="discard",after="removed")
        self.story.update(brief="discard first then write",requests=[first,second])
        safe = intent.shooting_story(self.story)
        self.assertNotIn("discard first",safe["brief"])
        self.assertIn("other configuration → discard → removed",safe["brief"])
        self.assertEqual(safe["brief"].count("来源2"),2)
        self.assertEqual(self.story["brief"],"discard first then write")
        self.assertEqual(intent.shooting_brief(dict(requests=[],brief="concept")),"concept")
