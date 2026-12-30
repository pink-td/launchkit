import unittest
from screening import grounded_copy


class GroundedCopy(unittest.TestCase):
    def setUp(self):
        self.plan = dict(scenes=[dict(id=1,words="操作成功",events=[
            dict(id=3,begin=20,stop=60,time=1.1)])])
        self.line = dict(id=1,event=3,proved=True,evidence="mode changed",copy="切换模式")

    def review(self,**changes):
        return grounded_copy(self.plan,["1"],dict(lines=[dict(self.line,**changes)]))

    def test_event_and_timing(self):
        result = self.review()
        self.assertEqual(result["copy"],{"1":"切换模式"})
        self.assertEqual(result["evidence"]["lines"][0]["bindings"][0],
                         dict(event=3,frames=[20,60],actionFrame=33))
        self.assertFalse(self.review(copy="字"*15)["copy"]["1"])

    def test_compound_statement_tracks_all_actions_in_order(self):
        self.plan["scenes"][0]["events"].append(dict(id=4,begin=60,stop=90,time=2.4))
        lines = self.review(event=[3,4])["evidence"]["lines"]
        self.assertEqual([r["actionFrame"] for r in lines[0]["bindings"]],[33,72])
        for refs in ([4,3],[3,3],[3,9],[]):
            self.assertFalse(self.review(event=refs)["copy"]["1"])

    def test_wrong_or_unsupported_evidence(self):
        for change in (dict(event=4),dict(event=True),dict(evidence=" "),dict(proved=False)):
            result = self.review(**change)
            self.assertFalse(result["copy"]["1"])
            self.assertFalse(result["evidence"]["lines"][0]["proved"])
        for lines in ([],[self.line,self.line]):
            with self.assertRaises(ValueError):
                grounded_copy(self.plan,["1"],dict(lines=lines))


    def test_compound_onset_and_insufficient_time(self):
        from screening import caption_policy
        from picture import apply_caption
        s = self.plan["scenes"][0]
        s.update(start=20,end=134)
        s["events"].append(dict(id=4,begin=60,stop=134,time=2.41))
        policy = caption_policy(self.plan,self.review(event=[3,4]),{})
        self.assertEqual(policy["copyAt"],{"1":73})
        apply_caption(s,policy)
        self.assertEqual(s["copyAt"],73)
        s["end"] = 87
        short = caption_policy(self.plan,self.review(event=[3,4]),{})
        self.assertEqual(short["copy"],{"1":""})
        self.assertNotIn("1",short["copyAt"])

    def test_graphics_cannot_prove_their_own_claims(self):
        from screening import caption_policy
        from picture import apply_caption
        scenes = [dict(id=i,events=[],words=w) for i,w in enumerate(
            ["Studio","离线编辑","离线编辑","云同步","校验通过"])]
        report = dict(sourceIndex=dict(repository="v",claims=[
            dict(status="source_only",claim="离线编辑",evidence=["src"]),
            dict(status="contested",claim="云同步",evidence=["docs"])]))
        policy=caption_policy(dict(brand="Studio",scenes=scenes),
                              dict(copy={},evidence="illustration"),report)
        self.assertEqual(policy["withdrawn"],["2","3","4"])
        self.assertEqual(policy["graphicEvidence"]["0"]["kind"],"brand")
        self.assertEqual(policy["graphicEvidence"]["1"]["source"],0)
        apply_caption(scenes[-1],policy)
        self.assertTrue(scenes[-1]["withdrawCopy"])
        self.assertEqual(scenes[-1]["words"],"")
