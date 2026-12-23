from copy import deepcopy
from unittest import TestCase

from PIL import Image, ImageChops, ImageDraw

from backend.cinema import readout_question as question
from backend.cinema.comparison_lens import NATIVE, _view


class Clip:
    def __init__(self,row,frame_index=4):
        self.row=deepcopy(row)
        self.frame_index=frame_index
        self.before=Image.new('RGB',(320,200),(224,230,231))
        draw=ImageDraw.Draw(self.before)
        draw.rectangle((47,57,129,76),fill=(34,55,81))
        draw.rectangle((46,62,110,65),fill=(198,220,221))
        for x in range(145,210,6):
            draw.rectangle((x,94,x+2,107),fill=(30,32,49))
    def get(self,u):
        if u!=0:raise AssertionError('opening must not decode terminal result')
        return self.before,self.frame_index


class Question(TestCase):
    def test_context_crop_is_authentic_grounded_and_refuses_changed_source(self):
        label=[.55,.505,.234,.095]
        row=dict(proved=True,mediaSource=next(iter(NATIVE)),file='native.clip',hash='a'*64,
                 sourceFrames=[4,9],control=[.28,.338,.27,.11],
                 surface=dict(labelROI=label,label='Actual result'),
                 nativeResultContext=dict(kind='native-readonly-result-label',roi=label,
                                          visibleInResultFrame=True,label='Actual result'))
        c=Clip(row)
        p=question.select(c,row,label)
        self.assertIsNotNone(p)
        first_crop=None
        for u in (0.,.3,.6,1.):
            image,m=question.opening(c,row,p,u)
            layer,=m['layers']
            x,y,w,h=layer['targetRect']
            self.assertEqual(m['sourceFrame'],4)
            self.assertIsNone(layer['sourceResultROI'])
            self.assertIsNone(m['baselineValueLayer'])
            self.assertIsNotNone(m['nativeContextROI'])
            self.assertGreaterEqual(m['captionRect'][1],y+h)
            self.assertIsNone(ImageChops.difference(image.crop((x,y,x+w,y+h)),
                              _view(c.before,layer['sourceCrop'],layer['targetRect'])).getbbox())
            for bounds in (m['controlLayer']['controlROI'],m['labelLayer']['resultROI']):
                lx,ly,lw,lh=bounds
                self.assertGreaterEqual(min(lx-x,ly-y),0)
                self.assertLessEqual(max(lx+lw-x-w,ly+lh-y-h),1e-6)
            if u==0:first_crop=layer['sourceCrop']
            if u==1:self.assertNotEqual(layer['sourceCrop'],first_crop)
        self.assertIsNone(question.select(Clip(row,frame_index=99),row,label))
        self.assertIsNone(question.select(c,row,[.4,.4,.1,.1]))
        with self.assertRaises(ValueError):
            question.opening(c,dict(row,hash='b'*64),p,0)
        with self.assertRaises(ValueError):
            question.opening(Clip(row,frame_index=99),row,p,1)
