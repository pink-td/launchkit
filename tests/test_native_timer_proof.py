import io
import unittest
from PIL import Image, ImageDraw, ImageFont
from tools import native_timer_proof as timer


def record(t):
    return dict(kind='native-timer',key='id:timer',display=t,box=[290,250,230,76],
                controls={phase:dict(key='id:'+phase,box=[290+100*i,350,80,33],enabled=True)
                          for i,phase in enumerate(('start','pause'))})


def run(*ticks, pixels=None):
    f=ImageFont.load_default(size=62)
    frames=[]
    for i,s in enumerate(pixels or ticks):
        im=Image.new('RGB',(1600,1000),'white')
        ImageDraw.Draw(im).text((300,250),s,fill='black',font=f)
        sink=io.BytesIO()
        im.save(sink,format='JPEG',quality=90)
        frames.append((10+1.20*i,sink.getvalue()))
    return dict(surfaces=[[record(v)] for v in ticks], surfaceFrames=frames)


class TimerProof(unittest.TestCase):
    def plan(self,n):
        row=timer._rows(record('25:00'))[n]
        return [dict(op=timer.OP,row=row,value=timer.PROBES[n])]

    def test_native_start_then_pause_and_active_hover_control(self):
        idle=run('25:00','25:00','25:00')
        start=run('25:00','24:59','24:58')
        other=run('25:00','24:58','24:57')
        a,count=timer.verify(idle,start,other,self.plan(0))
        self.assertGreater(count,20)
        self.assertTrue(timer.shows(start,-1,a))
        continued=run('24:57','24:56','24:55')
        hold=run('24:57','24:57','24:57')
        boundary=run('24:58','24:57','24:57')
        b,count=timer.verify(continued,hold,boundary,self.plan(1))
        self.assertGreater(count,20)
        self.assertTrue(timer.linked(hold,a,b))
        self.assertFalse(timer.linked(idle,a,b))
        self.assertIsNone(timer.verify(idle,idle,idle,self.plan(1))[0])
        self.assertIsNone(timer.verify(continued,continued,hold,self.plan(1))[0])

    def test_dom_only_and_impossibly_quick_native_ticks_refused(self):
        idle=run('25:00','25:00','25:00')
        start=run('25:00','24:59','24:58')
        painted=run('25:00','24:59','24:58',pixels=['25:00']*3)
        self.assertIsNone(timer.verify(idle,start,painted,self.plan(0))[0])
        start['surfaceFrames']=[(10+i*.1,b) for i,(_,b) in enumerate(start['surfaceFrames'])]
        self.assertIsNone(timer.verify(idle,start,start,self.plan(0))[0])


if __name__=='__main__':
    unittest.main()
