import io
import unittest
from PIL import Image,ImageDraw
from tools import native_interval_result as P

KEY='id:chart'
COLOR=(44,70,173)
BOX=[100,120,1000,320]


def row(name,stamp,duration,y,x=350):
    visible=name!='Existing item'
    if not visible:x+=1200
    return dict(key='id:generated-'+str(stamp)+'-'+str(y),name=name,box=[120,y,950,60],layoutBox=[120,y,2050,60],
                nameControl={'key':'id:enter-'+str(stamp)+'-'+str(y),'box':[133,y+14,145,25]},
                start={'index':0,'display':'Dec 23','count':395},duration=duration,barLabel=name,
                bar={'box':[x,y+8,24*duration,44],'color':'rgb(44, 70, 173)','visible':visible,
                     'labelBox':[x+24*duration+6,y+21,92,19]})


def frame(items,ghost=False):
    a=Image.new('RGB',(1600,1000),'white');d=ImageDraw.Draw(a)
    for r in items:
        if not r['bar']['visible']:continue
        x,y,w,h=r['bar']['box']
        if not ghost:d.rectangle((x,y,x+w-1,y+h-1),fill=COLOR)
        if not ghost:
            x,y,w,h=r['bar']['labelBox']
            for j in range(8,w-8,12):
                d.rectangle((x+j,y+3,x+j+4,y+h-4),fill='black')
                d.rectangle((x+j,y+h//2,x+j+7,y+h//2+2),fill='black')
    o=io.BytesIO(); a.save(o,'JPEG',quality=96); return o.getvalue()


def run(stamp,mode,alter=None):
    phase0=[row('Existing item',stamp,5,150)]
    phase1=phase0[:]
    if mode in ('extend','held'):phase0.append(row(P.TITLE,stamp,6,220))
    if mode=='held':phase1=phase0[:]
    if mode in ('create','extend'):phase1.append(row(P.TITLE,stamp,6 if mode=='create' else 8,220))
    if alter=='move-old':phase1[0]=row('Existing item',stamp,5,150,370)
    if alter=='move-id':phase1[-1]['key']='id:unexpected'
    if alter=='heading':phase1[-1]['barLabel']='Dec 23'
    if alter=='unscaled':phase1[-1]['bar']['box'][2]=150
    if alter=='detached-label':phase1[-1]['bar']['labelBox'][0]+=10
    if alter=='offscreen-subject':phase1[-1]['bar']['visible']=False
    def state(rows):return [dict(kind=P.KIND,key=KEY,stamp=stamp,box=BOX,rows=rows)]
    f0=frame(phase0); f1=frame(phase1,alter=='no-camera')
    return dict(surfaces=[state(phase0),state(phase1),state(phase1)],frames=[(0,f0),(1,f1),(2,f1)])


def narrow_run(stamp, mode, *, false_paint=False):
    # Doc-visible duration changes from 3 to 4. The label at a fixed
    # right-side margin occupies the former fixed extension sampling lanes.
    old = row(P.TITLE, stamp, 3, 220)
    end = row(P.TITLE, stamp, 3 if mode == 'held' else 4, 220)
    for named in (old, end):
        bar = named['bar']
        bar['box'][2:4] = [18 * named['duration'], 20]
        bx, by, bw, bh = bar['box']
        bar['labelBox'] = [bx + bw + 7, by + 1, 110, bh - 2]
    def state(named):
        return [dict(kind=P.KIND, key=KEY, stamp=stamp, box=BOX, rows=[named])]
    actual = end
    if false_paint:
        actual = dict(end, bar=dict(end['bar'], box=old['bar']['box']))
    f0, f1 = frame([old]), frame([actual])
    return dict(surfaces=[state(old), state(end), state(end)],
                frames=[(0, f0), (1, f1), (2, f1)])


def plan(probe):
    return [dict(op='interval_task',value=probe,row=dict(intervalChartKey=KEY,box=[300,400,60,20]))]


class NativeIntervalTest(unittest.TestCase):
    def test_native_named_bar_lifecycle(self):
        c=plan(P.CREATE);e=plan(P.EXTEND)
        empty,a,b=run(1,'empty'),run(2,'create'),run(3,'create')
        first,n=P.verify(empty,a,b,c)
        self.assertGreater(n,0)
        self.assertEqual(P.state_at(b['surfaces'][2],first),first['surface']['afterSig'])
        held,x,y=run(1,'held'),run(2,'extend'),run(3,'extend')
        second,n=P.verify(held,x,y,e,prior=first)
        self.assertGreater(n,0)
        self.assertEqual(first['surface']['afterSig'],second['surface']['beforeSig'])
        self.assertFalse(second['surface']['persistenceProved'])
        for probe in ('move-old','move-id','heading','unscaled','detached-label','offscreen-subject','no-camera'):
            self.assertEqual(P.verify(held,x,run(3,'extend',probe),e,prior=first),(None,0))
        self.assertEqual(P.verify(held,x,x,e,prior=first),(None,0))


    def test_label_aware_check_for_a_narrow_true_extension(self):
        neg = narrow_run(1, 'held')
        one, two = narrow_run(2, 'extend'), narrow_run(3, 'extend')
        result, pixels = P.verify(neg, one, two, plan(P.EXTEND))
        self.assertGreater(pixels, 0)
        self.assertEqual(result['surface']['duration'], 4)
        # A changed DOM readout and moved label, with old bar pixels, do not count.
        self.assertEqual(P.verify(neg, one, narrow_run(3,'extend',false_paint=True),
                                  plan(P.EXTEND)), (None, 0))
