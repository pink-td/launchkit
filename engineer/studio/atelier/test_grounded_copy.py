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
