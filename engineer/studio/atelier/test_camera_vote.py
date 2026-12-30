import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
import blocking
import intent
import studio_room
from phrasing import constraints
from test_performance import cut


class CameraMeeting(IsolatedAsyncioTestCase):
    async def test_motion_counterproposal_reaches_renderer_contract(self):
        plan = cut()
        for s in plan["scenes"]:
            s["purpose"] = "inspect"
        context = dict(brand="demo",purpose="verify",objects=[],direction={},
                       scenes=[[i,5,"inspect",""] for i in range(4)],
                       events=[dict(e,scene=e["id"],paper=1,zones=[],
                                    evidence=dict(control="result")) for e in plan["events"]],
                       timing=constraints(plan))
        versions = {
            "cut":plan, "coverageMap":context,
            "offer.motion":dict(idea="move",shots=[dict(treatment="paper") for _ in range(4)]),
            "offer.music":dict(hits=[],edits=[[2,160,"longer phrase"]]),
            "offer.builder":dict(to="motion",question="cannot separate the output",limits=["composite"])
        }
        jobs = {}
        def register(name, role, deps, work, *a, **kw):
            jobs[name] = work
        async def execute(name,src,goal):
            return await jobs[name](goal)
        key = "reply-builder.1"
        responses = [
            dict(decision="counter",reason="keep both regions",steady=[[1,"verify readback"]],
                 soundSpace=[[1,"essentialOnly","let the result read without click clutter"]]),
            dict(decisions=dict(motion="hold",music="extend",builder="use recording"),
                 native=[],hits=[],adopt=["music.2"],reason="continuous feedback",
                 cameraVotes={key:[True,"keep the output visible"]},
                 soundVotes={"reply-builder.1.essentialOnly":[True,"preserve the phrase"]}),
        ]
        rows = [[i,.5]+[.5]*9 for i in range(4)]
        responses += [dict(idea="ignore vote",moves=rows),
                      dict(idea="respect vote",moves=[rows[0],[1,.5],*rows[2:]])]
        team = SimpleNamespace(ledger=Mock(head=str),register=register,execute=execute,
                               baseline=dict(direction="director"),snapshot=versions.get,
                               llm=AsyncMock(side_effect=[dict(content=json.dumps(d)) for d in responses]),
                               note=Mock())
        studio_room.register(team)
        blocking.register(team)
        with patch("studio_room.record"), patch("framing.prepare_layers"):
            versions["concert"] = await jobs["concert"]("")
            result = await jobs["blocking"]("")
        meeting=versions["concert"]
        from check_concert import replay
        from copy import deepcopy
        self.assertEqual(replay(versions)["frames"],610)
        from phrasing import performed
        self.assertEqual(performed(team)["frames"],610)
        changed=deepcopy(versions)
        changed["concert"]["soundClock"]["anchors"][0]["seconds"]+=0.5
        with self.assertRaisesRegex(ValueError,"stale sound clock"):
            performed(SimpleNamespace(snapshot=changed.get))
        altered=deepcopy(versions)
        altered["concert"]["timing"]["frames"][2]=155
        with self.assertRaisesRegex(ValueError,"untraceable edit"):
            replay(altered)
        altered=deepcopy(versions)
        altered["concert"]["brief"]["verifiedActions"][0]["time"]+=1
        with self.assertRaisesRegex(ValueError,"stale action clock"):
            replay(altered)
        self.assertEqual(meeting["timing"]["frames"],[150,150,160,150])
        self.assertEqual(meeting["brief"]["cameraDecisions"][key]["author"],"motion")
        self.assertEqual(result["tracks"]["1"]["camera"],"locked")
        self.assertNotIn("camera",result["tracks"]["2"])
        self.assertEqual(team.llm.await_count,4)
        self.assertEqual(team.note.call_count,1)
        rulings=meeting["brief"]["soundDecisions"]
        self.assertEqual(rulings["reply-builder.1.essentialOnly"]["author"],"motion")
        parts=[{} for _ in plan["scenes"]]
        intent.apply_sound(dict(parts=parts),rulings)
        self.assertEqual(parts,[{},dict(essentialOnly=True),{},{}])

    def test_rejected_styles_never_reach_scoring(self):
        old=dict(A=dict(bpm=94,arc="bright"),B=dict(bpm=105,arc="sparse"))
        vote=dict(decisions=dict(music="否决两版配乐，动作声优先"),musicChoice=dict(A="keep",B="keep"))
        with self.assertRaisesRegex(ValueError,"不可 keep"):
            studio_room.approved_music(old,vote)
        vote["musicChoice"]=dict(A=dict(bpm=96,arc="held tails"),B=dict(bpm=98,arc="soft bowed notes"))
        revised=studio_room.approved_music(old,vote)
        self.assertEqual(revised["A"]["arc"],"held tails")
        self.assertEqual(old["A"]["arc"],"bright")
        vote["musicChoice"]["B"]["arc"]="held tails"
        with self.assertRaisesRegex(ValueError,"identical"):
            studio_room.approved_music(old,vote)
        self.assertFalse(studio_room.requires_rewrite(dict(decisions=dict(music="拒绝自动加奏，沿用已有动机"))))

    def test_sound_rejection_unresolved_and_invalid_proposal(self):
        ctx=dict(scenes=[{}])
        choices=intent.sound_offers(ctx,dict(motion=dict(soundSpace=[[0,"asWritten","no added beat"]])),[])
        with self.assertRaises(ValueError):
            intent.sound_vote({},choices)
        decisions=intent.sound_vote(dict(soundVotes={"motion.0.asWritten":[False,"needs the response"]}),choices)
        score=dict(parts=[{}])
        intent.apply_sound(score,decisions)
        self.assertEqual(score["parts"],[{}])
        for proposal in [[0,"unknown","why"],[True,"asWritten","why"],[0,"asWritten",""]]:
            with self.assertRaises(ValueError):
                intent.space_rows(dict(soundSpace=[proposal]),ctx)

    def test_reject_does_not_create_a_replacement_or_new_material(self):
        ctx = dict(events=[dict(id=4)])
        for action in ([[9,"missing"]], [[4,"x"],[4,"y"]], [[4,""]]):
            with self.assertRaises(ValueError):
                intent.steady_rows(dict(steady=action),ctx)
        choices = intent.camera_offers(ctx,dict(music=dict(steady=[[4,"leave space"]])),
                     [dict(sender="music",receiver="motion",response=dict(decision="reject"))])
        self.assertEqual(set(choices),{"music.4"})
        for votes in ({},{"music.4":[1,"yes"]},{"music.4":[False,""]}):
            with self.assertRaises(ValueError):
                intent.camera_vote(dict(cameraVotes=votes),choices)
        no=intent.camera_vote(dict(cameraVotes={"music.4":[False,"follow the pointer"]}),choices)
        tracks={"4":dict(turn=4)}
        self.assertEqual(intent.enforce_camera(tracks,no),tracks)
