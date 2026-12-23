import unittest
from PIL import Image
from backend.cinema import timer_lens


class Clip:
    def __init__(self,i,c,d):
        self.images=[Image.new('RGB',(1600,1000),v) for v in (c,d)]
        self.indices=tuple(i)
    def get(self,u):
        return self.images[int(u)],self.indices[int(u)]


def rows():
    out=[]
    for i,phase in enumerate(('timer:start','timer:pause')):
        state=dict(kind='native-timer',scope='native-clock-transport-v1',key='id:clock',phase=phase,
                   direction=-1,baselineSeconds=(1500,1496)[i],observedSeconds=(1498,1496)[i],
                   beforeSig='ab'[i]*64,afterSig='bc'[i]*64)
        out.append(dict(proved=True,resultKind='native-timer',file='one.clip',hash='1'*64,
                        sourceFrames=[[0,4],[4,8]][i],resultROI=(.5,.42,.083,.064),
                        linkage='same_native_clock_started_advanced_then_held',
                        surface=state,actions=[dict(op='timer_transport',probe=phase)]))
    return out


class TimerLens(unittest.TestCase):
    def test_before_and_after_keep_opaque_source_pixels_and_independent_mapping(self):
        a,b=rows()
        plan=timer_lens.select([a,b])
        self.assertIsNotNone(plan)
        shade=Image.new('RGB',(56,32),(30,32,35))
        art=dict(palettes=[(shade,shade,(30,32,35),(30,32,35))])
        clips=[Clip((0,4),'#8aaab4','#555555'),Clip((4,8),'#555555','#edc58c')]
        for method,expected in [(timer_lens.opening,[0]),(timer_lens.closing,[0,8])]:
            visual,meta=method(art,clips,[a,b],plan,.85)
            self.assertTrue(meta['qualifiedForDecode'])
            self.assertEqual([x['sourceFrame'] for x in meta['layers']],expected)
            for layer in meta['layers']:
                x,y,w,h=layer['resultROI']
                i,s=layer['row'],layer['sourceSample']
                self.assertEqual(visual.getpixel((int(x+w/2),int(y+h/2))),clips[i].images[s].getpixel((0,0)))
            if len(meta['layers'])==2:
                l,r=(x['resultROI'] for x in meta['layers'])
                self.assertLess(l[0]+l[2],r[0])
                self.assertGreater(r[2],l[2])
        b['surface']['key']='id:other'
        self.assertIsNone(timer_lens.select([a,b]))
