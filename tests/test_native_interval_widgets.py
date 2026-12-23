import unittest
from copy import deepcopy

from tools import native_interval_widgets as widget


def control(key,box):
    return dict(key='id:'+key,box=box)


def sample():
    region=[200,100,800,160]
    rowBox=[200,160,800,70]
    return dict(kind=widget.TAG,key='id:chart',stamp=1,box=region,
        add=dict(control('add',[220,100,120,42]),label='+ Task'),
        rows=[dict(key='id:row1',index=0,name='Studio review',barLabel='Studio review',box=rowBox,layoutBox=rowBox,
            nameControl=control('name1',[210,175,160,42]),
            start=dict(control('start1',[390,175,120,42]),index=1,count=4,display='09:00',
                       choices=[dict(index=0,display='08:00'),dict(index=1,display='09:00')]),
            duration=2,durationControl=dict(control('duration1',[520,175,70,42]),min='1',max='12',step='1'),
            bar=dict(control('bar1',[640,184,150,26]),color='rgb(42, 71, 115)',labelBox=[649,190,80,15],visible=True))])


class FakePage:
    def __init__(self,records,url='https://preview.invalid/index.htm'):
        self.records=records;self.url=url
    def evaluate(self,_,arg):return self.records


class Widgets(unittest.TestCase):
    def test_true_shaped_named_row_and_rejects_forged_or_cross_scope(self):
        x=sample()
        self.assertEqual(widget.observe(FakePage(x)),x)
        self.assertIsNone(widget.observe(FakePage(x,'https://external.invalid/index.htm')))
        for k,v in (('barLabel','09:00'),('duration',0),('name','Private task')):
            bad=deepcopy(x);bad['rows'][0][k]=v
            self.assertIsNone(widget.observe(FakePage(bad)))
        bad=deepcopy(x);bad['rows'][0]['start']['index']=3
        self.assertIsNone(widget.observe(FakePage(bad)))

    def test_empty_draft_is_opt_in_and_never_a_named_result(self):
        x=sample();draft=x['rows'].pop()
        draft.update(name='',duration=None)
        del draft['bar'],draft['barLabel']
        x['draft']=draft
        self.assertIsNone(widget.observe(FakePage(x)))
        self.assertEqual(widget.observe(FakePage(x),allow_draft=True),x)
        x['draft']['barLabel']='fake'
        self.assertIsNone(widget.observe(FakePage(x),allow_draft=True))

    def test_offscreen_bar_preserves_native_geometry_but_not_visible_claim(self):
        x=sample(); r=x['rows'][0]
        r['layoutBox']=[200,160,2200,70]
        r['bar'].update(box=[1770,184,150,26],labelBox=[1930,190,80,15],visible=False)
        r['start'].update(index=89,count=144,display="Des'26 P1·1",choices=[dict(index=89,display="Des'26 P1·1")])
        self.assertEqual(widget.observe(FakePage(x)),x)
        r['bar']['visible']=True
        self.assertIsNone(widget.observe(FakePage(x)))
