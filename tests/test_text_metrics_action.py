import copy
from unittest import TestCase
from unittest.mock import patch

from tools import text_metrics_action as A


class Page:
    url = "https://preview.invalid/convert.html"
    def __init__(self):
        self.p=dict(kind="native-text-metrics",key="id:converter",stamp=12,box=[20,20,600,400],
                    input=dict(key="id:inputText",box=[30,34,390,80],label="Text input",tag="textarea",value=""),
                    result=dict(key="id:out",box=None,labelKey="id:label",
                                label="Converted text",labelBox=[30,120,115,22],value=""))
        self.events=[];self.echo=False
        self.p["result"].update(box=[30,150,110,80],value="0")
        self.p["metrics"]=[self.p["result"],dict(key="id:chars",box=[30,240,110,80],labelKey="id:clabel",
                                    label="Characters",labelBox=[30,215,115,22],value=0)]
    def locator(self,_):return self
    def count(self):return 1
    def element_handle(self,**_):return self
    def evaluate(self,_,args):return self.p["stamp"]==args["stamp"]
    def dispose(self):pass
    def hover(self,**_):self.events.append("hover")
    def wait_for_timeout(self,_):pass
    def fill(self,s,**_):
        self.events.append("fill")
        self.p["input"]["value"]=s
        if not self.echo:
            self.p["result"]["value"]=str(len(s.split()))
            self.p["metrics"][1]["value"]=len(s)


class NativeLiveTextTests(TestCase):
    @patch.object(A,"_observe",lambda p:copy.deepcopy(p.p))
    def test_two_declared_texts_negative_and_same_page_lineage(self):
        p=Page(); first,=A.candidate_rows(p)
        n=A.perform(p,first,A.PROBES[0],control=True)
        self.assertEqual((n["beforeValue"],n["afterValue"]),("",""))
        f=A.perform(p,first,A.PROBES[0]);self.assertEqual(f["afterValue"],A.SAMPLES[0])
        second,=A.candidate_rows(p)
        with self.assertRaises(A.Rejected):A.perform(Page(),second,A.PROBES[1])
        n=A.perform(p,second,A.PROBES[1],control=True);self.assertEqual(n["afterValue"],A.SAMPLES[0])
        z=A.perform(p,second,A.PROBES[1]);self.assertEqual((z["beforeValue"],z["afterValue"]),A.SAMPLES)
        self.assertEqual(p.events,["hover","fill","hover","fill"])
        p=Page();p.echo=True
        with self.assertRaises(A.Rejected):A.perform(p,A.candidate_rows(p)[0],A.PROBES[0])
        self.assertFalse(A.candidate_rows(p))
