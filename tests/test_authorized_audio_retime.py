"""Existing audio stays in order; event anchors are exact, no audio generated."""
import copy
import unittest
from backend.cinema.authorized_audio_retime import anchor_pairs,_remap,_scale


def edit(stamps):
    out=[]
    for i,(role,(a,b,x,y)) in enumerate(zip(('hook','setup','result','end'),stamps)):
        v=dict(role=role,start=a,end=b)
        if x is not None:v['actionClock']=dict(actionSec=x,resultSec=y)
        out.append(v)
    return out


class AuthorizedRetimeTests(unittest.TestCase):
    def test_only_same_order_contiguous_anchors(self):
        source=edit([(0,2.5,None,None),(2.5,7,3.2,5),(7,13,9,11),(13,17,None,None)])
        target=edit([(0,1.5,None,None),(1.5,6,2,3),(6,11,7,8),(11,15.5,None,None)])
        p=anchor_pairs(source,target)
        self.assertEqual(p[-1],(17,15.5))
        self.assertEqual(_remap(p,3.2),2.0)
        self.assertEqual(_remap(p,11),8.0)
        self.assertAlmostEqual(_remap(p,4.1),2.5)
        self.assertEqual(_scale(1.),'')
        self.assertIn('atempo=',_scale(2.8))
        for mutation in ('role','clock','chronology'):
            bad=copy.deepcopy(target)
            if mutation=='role':bad[1]['role']='wrong-stage'
            elif mutation=='clock':bad[1]['actionClock'].pop('resultSec')
            else:bad[2]['start']+=.01
            with self.assertRaises(ValueError):anchor_pairs(source,bad)
