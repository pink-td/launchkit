from copy import deepcopy
import unittest

from PIL import Image, ImageChops, ImageDraw

from backend.cinema import readout_lens as lens
from backend.cinema.comparison_lens import NATIVE, _view


class Clip:
    def __init__(self,row,samples):
        self.row=deepcopy(row)
        self.samples=samples

    def get(self,u):
        i=0 if u==0 else 1
        return self.samples[i],self.row['sourceFrames'][i]


def data(family):
    result=[.86,.5,.16,.16]
    label=[.14,.5,.23,.14]
    control=[.26,.22,.3,.1]
    op,probes,link,_=lens._FAMILIES[family]
    def image(pattern):
        out=Image.new('RGB',(320,200),(218,229,231))
        d=ImageDraw.Draw(out)
        for x in range(15,74,7):
            d.rectangle((x,93,x+3,106),fill=(28,43,65))
        for x in range(250+pattern*2,295,7-pattern):
            d.rectangle((x,89,x+1+pattern,110+pattern),fill=(14,33,54))
        for y in range(32,50,5):
            d.rectangle((39,y,124,y+2),fill=(81,103,118))
        return out
    def row(i):
        s=dict(kind=family,scope=family+'/v1',key='native-widget',literalText=True,label='Result Balance',
               resultROI=result,labelROI=label,beforeSig=str(i+1)*64,afterSig=str(i+2)*64,probe=probes[i])
        if family=='native-live-numeric':
            s.update(resultKey='id:result',labelKey='id:title')
        elif family in ('native-live-text','native-text-metrics'):
            s.update(inputKey='id:original',resultKey='id:result',labelKey='id:title',resultLabel=s.pop('label'))
        else:
            s.update(calculatorKey='panel',slot=0,textKey='id:result')
        return dict(id=i,proved=True,mediaSource=next(iter(NATIVE)),file='actual.clip',hash='c'*64,
                    sourceFrames=[1+4*i,4+5*i],sourceRange=[.10+.4*i,.4+.5*i],
                    resultROI=result,control=control,surface=s,op=op,value=probes[i],linkage=link,
                    nativeResultContext=dict(kind='native-readonly-result-label',visibleInResultFrame=True,
                                             roi=label,label='Result Balance'))
    rows=[row(0),row(1)]
    return rows,[Clip(rows[0],[image(0),image(1)]),Clip(rows[1],[image(1),image(2)])]


class Readout(unittest.TestCase):
    def test_genuine_separate_label_and_readout_mapping_across_families(self):
        for family in lens._FAMILIES:
            rows,clips=data(family)
            plan=lens.select(rows,clips)
            self.assertIsNotNone(plan,family)
            a,first=lens.opening(clips,rows,plan,0)
            b,last=lens.ending(clips,rows,plan,.9)
            self.assertEqual((first['kind'],last['kind']),(lens.OPENING,lens.ENDING))
            self.assertEqual((first['sourceFrame'],last['sourceFrame']),(1,9))
            self.assertIsNotNone(first['nativeContextROI'])
            self.assertLess(last['labelLayer']['resultROI'][0],last['layers'][0]['resultROI'][0])
            self.assertIsNone(ImageChops.difference(b,lens.ending(clips,rows,plan,0)[0]).getbbox())
            for i,(out,record,src) in enumerate(((a,first,clips[0].samples[0]),(b,last,clips[1].samples[1]))):
                layer,=record['layers']
                self.assertEqual(layer['row'],i)
                x,y,w,h=layer['targetRect']
                self.assertIsNone(ImageChops.difference(out.crop((x,y,x+w,y+h)),
                    _view(src,layer['sourceCrop'],layer['targetRect'])).getbbox())

    def test_rejects_false_label_or_different_clip_even_if_both_rows_proved(self):
        rows,clips=data('native-live-numeric')
        rows[1]['nativeResultContext']['roi']=[.5,.5,.1,.1]
        clips[1].row=deepcopy(rows[1])
        self.assertIsNone(lens.select(rows,clips))
        rows,clips=data('native-numeric-panel')
        rows[1]['hash']='d'*64
        clips[1].row=deepcopy(rows[1])
        self.assertIsNone(lens.select(rows,clips))
