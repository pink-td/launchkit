import unittest
from PIL import Image, ImageChops, ImageDraw

from backend.cinema import complete_workflow_lens as lens
from backend.cinema.comparison_lens import NATIVE, _view


class Clip:
    def __init__(self,row):
        self.row=dict(row)
        plain=Image.new('RGB',(320,200),(245,233,205))
        self.after=plain.copy()
        ImageDraw.Draw(self.after).rectangle((286,85,319,112),fill=(49,81,92))
        self.before=plain

    def get(self,u):
        return (self.before,2) if u==0 else (self.after,7)


class Outcome(unittest.TestCase):
    def test_terminal_result_preserved_at_real_edge_and_rejects_other_hash(self):
        row=dict(proved=True,mediaSource=next(iter(NATIVE)),file='take.clip',hash='a'*64,
                 sourceFrames=[2,7],resultROI=[.95,.5,.1,.14])
        clip=Clip(row)
        plan=lens.select(row,clip)
        self.assertIsNotNone(plan)
        a,record=lens.frame(clip,row,plan,0)
        b,last=lens.frame(clip,row,plan,1)
        self.assertIsNone(ImageChops.difference(a,b).getbbox())
        self.assertEqual(record,last)
        layer,=record['layers']
        self.assertEqual(layer['sourceSha256'],row['hash'])
        self.assertEqual(layer['sourceFrame'],7)
        self.assertEqual(record['holdSec'],3.0)
        x,y,w,h=layer['targetRect']
        self.assertIsNone(ImageChops.difference(a.crop((x,y,x+w,y+h)),
                          _view(clip.after,plan['crop'],plan['rect'])).getbbox())
        rx,ry,rw,rh=layer['resultROI']
        self.assertGreater(min(rw,rh),25)
        self.assertLessEqual(rx+rw,x+w)
        other=Clip(dict(row,hash='b'*64))
        self.assertIsNone(lens.select(row,other))
        with self.assertRaises(ValueError):lens.frame(other,row,plan,.5)
