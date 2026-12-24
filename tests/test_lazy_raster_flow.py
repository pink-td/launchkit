"""In-memory replay receipts for late-visible canvas and grayscale transport."""
import io
from unittest import TestCase,mock
from PIL import Image
from tests.test_raster_scene_proof import scene, BOX
from tools import raster_scene_proof as r, local_image_sample as sample, native_raster_range as slider


def _phase(i):
    return [dict(op=r.OP,value=r.PROBES[i],row={'rasterKey':'id:canvas'})]


def _bind(run, stamp):
    for records in run['surfaces']:
        records[0]['elementStamp']=f'{stamp:024x}'
    return run


def _late(stamp, *items, receipt=False, mode='display-none'):
    run=_bind(scene(stamp,*items,receipt=receipt),stamp)
    for i in range(len(items) if not receipt else 1):
        run['surfaces'][i]=[dict(kind='native-raster-empty',key='id:canvas',
                                 hiddenMode=mode,documentStamp=stamp,elementStamp=f'{stamp:024x}')]
    return run


def _range(run, pos, stamp, *, bad=False):
    fact=dict(kind=slider.KIND,key='id:gray',stamp=stamp,box=[1190,432,240,28],step='1',
              min=0,max=100,labelKey='id:gray',labelBoundBy='aria-label')
    a=slider._fact(dict(fact,value=0))
    b=slider._fact(dict(fact,value=100 if pos else 0))
    assert a and b
    for rows, v in zip(run['surfaces'],(a,b,b)):
        rows[0]['grayRange']=v
    f='0'*64 if bad else b['fingerprint']
    run['rasterRangeReceipt']=dict(key=a['key'],stamp=stamp,box=a['box'],control=not pos,
                                   applied=pos,before=0,after=b['value'],at=1.24,
                                   identityFingerprint=a['identityFingerprint'],
                                   beforeFingerprint=a['fingerprint'],afterFingerprint=f,
                                   labelKey=a['labelKey'],labelBoundBy=a['labelBoundBy'])
    return run


class LazyCanvas(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.art=Image.open(io.BytesIO(sample.sample()['buffer'])).convert('RGB').resize((480,320))
        cls.gray=cls.art.convert('L').convert('RGB')
        cls.blank=Image.new('RGB',cls.art.size,'#4a4a4a')

    def test_same_hidden_canvas_with_real_signed_result_and_clean_hover(self):
        b,a=self.blank,self.art
        n=_late(101,b,b,b)
        x=_late(102,b,a,a,receipt=True)
        y=_late(103,b,a,a,receipt=True)
        proof,_=r.verify(n,x,y,_phase(0))
        self.assertIsNotNone(proof)
        self.assertEqual(proof['surface']['baselineVisibility'],'explicitly-hidden-native-canvas')
        self.assertEqual(r.present(y,proof)['elementStamp'],f'{103:024x}')
        y['surfaces'][2][0]['elementStamp']=f'{110:024x}'
        self.assertIsNone(r.verify(n,x,y,_phase(0))[0])

    def test_neither_projected_roi_motion_nor_chooser_in_control(self):
        b,a=self.blank,self.art
        x=_late(102,b,a,a,receipt=True)
        y=_late(103,b,a,a,receipt=True)
        for n in (_late(101,b,a,b), _late(101,a,a,a), _late(101,b,b,b)):
            if n['surfaceFrames'][0]==n['surfaceFrames'][1]==n['surfaceFrames'][2] or (
                n['surfaceFrames'][0][1]==n['surfaceFrames'][1][1] and n['surfaceFrames'][1][1]==n['surfaceFrames'][2][1]
                and n['surfaceFrames'][0][1]==_late(101,b,b,b)['surfaceFrames'][0][1]
            ):
                n['sceneReceipt']={'nativeChooser':True,'sha256':'0'*64}
            self.assertIsNone(r.verify(n,x,y,_phase(0))[0])
        replay=_late(103,a,a,a,receipt=True)
        self.assertIsNone(r.verify(_late(101,b,b,b),x,replay,_phase(0))[0])

    def test_range_motion_receipt_and_backing_and_screenshot_all_agree(self):
        b,a,g=self.blank,self.art,self.gray
        setup=[_late(i,b,a,a,receipt=True) for i in (101,102,103)]
        p,_=r.verify(_late(100,b,b,b),setup[1],setup[2],_phase(0))
        self.assertIsNotNone(p)
        prior=[r.present(z,p) for z in setup]
        n,x,y=(_range(_bind(scene(i,a,*rest,prior=prev),i),pos,i)
               for i,rest,prev,pos in zip((101,102,103),((a,a),(g,g),(g,g)),prior,(False,True,True)))
        q,_=r.verify(n,x,y,_phase(1),prior=p)
        self.assertIsNotNone(q)
        self.assertEqual(q['surface']['grayscaleControl'],'native-range-0-to-100')
        self.assertTrue(r.linked(y,p,q))
        bad=_range(y,True,103,bad=True)
        self.assertIsNone(r.verify(n,x,bad,_phase(1),prior=p)[0])
        wrong=_range(_bind(scene(103,a,g,g,prior=prior[2],other=(a,a,a)),103),True,103)
        self.assertIsNone(r.verify(n,x,wrong,_phase(1),prior=p)[0])



    def _brightness_receipt(self,run,stamp,positive,*,wrong=False):
        fact=dict(kind='native-brightness-range',mode='brightness',key='id:brightness',stamp=stamp,
                  box=[1190,432,240,28],step='1',min=0,max=200,labelKey='id:brightness',
                  labelBoundBy='aria-label')
        start=slider._fact(dict(fact,value=100),mode='brightness')
        end=slider._fact(dict(fact,value=80 if positive else 100),mode='brightness')
        assert start and end
        for rows,setting in zip(run['surfaces'],(start,end,end)):
            rows[0]['brightnessRange']=setting
        run['rasterRangeReceipt']=dict(mode='brightness',key=start['key'],stamp=stamp,box=start['box'],
                                      control=not positive,applied=positive,before=100,
                                      after=99 if wrong else end['value'],at=1.24,
                                      identityFingerprint=start['identityFingerprint'],
                                      beforeFingerprint=start['fingerprint'],afterFingerprint=end['fingerprint'],
                                      labelKey=start['labelKey'],labelBoundBy=start['labelBoundBy'])
        return run

    def test_import_observer_does_not_require_effect_control(self):
        captured=dict(scene(101,self.art,self.art,self.art)['surfaces'][0][0],legacyGray=False)
        class Page:
            url='https://preview.invalid/'
            def evaluate(self,js):return [dict(captured)]
        with mock.patch.object(sample,'candidate_rows',return_value=[]):
            self.assertEqual(r.observe(Page()),[])
        with mock.patch.object(sample,'candidate_rows',return_value=[{}]),\
             mock.patch.object(r,'_bound',return_value=('id:canvas',101,object(),'f'*24)),\
             mock.patch.object(r,'_range',return_value=None):
            actual=r.observe(Page())
            self.assertEqual(len(actual),1)
            self.assertEqual(actual[0]['elementStamp'],'f'*24)
            self.assertNotIn('grayRange',actual[0])

    def test_true_darkening_requires_native_range_and_pixel_signatures(self):
        b,a=self.blank,self.art
        dark=a.point(lambda v:round(v*.8))
        setup=[_late(i,b,a,a,receipt=True) for i in (101,102,103)]
        p,_=r.verify(_late(100,b,b,b),setup[1],setup[2],_phase(0))
        self.assertIsNotNone(p)
        prior=[r.present(z,p) for z in setup]
        def run(i,target,pos,**kw):
            return self._brightness_receipt(
                _bind(scene(i,a,target,target,prior=prior[i-101],other=kw.get('other')),i),
                i,pos,wrong=kw.get('wrong',False))
        n,x,y=run(101,a,False),run(102,dark,True),run(103,dark,True)
        q,_=r.verify(n,x,y,_phase(2),prior=p)
        self.assertIsNotNone(q)
        self.assertEqual(q['matched'],['Visible artwork darkened'])
        self.assertEqual(q['surface']['brightnessControl'],'native-range-100-to-80')
        self.assertTrue(r.linked(y,p,q))
        self.assertEqual(q['surface']['beforeSig'],p['surface']['afterSig'])
        self.assertNotEqual(q['surface']['afterSig'],q['surface']['beforeSig'])
        bad = [run(103,a,True,other=(a,dark,dark)),run(103,dark,True,other=(a,a,a)),
               run(103,Image.new('RGB',a.size,'#555'),True),run(103,dark,True,wrong=True),
               run(103,a.point(lambda v:round(v*.45)),True)]
        for attempt in bad:
            self.assertIsNone(r.verify(n,x,attempt,_phase(2),prior=p)[0])
        y['rasterRangeReceipt']['mode']='grayscale'
        self.assertIsNone(r.verify(n,x,y,_phase(2),prior=p)[0])
