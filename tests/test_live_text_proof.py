import io
import unittest
from PIL import Image,ImageDraw
from tools import live_text_proof as P

K='id:converter';IK='id:source';RK='id:result'
INPUT=[80,180,340,100]; LABEL=[550,130,115,21]
VALUES=['',P.A,P.B]; OUTPUT=['',P.A.upper(),P.B.upper()]


def obs(stamp,i):
    w=[0,185,206][i]
    return dict(kind=P.KIND,key=K,stamp=stamp,box=[60,110,820,245],
                input=dict(key=IK,tag='textarea',label='Input text',box=INPUT,value=VALUES[i]),
                result=dict(key=RK,labelKey='id:output-label',label='Converted text',
                            labelBox=LABEL,box=[840-w,180,w,30] if i else None,value=OUTPUT[i]))


def shot(o,f):
    im=Image.new('L',(1600,1000),255);d=ImageDraw.Draw(im)
    x,y,w,h=LABEL
    for j in range(8,w-8,12):
        d.rectangle((x+j,y+3,x+j+5,y+h-4),fill=20)
        d.rectangle((x+j,y+8,x+j+7,y+10),fill=20)
    if f:
        x,y,w,h=o['result']['box']
        for j in range(8,w-8,12):
            if f==1:
                d.rectangle((x+j,y+4,x+j+4,y+h-5),fill=15)
                d.rectangle((x+j,y+h//2,x+j+8,y+h//2+2),fill=15)
            else:
                d.line((x+j,y+h-6,x+j+8,y+5),fill=15,width=3)
                d.rectangle((x+j,y+h-8,x+j+8,y+h-6),fill=15)
    z=io.BytesIO();im.save(z,'JPEG',quality=96);return z.getvalue()


def run(stamp,i,neg=False,alter=None):
    j=i if neg else i+1
    o=obs(stamp,i);r=obs(stamp,j)
    a=shot(o,i); b=a if alter=='image' else shot(r,j)
    receipt=dict(op=P.OP,probe=P.FIRST if i==0 else P.CONTRAST,control=neg,sameDocument=True,
                 key=K,inputKey=IK,resultKey=RK,beforeValue=VALUES[i],afterValue=VALUES[j],
                 targetValue=VALUES[i+1],at=12.5,point=[250/1600,230/1000])
    if alter=='actor':receipt['inputKey']='id:other'
    if alter=='echo':r['result']['value']=VALUES[j]
    if alter=='stale':r['result']['value']=OUTPUT[1]
    if alter=='only-space':r['result']['value']=VALUES[j].replace(' ','  ')
    return dict(surfaces=[[o],[r],[r]],frames=[(0,a),(1,b),(2,b)],liveTextReceipt=receipt)


def plan(i):
    return [dict(op=P.OP,value=P.FIRST if i==0 else P.CONTRAST,row=dict(liveTextKey=K),
                 liveTextIntent=dict(beforeValue=VALUES[i],targetValue=VALUES[i+1],inputKey=IK,resultKey=RK))]


class LiveTextProofTests(unittest.TestCase):
    def test_actual_glyph_on_both_synthetic_texts(self):
        n,a,b=run(1,0,True),run(2,0),run(3,0)
        first,px=P.verify(n,a,b,plan(0))
        self.assertGreater(px,0)
        self.assertEqual(first['surface']['resultLabel'],'Converted text')
        self.assertIsNotNone(first['surface']['labelROI'])
        self.assertEqual(P.state_at(b['surfaces'][-1],first),first['surface']['afterSig'])
        x,y,z=run(4,1,True),run(5,1),run(6,1)
        second,px=P.verify(x,y,z,plan(1),prior=first)
        self.assertGreater(px,0)
        self.assertEqual(first['surface']['afterSig'],second['surface']['beforeSig'])
        for why in ('actor','echo','only-space','image'):
            self.assertEqual(P.verify(n,a,run(3,0,alter=why),plan(0)),(None,0))
        self.assertEqual(P.verify(x,y,run(6,1,alter='stale'),plan(1),prior=first),(None,0))
