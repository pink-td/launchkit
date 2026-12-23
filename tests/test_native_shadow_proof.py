import io
import unittest
from PIL import Image,ImageDraw,ImageFilter,ImageFont
from tools import native_shadow_proof as S

K='id:widget'
PAINT=[460,280,375,290]
CORE=[565,370,121,83]
FONT=ImageFont.load_default(20)


def rec(stamp,x,y=8):
    value=f'box-shadow: {x}px {y}px 12px 6px rgba(15, 25, 65, .55);'
    v=[x,y,12,6,15,25,65,.55]
    return dict(kind=S.KIND,key=K,stamp=stamp,box=[80,155,820,490],previewBox=[435,250,425,340],
                range=dict(key='id:x-offset',label='X Offset',box=[100,180,180,32],min=-36,max=36,step=1,value=x),
                target=dict(key='id:preview-object',box=CORE,paintBox=PAINT,shadow=v),
                result=dict(key='id:code',box=[250,598,600,40],textBox=[265,602,round(FONT.getlength(value))+6,25],
                            value=value,shadow=v))


def photo(phase,actual_x=None,core_change=False):
    x,y,blur,spread,r,g,b,a=phase['target']['shadow']
    if actual_x is not None:x=actual_x
    shape=Image.new('L',(1600,1000))
    left,top,w,h=CORE
    ImageDraw.Draw(shape).rectangle((left+x-spread,top+y-spread,left+x+w+spread,top+y+h+spread),fill=round(255*a))
    shape=shape.filter(ImageFilter.GaussianBlur(blur/2))
    image=Image.new('RGB',(1600,1000),(239,238,228))
    image.paste((r,g,b),(0,0,1600,1000),shape)
    draw=ImageDraw.Draw(image)
    draw.rectangle((left,top,left+w,top+h),fill=(13,93,202) if not core_change else (180,88,22))
    tx,ty,*_=phase['result']['textBox']
    draw.text((tx+2,ty+1),phase['result']['value'],font=FONT,fill='black')
    out=io.BytesIO();image.save(out,'JPEG',quality=95);return out.getvalue()


def trial(stamp,before,want,stage,control=False,bad=None):
    actual=before if control else want
    old=rec(stamp,before);new=rec(stamp,actual,10 if bad=='y' else 8)
    point=before if bad=='stationary' else -actual if bad=='reverse' else None
    a=photo(old);b=photo(new,point,core_change=bad=='theme')
    receipt=dict(sameDocument=True,control=control,stamp=stamp,key=K,phase=stage,oldX=before,newX=actual,wantedX=want)
    return dict(surfaces=[[old],[new],[new]],frames=[(0,a),(1,b),(2,b)],shadowReceipt=receipt)


def plan(probe):
    return [dict(op=S.OP,value=probe,row=dict(shadowKey=K))]


class ShadowProof(unittest.TestCase):
    def test_exact_horizontal_shift_two_replays(self):
        n=trial(1,0,36,S.FIRST,True);a=trial(2,0,36,S.FIRST);b=trial(3,0,36,S.FIRST)
        first,x=S.verify(n,a,b,plan(S.FIRST))
        self.assertGreater(x,0)
        self.assertEqual(S.state_at(b['surfaces'][-1],first),first['surface']['afterSig'])
        nx=trial(4,36,-36,S.CONTRAST,True);ax=trial(5,36,-36,S.CONTRAST);bx=trial(6,36,-36,S.CONTRAST)
        second,x=S.verify(nx,ax,bx,plan(S.CONTRAST),prior=first)
        self.assertGreater(x,0)
        self.assertEqual(first['surface']['afterSig'],second['surface']['beforeSig'])
        for bad in ('stationary','reverse','theme','y'):
            self.assertEqual(S.verify(n,a,trial(3,0,36,S.FIRST,bad=bad),plan(S.FIRST)),(None,0))
