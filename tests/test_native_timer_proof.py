import io
import unittest
from PIL import Image, ImageDraw, ImageFont
from tools import native_timer_proof as timer


def record(t):
    return dict(kind='native-timer',key='id:timer',display=t,box=[290,250,230,76],
                controls={phase:dict(key='id:'+phase,box=[290+100*i,350,80,33],enabled=True)
                          for i,phase in enumerate(('start','pause'))})


def run(*ticks, pixels=None, shifts=(0,0,0)):
    f=ImageFont.load_default(size=62)
    frames=[]
    for i,s in enumerate(pixels or ticks):
        im=Image.new('RGB',(1600,1000),'white')
        ImageDraw.Draw(im).text((300,250+shifts[i]),s,fill='black',font=f)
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

    def test_pause_camera_leadin_records_one_real_tick_before_any_click(self):
        from unittest.mock import Mock, patch
        row=self.plan(1)[0]["row"]
        page=Mock()
        checks=Mock()
        expected=dict(phase=timer.PROBES[1],kind="native-timer",scope=timer.SCOPE,
                      key=row["timerKey"],direction=-1)
        photos=run("24:58","24:57","24:57")["surfaceFrames"][:2]
        before=record("24:58")
        after=record("24:57")
        with patch.object(timer,"observe",side_effect=[before,before,after,after]):
            answer=timer.capture_visible_pause_leadin(page,row,expected,Mock(side_effect=photos),checks)
        self.assertEqual((answer["baselineSeconds"],answer["beforeClickSeconds"]),(1498,1497))
        self.assertEqual((answer["before"],answer["beforeClickFrame"]),tuple(photos))
        page.mouse.click.assert_not_called()
        self.assertEqual(checks.call_count,4)
        bad=Mock(side_effect=[photos[0],(photos[1][0],photos[0][1])])
        with patch.object(timer,"observe",side_effect=[before,before,after,after]):
            with self.assertRaisesRegex(timer.TimerRejected,"not_visible"):
                timer.capture_visible_pause_leadin(page,row,expected,bad,checks)
        changed=record("24:57"); changed["controls"]["pause"]["key"]="id:wrong"
        with patch.object(timer,"observe",side_effect=[before,before,changed]):
            with self.assertRaisesRegex(timer.TimerRejected,"lost_its_original"):
                timer.capture_visible_pause_leadin(page,row,expected,Mock(side_effect=photos),checks)

    def test_dom_only_and_impossibly_quick_native_ticks_refused(self):
        idle=run('25:00','25:00','25:00')
        start=run('25:00','24:59','24:58')
        painted=run('25:00','24:59','24:58',pixels=['25:00']*3)
        self.assertIsNone(timer.verify(idle,start,painted,self.plan(0))[0])
        start['surfaceFrames']=[(10+i*.1,b) for i,(_,b) in enumerate(start['surfaceFrames'])]
        self.assertIsNone(timer.verify(idle,start,start,self.plan(0))[0])



def switching(*ticks, phases=('start','pause','pause'), shape='shared', pixels=None, shifts=(0,0,0)):
    trial=run(*ticks,pixels=pixels,shifts=shifts)
    for records,active,dy in zip(trial['surfaces'],phases,shifts):
        r=records[0]
        r['transport']=shape
        r['box'][1]+=dy
        r['controls']={q:dict(key='id:transport' if shape=='shared' else 'id:'+q,
                               box=[290,350+dy,90 if q=='pause' else 70,33] if q==active else None,
                               enabled=q==active)
                       for q in ('start','pause')}
    return trial


class NativeTransportShapes(unittest.TestCase):
    def test_single_or_alternating_button_start_and_resume(self):
        for shape in ('shared','alternating'):
            idle=switching('30:00','30:00','30:00',phases=('start',)*3,shape=shape)
            first=switching('30:00','29:59','29:58',shape=shape)
            second=switching('30:00','29:58','29:57',shape=shape)
            start=timer._rows(first['surfaces'][0][0])[0]
            a,count=timer.verify(idle,first,second,[dict(op=timer.OP,row=start,value=timer.PROBES[0])])
            self.assertGreater(count,20)
            running=switching('29:57','29:56','29:55',phases=('pause',)*3,shape=shape)
            hold=switching('29:57','29:57','29:57',phases=('pause','start','start'),shape=shape)
            other=switching('29:58','29:57','29:57',phases=('pause','start','start'),shape=shape)
            pause=timer._rows(hold['surfaces'][0][0])[0]
            z,count=timer.verify(running,hold,other,[dict(op=timer.OP,row=pause,value=timer.PROBES[1])])
            self.assertGreater(count,20)
            self.assertTrue(timer.linked(hold,a,z))

    def test_clock_panel_reflow_is_not_itself_a_tick(self):
        idle=switching('30:00','30:00','30:00',phases=('start',)*3)
        first=switching('30:00','29:59','29:58',shifts=(0,23,23))
        alt=switching('30:00','29:58','29:57',shifts=(0,23,23))
        row=timer._rows(first['surfaces'][0][0])[0]
        plan=[dict(op=timer.OP,row=row,value=timer.PROBES[0])]
        evidence,_=timer.verify(idle,first,alt,plan)
        self.assertIsNotNone(evidence)
        self.assertTrue(timer.shows(first,-1,evidence))
        impostor=switching('30:00','29:59','29:58',pixels=('30:00',)*3,shifts=(0,23,23))
        self.assertIsNone(timer.verify(idle,first,impostor,plan)[0])
        alt['surfaces'][1][0]['controls']['pause']['box'][1]-=19
        self.assertIsNone(timer.verify(idle,first,alt,plan)[0])

    def test_reject_label_only_hover_ticks_and_unrelated_toggles(self):
        idle=switching('30:00','30:00','30:00',phases=('start',)*3)
        first=switching('30:00','29:59','29:58')
        row=timer._rows(first['surfaces'][0][0])[0]
        plan=[dict(op=timer.OP,row=row,value=timer.PROBES[0])]
        for unsafe in (
            switching('30:00','30:00','30:00'), # letters changed, seconds did not
            switching('30:00','29:59','29:59'), # one tick then stops
            switching('30:00','29:59','29:58',phases=('start',)*3),
            switching('30:00','29:59','29:58',pixels=('30:00',)*3),
        ):
            self.assertIsNone(timer.verify(idle,first,unsafe,plan)[0])
        self.assertIsNone(timer.verify(first,first,first,plan)[0])
        first['surfaces'][2][0]['controls']['pause']['box'][0]+=220
        self.assertIsNone(timer.verify(idle,first,first,plan)[0])

if __name__=='__main__':
    unittest.main()
