import io
import unittest
from PIL import Image,ImageDraw
from tools import live_numeric_proof as P

K='id:widget';RK='id:annual-estimate'
SL=[100,120,230,20]
LAB=[520,125,146,26]
INTS=[25,38,73]
VALS=['$20.00','$125.50','$204.55']


def obs(stamp,x,value,style=0):
    w=[92,118,108][style]
    return dict(kind=P.KIND,key=K,stamp=stamp,box=[80,100,820,260],
                range=dict(key='id:amount',label='Capacity amount',box=SL,min=5,max=100,step=1,value=x),
                result=dict(key=RK,labelKey='id:estimate-label',label='Monthly Payment',labelBox=LAB,box=[830-w,175,w,29],value=value))


def frame(state,style):
    im=Image.new('L',(1600,1000),255)
    x,y,w,h=state['result']['box'];d=ImageDraw.Draw(im)
    for i in range(8,w-8,11):
        if style==0:
            d.rectangle((x+i,y+3,x+i+7,y+10),fill=10)
            d.rectangle((x+i,y+h-8,x+i+5,y+h-5),fill=10)
        if style==1:
            d.rectangle((x+i,y+5,x+i+4,y+h-5),fill=10)
            d.rectangle((x+i,y+13,x+i+8,y+16),fill=10)
        if style==2:
            d.line((x+i,y+h-6,x+i+7,y+5),fill=10,width=3)
            d.rectangle((x+i,y+h-9,x+i+8,y+h-6),fill=10)
    o=io.BytesIO();im.save(o,'JPEG',quality=96);return o.getvalue()


def run(stamp,stage,control=False,mut=None):
    a=stage;b=stage if control else stage+1
    phase=P.FIRST if stage==0 else P.CONTRAST
    old=obs(stamp,INTS[a],VALS[a],a); new=obs(stamp,INTS[b],VALS[b],b)
    receipt=dict(op=P.OP,key=K,probe=phase,control=control,sameDocument=True,
                 beforeValue=str(INTS[a]),afterValue=str(INTS[b]),targetValue=str(INTS[stage+1]),resultKey=RK,
                 beforeResult=VALS[a],afterResult=VALS[b],at=100.23,point=[215/1600,130/1000])
    if mut=='stamp':new['stamp']+=10
    if mut=='wallet':
        new['result']['label']='Account payment'
    if mut=='echo':
        new['result']['value']='$'+str(INTS[b])+'.00';receipt['afterResult']=new['result']['value']
    if mut=='point':receipt['point']=[.8,.7]
    z=frame(old,a);y=z if mut=='pixels' else frame(new,b)
    return dict(surfaces=[[old],[new],[new]],frames=[(0,z),(1,y),(2,y)],liveNumericReceipt=receipt)


def plan(stage):
    p=P.FIRST if stage==0 else P.CONTRAST
    return [dict(op=P.OP,value=p,row=dict(liveNumericKey=K),
                 liveNumericIntent=dict(beforeValue=str(INTS[stage]),targetValue=str(INTS[stage+1]),resultKey=RK))]


class LiveNumericTest(unittest.TestCase):
    def test_passive_output_and_linked_new_input(self):
        n,a,b=run(1,0,True),run(2,0),run(3,0)
        v,npx=P.verify(n,a,b,plan(0))
        self.assertGreater(npx,0)
        self.assertFalse(v['surface']['arithmeticCertified'])
        self.assertEqual(v['surface']['label'],'Monthly Payment')
        self.assertEqual(P.state_at(b['surfaces'][-1],v),v['surface']['afterSig'])
        vv,npx=P.verify(run(4,1,True),run(5,1),run(6,1),plan(1),prior=v)
        self.assertGreater(npx,0)
        self.assertEqual(v['surface']['afterSig'],vv['surface']['beforeSig'])
        for mut in ('stamp','wallet','echo','point','pixels'):
            self.assertEqual(P.verify(n,a,run(3,0,mut=mut),plan(0)),(None,0))
        self.assertEqual(P.verify(n,a,a,plan(0)),(None,0))
        self.assertEqual(P.verify(run(4,1,True),run(5,1),run(6,1),plan(1)),(None,0))
