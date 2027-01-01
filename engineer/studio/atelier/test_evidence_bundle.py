from unittest import TestCase

from PIL import Image, ImageDraw
from evidence_bundle import readable, transitions


def fixture():
    def api(t, value):
        return dict(method="GET",path="/items",status=200,ts=t,
                    result=[dict(id=7,on=value),dict(id=8,on=False)])
    rows = [api(1.4,False),dict(method="PUT",path="/update",ts=7.3,
            body=dict(id=7,on=True),result={},status=200),api(8.5,True)]
    def view(yes=False,form=False):
        nodes = [["DIV","7",30,60,40,24],["DIV","8",30,120,40,24],
                 ["DIV","yes" if yes else "no",90,60,40,24],["DIV","no",90,120,40,24]]
        if form:
            nodes += [["BUTTON","Cancel",50,200,60,30],["BUTTON","Save",130,200,60,30]]
        return dict(nodes=nodes)
    views = [view(),view(),view(form=True),view(form=True),view(),
             view(form=True),view(form=True),view(True),view(True)]
    events = [dict(input=dict(op="click",x=x,y=200 if i in (3,6) else 150),time=i+1)
              for i,x in enumerate([20,30,40,50,30,40,130])]
    events.append(dict(input=dict(op="reload"),time=8))
    return dict(views=views,requests=rows),dict(events=events,start=0,end=10)


class Evidence(TestCase):
    def test_typographic_spaces_do_not_drop_cancellation(self):
        evidence,timing=fixture()
        for view in evidence["views"]:
            for n in view["nodes"]:
                if n[1]=="Cancel":
                    n[1]="取　消"
        self.assertEqual(transitions(evidence,timing)[0][0]["cancelled"],3)
        evidence["views"][3]["nodes"][-2][1]="取 消 全 部"
        self.assertFalse(transitions(evidence,timing)[0])

    def test_full_chain(self):
        result, gaps = transitions(*fixture())
        self.assertEqual(gaps,[])
        self.assertEqual(result[0]["entity"],7)
        self.assertEqual(result[0]["cancelled"],3)
        self.assertEqual(result[0]["action"],6)

    def test_reject_unsupported_results(self):
        for edit in (
            lambda e,t: e["requests"].pop(),
            lambda e,t: e["views"][4]["nodes"][2].__setitem__(1,"yes"),
            lambda e,t: e["views"][-1]["nodes"][2].__setitem__(1,"no"),
            lambda e,t: e["views"][-1]["nodes"][3].__setitem__(1,"yes"),
            lambda e,t: t["events"][3]["input"].update(x=130),
            lambda e,t: t["events"][5]["input"].update(x=140),
            lambda e,t: t["events"][-1]["input"].update(op="click"),
            lambda e,t: t.update(events=t["events"][:1]),
            lambda e,t: e.update(views=[dict(nodes=[["DIV","success",25,20,50,20]])]*9),
        ):
            e,t=fixture()
            edit(e,t)
            result,gaps=transitions(e,t)
            self.assertFalse(result)
            self.assertTrue(gaps)

    def test_occluded_or_tiny_text(self):
        ref=Image.new("RGB",(1920,1080),"white")
        ImageDraw.Draw(ref).rectangle((56,42,64,57),fill="black")
        mark=dict(matrix=[1,0,0,1,0,0],crop=[0,0,200,200])
        regions=[[40,35,90,65]]
        self.assertTrue(readable(ref,ref,mark,regions))
        hidden=Image.new("RGB",ref.size,"white")
        self.assertFalse(readable(ref,hidden,mark,regions))
        self.assertFalse(readable(ref,ref,dict(mark,crop=[80,0,50,70]),regions))
        self.assertFalse(readable(ref,ref,dict(mark,matrix=[.4,0,0,.4,0,0]),regions))

    def test_single_result_requires_approved_reading_interval(self):
        from unittest.mock import patch
        from pathlib import Path
        from evidence_bundle import bundle
        clip = dict(id=6,op="click",time=7,begin=0,stop=60)
        scene = dict(id=1,events=[clip],attention=dict(readFrames=18))
        take = dict(mode="stateful",folder="capture")
        for requested,minimum in [(18,18),(3,9)]:
            scene["attention"]["readFrames"] = requested
            with patch("evidence_bundle.load",side_effect=fixture()), \
                 patch("evidence_bundle.Reader"), patch("evidence_bundle.sha"), \
                 patch("evidence_bundle.visible_frames",return_value=[]) as verify:
                report = bundle(Path("."),take,dict(scenes=[scene]),[],
                                [dict(provenance="recorded")],Path("movie.mp4"))
                self.assertEqual(verify.call_args.args[-1],minimum)
                self.assertEqual(report["returnTo"],"motion")
                self.assertEqual(report["scenes"][0]["mutations"][0]["requiredFrames"],minimum)
