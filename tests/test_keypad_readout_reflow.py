import copy
import unittest

from tools.keypad_readout_reflow import bounded_reflow


class KeypadReadout(unittest.TestCase):
    marker="0123456789abcdef0123456789abcdef"

    def data(self,anchor="right"):
        owner="id:calculator"
        def readout(key,box,shown):
            return dict(key=key, owner=owner, box=box, shown=shown,
                        matches=1, visible=True, clipped=False, anchor=anchor)
        a=dict(marker=self.marker,url="https://preview.invalid/index.html",stamp=1450,key=owner,
               box=[426,112,420,554],keys={c:dict(key="id:"+str(i),box=[440+i*3,310,35,41])
                                          for i,c in enumerate("0123456789+=")},
               expression=readout("id:expression",[821 if anchor=="right" else 450,152,0,24],""),
               result=readout("id:result",[793 if anchor=="right" else 450,180,28,52],"0"))
        b=copy.deepcopy(a)
        b["expression"].update(box=[764 if anchor=="right" else 450,152,57,24],shown="4 x 3 =")
        b["result"].update(box=[765 if anchor=="right" else 450,180,56,52],shown="12")
        return a,b

    def test_unchanged_anchors(self):
        for anchor in ("left","right"):
            self.assertTrue(bounded_reflow(*self.data(anchor),marker=self.marker))

    def test_reject_different_document_scope_or_key(self):
        for k,v in (("marker","other"),("stamp",1500),("key","id:other"),("box",[456,112,420,554])):
            a,b=self.data();b[k]=v
            self.assertFalse(bounded_reflow(a,b,marker=self.marker))
        a,b=self.data();b["keys"]["2"]["box"][0]+=4
        self.assertFalse(bounded_reflow(a,b,marker=self.marker))

    def test_reject_ambiguous_clipped_wrongly_anchored_or_substituted_readouts(self):
        for k,v in (("matches",2),("clipped",True),("visible",False),("key","id:other"),
                    ("owner","id:else"),("anchor","left"),("box",[744,152,57,24]),
                    ("shown","")):
            a,b=self.data();b["expression"][k]=v
            self.assertFalse(bounded_reflow(a,b,marker=self.marker))
        a,b=self.data();b["result"]["box"][1]+=4
        self.assertFalse(bounded_reflow(a,b,marker=self.marker))
