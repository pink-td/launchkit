import copy
from unittest import TestCase
from unittest.mock import patch

from tools import live_numeric_action as A


class Page:
    url="https://preview.invalid/calculator"
    def __init__(self):
        self.p=dict(kind="native-live-numeric",key="id:calculator",stamp=12,box=[20,20,600,400],
                    range=dict(key="id:scale",box=[30,34,170,30],label="Scale",min="0",max="1",step=".25",value="0.5"),
                    result=dict(key="id:out",box=[30,100,110,30],labelKey="id:label",
                                label="Computed result",labelBox=[30,70,115,22],value="50"))
        self.events=[]; self.change=True
    def locator(self,_): return self
    def count(self): return 1
    def element_handle(self,**_): return self
    def evaluate(self,_,args): return self.p["stamp"]==args["stamp"]
    def dispose(self): pass
    def hover(self,**_): self.events.append("hover")
    def wait_for_timeout(self,_): pass
    def press(self,key,**_):
        self.events.append(key)
        p=self.p["range"]
        p["value"]=str(float(p["value"])+(.25 if key=="ArrowRight" else -.25))
        if self.change:
            self.p["result"]["value"]=str(round(float(p["value"])*100))


class NativeLiveTests(TestCase):
    def setUp(self):
        m=patch.object(A,"_observe",lambda p:copy.deepcopy(p.p));m.start();self.addCleanup(m.stop)

    def test_lineage_negative_and_two_decimal_targets(self):
        p=Page()
        first,=A.candidate_rows(p)
        n=A.perform(p,first,A.PROBES[0],control=True)
        self.assertEqual((n["beforeValue"],n["afterValue"],n["targetValue"]),("0.5","0.5","0.75"))
        f=A.perform(p,first,A.PROBES[0]);self.assertEqual((f["afterValue"],f["afterResult"]),("0.75","75"))
        second,=A.candidate_rows(p)
        with self.assertRaises(A.Rejected):A.perform(Page(),second,A.PROBES[1])
        n=A.perform(p,second,A.PROBES[1],control=True);self.assertEqual(n["afterValue"],"0.75")
        z=A.perform(p,second,A.PROBES[1]);self.assertEqual((z["afterValue"],z["afterResult"]),("1","100"))
        self.assertEqual(p.events,["hover","ArrowRight","hover","ArrowRight"])

    def test_controls_stale_navigation_range_and_missing_real_result(self):
        p=Page(); first,=A.candidate_rows(p)
        with self.assertRaises(A.Rejected):A.perform(p,dict(first,liveNumericTarget="0.25"),A.PROBES[0])
        p.change=False
        with self.assertRaises(A.Rejected):A.perform(p,first,A.PROBES[0])
        p=Page(); p.p["range"]["step"]="any"
        self.assertFalse(A.candidate_rows(p))
        p=Page();p.url="https://another.invalid/calculator"
        self.assertFalse(A.candidate_rows(p))
