import copy
import unittest
from unittest.mock import patch

from tools import native_palette_action as A


def fixture(n=3):
    return dict(kind="native-palette",key="id:palette",stamp=12,box=[20,20,760,620],
                generate=dict(key="id:generate",box=[30,30,80,28],label="Generate"),
                size=dict(key="id:colors",box=[160,30,130,28],label="Color count",min=2,max=4,step=None,value=n),
                entries=[dict(key=f"dom:0/{i}",hex=f"#{i*2401+1234:06x}") for i in range(n)])


class Page:
    url="https://preview.invalid/index.html"
    def __init__(self,n=3):
        self.state=fixture(n);self.operations=[];self.navigate_after_click=False
    def wait_for_timeout(self,_):
        pass
    def locator(self,sel):
        self.selector=sel
        return self
    def count(self):
        return 1
    def element_handle(self,**kwargs):
        return self
    def evaluate(self,js,args):
        return args["stamp"]==self.state["stamp"]
    def hover(self,**kwargs):
        self.operations.append("hover")
    def dispose(self): pass
    def click(self,**kwargs):
        self.operations.append("click")
        for i,e in enumerate(self.state["entries"]):
            e["hex"]=f"#{i*1769+5321:06x}"
        if self.navigate_after_click:self.url="https://preview.invalid/another"
    def press(self,key,**kwargs):
        self.operations.append(key)
        n=self.state["size"]["value"]+(1 if key=="ArrowRight" else -1)
        self.state["size"]["value"]=n
        self.state["entries"]=fixture(n)["entries"]


class PaletteActorTests(unittest.TestCase):
    def setUp(self):
        mock=patch.object(A,"_observe",lambda p:copy.deepcopy(p.state))
        mock.start()
        self.addCleanup(mock.stop)

    def test_stable_lineage_matched_negative_and_one_real_arrow(self):
        p=Page()
        create,=A.candidate_rows(p)
        neg=A.perform(p,create,A.PROBES[0],control=True)
        self.assertEqual((neg["beforeCount"],neg["afterCount"],neg["wantedCount"]),(3,3,3))
        self.assertEqual([r["palettePhase"] for r in A.candidate_rows(p)],[A.PROBES[0]])
        A.perform(p,create,A.PROBES[0])
        resize=A.candidate_rows(p)[1]
        with self.assertRaises(A.Rejected):A.perform(Page(),resize,A.PROBES[1])
        n=A.perform(p,resize,A.PROBES[1],control=True)
        self.assertEqual((n["afterCount"],n["wantedCount"]),(3,4))
        r=A.perform(p,resize,A.PROBES[1])
        self.assertEqual((r["beforeCount"],r["afterCount"],r["wantedCount"]),(3,4,4))
        self.assertEqual(p.operations,["hover","click","hover","ArrowRight"])

    def test_max_direction_changed_identity_navigation_and_unsafe_step(self):
        p=Page(4)
        A.perform(p,A.candidate_rows(p)[0],A.PROBES[0])
        r=A.candidate_rows(p)[1]
        with self.assertRaises(A.Rejected):A.perform(p,dict(r,id="id:other"),A.PROBES[1])
        A.perform(p,r,A.PROBES[1])
        self.assertEqual(p.operations,["click","ArrowLeft"])
        p=Page()
        p.state["size"]["step"]="any"
        self.assertEqual(A.candidate_rows(p),[])
        p=Page()
        p.navigate_after_click=True
        with self.assertRaises(A.Rejected):A.perform(p,A.candidate_rows(p)[0],A.PROBES[0])


    def test_fixed_observed_group_is_not_a_slider(self):
        p=Page()
        p.state['size']=dict(key=p.state['key'],box=p.state['box'][:],label='Observed swatch count',
                             mode='observed-fixed-count',min=3,max=3,value=3,step=1)
        create,=A.candidate_rows(p)
        self.assertEqual(create['palettePhase'],A.PROBES[0])
        negative=A.perform(p,create,A.PROBES[0],control=True)
        real=A.perform(p,create,A.PROBES[0])
        self.assertEqual((negative['beforeCount'],real['afterCount'],real['wantedCount']),(3,3,3))
        current=A._state(p)
        A.LINEAGE[p]=(p.url,A._identity(current),A._colors(current))
        self.assertEqual([r['palettePhase'] for r in A.candidate_rows(p)],[A.PROBES[0]])
        with self.assertRaises(A.Rejected):
            A.perform(p,dict(create,palettePhase=A.PROBES[1]),A.PROBES[1])
        p.state['size']['box'][0]+=1
        self.assertEqual(A.candidate_rows(p),[])


if __name__=="__main__":
    unittest.main()
