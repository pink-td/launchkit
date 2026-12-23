import io
import unittest

from PIL import Image, ImageDraw
from tools import native_board_proof as board


def rec(moves=0, held=()):
    tiles=[dict(slot=i,box=[400+110*(i%2),265+110*(i//2),90,90],pressed=i in held)
           for i in range(4)]
    return dict(kind='native-board',key='id:cards',box=[385,248,240,240],tiles=tiles,
                moves=moves,movesBox=[460,196,18,28])


def frame(r, colors):
    image=Image.new('RGB',(1600,1000),'#f0f0ec')
    d=ImageDraw.Draw(image)
    for tile in r['tiles']:
        x,y,w,h=tile['box']
        d.rectangle((x,y,x+w-1,y+h-1),fill='#383b63')
        if tile['pressed']:
            d.rectangle((x+20,y+18,x+w-20,y+h-18),fill=colors[tile['slot']%len(colors)])
    x,y,w,h=r['movesBox']
    if r['moves']==0:d.rectangle((x+3,y+3,x+14,y+24),outline='#171711',width=3)
    else:d.rectangle((x+8,y+3,x+11,y+24),fill='#171711')
    b=io.BytesIO()
    image.save(b,format='JPEG',quality=88)
    return b.getvalue()


def run(before, after, colors=('orange','red'), frozen=False):
    q=frame(before,colors); p=q if frozen else frame(after,colors)
    return {'surfaces':[[before],[after],[after]],'frames':[(0.,q),(.8,p),(1.3,p)]}


def act(state):
    row=board._candidate(state)
    return [{'op':board.OP,'value':row['boardPhase'],'row':row}]


class NativeBoardProof(unittest.TestCase):
    def test_reveal_and_turn_with_different_draws(self):
        start=rec(); shown=rec(0,(0,)); miss=rec(1); match=rec(1,(0,1))
        first,n=board.verify(run(start,start),run(start,shown),run(start,shown,('lime',)),act(start))
        self.assertGreater(n,100)
        self.assertEqual(board.state_at([shown],first['surface']),first['surface']['afterSig'])
        second,n=board.verify(run(shown,shown),run(shown,miss),run(shown,match,('lime','lime')),act(shown))
        self.assertGreater(n,20)
        self.assertEqual(first['surface']['afterSig'],second['surface']['beforeSig'])
        self.assertEqual(board.state_at([miss],second),board.state_at([match],second))
        self.assertEqual(second['visibleResult'],'One turn counted')

    def test_reject_hover_counter_and_screenshot_spoof(self):
        start=rec(); shown=rec(0,(0,)); miss=rec(1)
        self.assertEqual(board.verify(run(start,shown),run(start,shown),run(start,shown),act(start)),(None,0))
        self.assertEqual(board.verify(run(shown,shown),run(shown,miss,frozen=True),run(shown,miss),act(shown)),(None,0))
        jump=rec(2)
        self.assertEqual(board.verify(run(shown,shown),run(shown,jump),run(shown,jump),act(shown)),(None,0))


if __name__=='__main__':
    unittest.main()
