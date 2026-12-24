import copy
from unittest import TestCase

from tools import native_merge_grid_view as W


class Page:
    url="https://preview.invalid/index.html"
    def __init__(self,p):
        self.p=p
    def evaluate(self,_):
        return self.p


class MergeViewTest(TestCase):
    def test_row_major_board_and_counter_rejection(self):
        values=[0,0,2,4]+[0]*12
        cells=[]
        for i,value in enumerate(values):
            x,y=240+100*(i%4),160+100*(i//4)
            b=[x,y,90,90]
            cells.append(dict(row=i//4,col=i%4,value=value,box=b,
                              tileBox=b if value else None,textBox=[x+34,y+29,22,32] if value else None))
        record=dict(kind=W.TAG,key="id:board",stamp=100,box=[240,160,390,390],values=values,cells=cells,
                    control=dict(key="id:board",box=[230,150,410,410],focused=False,bodyFocused=True),score=None)
        self.assertEqual(W.observe(Page(record)),record)
        bad=copy.deepcopy(record);bad["values"][2]=3
        self.assertIsNone(W.observe(Page(bad)))
        bad=copy.deepcopy(record);bad["cells"][0]["textBox"]=[101,101,20,20]
        self.assertIsNone(W.observe(Page(bad)))
        self.assertEqual(W.selector("dom:2/0"),"body > :nth-child(3) > :nth-child(1)")
