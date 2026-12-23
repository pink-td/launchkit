import io
import unittest
from unittest.mock import patch
from PIL import Image,ImageDraw
from tools import native_pixel_grid_proof as P

SIZE=[12,12]
BOX=[200,120,144,144]
K='id:canvas'
INPUT='id:pointer'
OUTLINE={(6+dx,6+dy) for dx in range(-2,3) for dy in range(-2,3) if abs(dx)+abs(dy)==2}
ACCENT={(6,6),(7,6),(6,7)}
BLACK=(33,33,33,255)
COLOR=(241,30,110,255)
WHITE=(255,255,255,255)


def obs(stamp,draw):
    raster=bytes(z for y in range(SIZE[1]) for x in range(SIZE[0]) for z in draw.get((x,y),WHITE))
    return [dict(kind=P.KIND,key=K,inputKey=INPUT,size=SIZE,box=BOX,stamp=stamp,rgba=raster.hex())]


def canvas(draw):
    im=Image.new('RGB',(1600,1000),'white')
    d=ImageDraw.Draw(im)
    for (x,y),color in draw.items():
        x0=BOX[0]+x*12;y0=BOX[1]+y*12
        d.rectangle((x0,y0,x0+11,y0+11),fill=color[:3])
    o=io.BytesIO();im.save(o,'JPEG',quality=94);return o.getvalue()


def run(stamp,before,after,camera=None):
    a=canvas(before);b=canvas(after if camera is None else camera)
    return dict(surfaces=[obs(stamp,before),obs(stamp,after),obs(stamp,after)],
                frames=[(0,a),(1,b),(2,b)])


def plan(probe):
    return [dict(op='pixel_grid',value=probe,row=dict(tag=P.KIND,type=P.KIND,pixelGridKey=K,pixelGridInputKey=INPUT,pixelGridSize=SIZE))]


class GridProof(unittest.TestCase):
    def test_base_accent_visible_and_local(self):
        with patch.object(P,'_points',side_effect=lambda probe,s:OUTLINE if probe==P.OUTLINE else ACCENT):
            outline={p:BLACK for p in OUTLINE}; accent=dict(outline,**{})
            accent.update({p:COLOR for p in ACCENT})
            first,n=P.verify(run(1,{},{}),run(2,{},outline),run(3,{},outline),plan(P.OUTLINE))
            self.assertGreater(n,0)
            marks={(1,1):BLACK}
            painted=dict(marks);painted.update(outline)
            self.assertEqual(P.verify(run(1,marks,marks),run(2,marks,painted),run(3,marks,painted),plan(P.OUTLINE)),(None,0))
            negative=run(1,outline,outline); one=run(2,outline,accent); two=run(3,outline,accent)
            second,n=P.verify(negative,one,two,plan(P.ACCENT),prior=first)
            self.assertGreater(n,0)
            self.assertEqual(first['surface']['markSig'],P.mark_at(two['surfaces'][-1],first))
            self.assertEqual(first['surface']['afterSig'],second['surface']['beforeSig'])
            self.assertEqual(second['surface']['inputKey'],INPUT)
            self.assertEqual(second['resultROI'],P._roi(BOX,SIZE,OUTLINE|ACCENT))
            self.assertNotEqual(second['effect'],second['resultROI'])
            changed_input=run(3,outline,accent)
            changed_input['surfaces'][-1][0]['inputKey']=K
            self.assertIsNone(P.state_at(changed_input['surfaces'][-1],second))
            self.assertIsNone(P.mark_at(changed_input['surfaces'][-1],first))
            self.assertEqual(P.verify(negative,one,changed_input,plan(P.ACCENT),prior=first),(None,0))
            self.assertEqual(P.state_at(two['surfaces'][-1],second),second['surface']['afterSig'])
            bad=dict(accent);bad[(1,1)]=COLOR
            extra=run(3,outline,bad)
            erased=run(3,outline,{p:COLOR for p in ACCENT})
            fake_camera=run(3,outline,accent,camera=outline)
            for r in (extra,erased,fake_camera,one):
                self.assertEqual(P.verify(negative,one,r,plan(P.ACCENT),prior=first),(None,0))
