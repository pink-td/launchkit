import copy
from unittest import TestCase

from tools import native_shadow_widgets as W


class Page:
    url="https://preview.invalid/index.html"
    def __init__(self,p):
        self.p=p
    def evaluate(self,_):
        return self.p


class NativeShadowTest(TestCase):
    def test_structured_binding_and_exact_value(self):
        p=dict(kind=W.TAG,key="id:preview",stamp=13,box=[100,100,906,507],previewBox=[350,200,620,350],
            range=dict(key="id:x",box=[140,130,170,30],label="Horizontal Offset",min=-25,max=25,step=1,value=4),
            target=dict(key="id:tile",box=[520,270,220,210],paintBox=[460,251,340,258],
                        shadow=[4,5,11,2,0,2,10,.4]),
            result=dict(key="id:code",box=[120,550,710,42],textBox=[144,561,540,22],
                        value="box-shadow: 4px 5px 11px 2px rgba(0, 2, 10, 0.4);",
                        shadow=[4,5,11,2,0,2,10,.4]))
        self.assertEqual(W.observe(Page(p)),p)
        self.assertEqual(W.selector("dom:0/12"),"body > :nth-child(1) > :nth-child(13)")
        bad=copy.deepcopy(p);bad["result"]["shadow"][5]=6
        self.assertIsNone(W.observe(Page(bad)))
        bad=copy.deepcopy(p);bad["range"]["value"]=5
        self.assertIsNone(W.observe(Page(bad)))
