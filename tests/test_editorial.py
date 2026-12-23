import unittest
from backend.motion.conductor import apply_edits
class Editorial(unittest.TestCase):
    def test_an_invalid_op_keeps_good_edits(self):
        raw=dict(shots=[dict(op='rewrite',a='a',b='b'),dict(op='kinetic',a='x'),dict(op='seal')])
        patch=dict(edits=[dict(i=0,op='replace',a='c'),dict(i=1,drop=True),dict(i=2,op='compare')])
        out=apply_edits(raw,patch)
        self.assertEqual(out['shots'],[dict(op='rewrite',a='c',b='b'),dict(op='seal')])
        self.assertEqual(raw['shots'][0]['a'],'a')
    def test_out_of_range_edits_are_inert(self):
        score=dict(shots=[dict(op='scan',a='asset0')])
        self.assertEqual(score,apply_edits(score,dict(edits=[dict(i=-1,a='asset1'),dict(i=1,a='asset1')])))

