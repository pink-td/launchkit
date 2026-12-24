import random
import unittest

from tools import native_merge_grid_rules as rules


class Check(unittest.TestCase):
    def test_no_chain_or_double_merge_and_exact_score(self):
        a=[[2,2,4,0],[4,4,4,0],[0,0,0,0],[8,0,0,8]]
        b=[[4,4,0,0],[8,4,0,0],[0,0,0,2],[16,0,0,0]]
        p=rules.verify(a,b,'ArrowLeft',score_before=3,score_after=31)
        self.assertEqual((p['scoreDelta'],p['spawn']),(28,dict(row=2,col=3,value=2)))
        self.assertEqual([m['value'] for m in p['merges']],[4,8,16])
        self.assertTrue(p['scoreVerified'])
        self.assertIsNone(rules.verify(a,b,'ArrowLeft',score_before=3,score_after=35))
        b[0]=[8,0,0,0]
        self.assertIsNone(rules.verify(a,b,'ArrowLeft'))

    def test_spawn_and_block_rules(self):
        a=[[2,0,0,0],[4,0,0,0],[0,0,0,0],[0,0,0,0]]
        b=[r[:] for r in a]; b[3][3]=2
        self.assertIsNone(rules.verify(a,b,'ArrowLeft'))
        self.assertIsNone(rules.verify(a,a,'ArrowLeft',allow_no_spawn=True))
        no_spawn=[[0,0,0,2],[0,0,0,4],[0,0,0,0],[0,0,0,0]]
        self.assertIsNone(rules.verify(a,no_spawn,'ArrowRight'))
        self.assertIsNotNone(rules.verify(a,no_spawn,'ArrowRight',allow_no_spawn=True))
        b=[r[:] for r in no_spawn]; b[3][3]=8
        self.assertIsNone(rules.verify(a,b,'ArrowRight'))
        b[3][3]=2; b[3][0]=4
        self.assertIsNone(rules.verify(a,b,'ArrowRight'))

    def test_seeded_random_starts_against_independent_lane_reference(self):
        rnd=random.Random(671)
        def left(board):
            out=[];score=0
            for row in board:
                stack=list(reversed([v for v in row if v])); done=[]
                while stack:
                    v=stack.pop()
                    if stack and stack[-1]==v:
                        stack.pop();v*=2;score+=v
                    done.append(v)
                out.append(done+[0]*(4-len(done)))
            return out,score
        def flip(board):
            return [list(reversed(z)) for z in board]
        def transpose(board):
            return [list(z) for z in zip(*board)]
        for _ in range(48):
            a=[[rnd.choice([0,0,2,4,8,16]) for _ in range(4)] for _ in range(4)]
            for key,transforms in (('ArrowLeft',()),('ArrowRight',(flip,)),
                                   ('ArrowUp',(transpose,)),('ArrowDown',(transpose,flip))):
                x=a
                for op in transforms:x=op(x)
                b,score=left(x)
                for op in reversed(transforms):b=op(b)
                empties=[(r,c) for r in range(4) for c in range(4) if b[r][c]==0]
                if b==a or not empties:continue
                r,c=rnd.choice(empties);b[r][c]=rnd.choice([2,4])
                self.assertIsNotNone(rules.verify(a,b,key,score_before=0,score_after=score))
