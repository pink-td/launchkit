import io
import unittest
from PIL import Image,ImageDraw,ImageFont
from tools import text_metrics_proof as P

K='id:metrics'
I='id:source'
W='id:words'
SAMPLES=['',P.A,P.B]
FONT=ImageFont.load_default(20)


def metric(k,v,x):
    label='Words' if k=='words' else 'Characters'
    width=13*len(str(v))+4
    return dict(key='id:'+k,labelKey='id:'+k+'-label',label=label,labelBox=[x-55,115,100,25],
                box=[x-width,170,width,24],metric=k,value=str(v))


def observe(stamp,i):
    exp=P.expected(SAMPLES[i])
    rs=[metric(name,exp[name],x) for name,x in (('words',590),('characters',725))]
    return dict(kind=P.KIND,key=K,stamp=stamp,box=[60,100,820,255],
                input=dict(key=I,tag='textarea',label='Input text',box=[95,160,280,90],value=SAMPLES[i]),
                result=dict(rs[0]),metrics=rs)


def camera(record,skip=None):
    o=Image.new('L',(1600,1000),255);d=ImageDraw.Draw(o)
    for v in record['metrics']:
        x,y,w,h=v['box']
        if v['metric']!=skip:d.text((x+2,y+1),v['value'],font=FONT,fill='black')
        d.text((v['labelBox'][0]+2,v['labelBox'][1]+2),v['label'],font=FONT,fill='black')
    z=io.BytesIO();o.save(z,'JPEG',quality=94);return z.getvalue()


def trial(stamp,i,neg=False,alter=None):
    j=i if neg else i+1
    old=observe(stamp,i);new=observe(stamp,j)
    a=camera(old);b=camera(new,skip='characters' if alter=='blank' else None)
    if alter=='wrong':new['metrics'][1]['value']='9'
    if alter=='same-box':new['metrics'][1]['box']=new['metrics'][0]['box']
    receipt=dict(op=P.OP,probe=P.FIRST if i==0 else P.CONTRAST,control=neg,sameDocument=True,
                 key=K,inputKey=I,resultKey=W,beforeValue=SAMPLES[i],afterValue=SAMPLES[j],
                 targetValue=SAMPLES[i+1],at=9,point=[235/1600,205/1000])
    return dict(surfaces=[[old],[new],[new]],frames=[(0,a),(1,b),(2,b)],liveTextReceipt=receipt)


def plan(i):
    return [dict(op=P.OP,value=P.FIRST if i==0 else P.CONTRAST,row=dict(textMetricsKey=K),
                 textMetricsIntent=dict(beforeValue=SAMPLES[i],targetValue=SAMPLES[i+1],inputKey=I,resultKey=W))]


class TextMetricsProof(unittest.TestCase):
    def test_two_distinct_native_counters_and_two_synthetic_inputs(self):
        n,a,b=trial(1,0,True),trial(2,0),trial(3,0)
        first,px=P.verify(n,a,b,plan(0))
        self.assertGreater(px,0)
        self.assertEqual(first['surface']['metricValues'],{'words':'4','characters':'24'})
        self.assertEqual(P.state_at(b['surfaces'][-1],first),first['surface']['afterSig'])
        c,d,e=trial(4,1,True),trial(5,1),trial(6,1)
        second,px=P.verify(c,d,e,plan(1),prior=first)
        self.assertGreater(px,0)
        self.assertEqual(second['surface']['metricValues'],{'words':'7','characters':'42'})
        self.assertEqual(second['surface']['beforeSig'],first['surface']['afterSig'])
        for bad in ('blank','wrong','same-box'):
            self.assertEqual(P.verify(n,a,trial(3,0,alter=bad),plan(0)),(None,0))
        self.assertEqual(P.verify(n,a,a,plan(0)),(None,0))
        self.assertEqual(P.verify(c,d,e,plan(1)),(None,0))
