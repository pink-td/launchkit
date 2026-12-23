from copy import deepcopy
import unittest

from PIL import Image, ImageChops, ImageDraw

from backend.cinema import palette_lens as lens
from backend.cinema.comparison_lens import NATIVE, _view


class Clip:
    def __init__(self,row,images):
        self.row=deepcopy(row)
        self.images=images
    def get(self,u):
        i=0 if u==0 else 1
        return self.images[i],self.row['sourceFrames'][i]


def fixture():
    result=[.52,.48,.92,.48]; label=[.52,.65,.91,.09]; control=[.2,.16,.15,.08]
    palette=[(122,73,171),(211,63,73),(40,156,124),(197,107,41),(215,110,167),(58,115,200)]
    def ui(colors):
        im=Image.new('RGB',(320,200),(231,231,229));d=ImageDraw.Draw(im)
        d.rectangle((30,25,90,36),fill=(35,36,60))
        for i,c in enumerate(colors):
            x=20+round(i*292/len(colors));right=20+round((i+1)*292/len(colors))-1
            d.rectangle((x,48,right,143),fill=c)
            d.rectangle((x+4,126,min(x+27,right-1),133),fill=(20,20,20))
        return im
    def row(i,op,a,b,num1,num2,frames,window):
        s=dict(kind='native-palette',scope='native-palette/v1',key='palette-grid',sourceStamp=45,
               beforeSig=a*64,afterSig=b*64,beforeCount=num1,count=num2,probe=op,
               resultROI=result,labelROI=label)
        return dict(id=i,proved=True,mediaSource=next(iter(NATIVE)),file='same.clip',hash='a'*64,
                    sourceFrames=frames,sourceRange=window,resultROI=result,control=control,
                    surface=s,op='palette_step',value=op,linkage=lens._LINK if i else 'pinned_verified_seed')
    rows=[row(0,'palette:generate','1','2',5,5,[1,4],[.1,.4]),
          row(1,'palette:resize','2','3',5,6,[5,9],[.5,.9])]
    before=ui([(70,120,156)]*5); middle=ui(palette[:5]); final=ui(palette)
    return rows,[Clip(rows[0],[before,middle]),Clip(rows[1],[middle,final])]


class Lens(unittest.TestCase):
    def test_mapped_pixels_and_distinct_authentic_endpoints(self):
        rows,clips=fixture();plan=lens.select(rows,clips)
        self.assertIsNotNone(plan)
        a,first=lens.opening(clips,rows,plan,0)
        b,last=lens.ending(clips,rows,plan,1)
        self.assertEqual((first['kind'],last['kind']),(lens.OPENING,lens.ENDING))
        self.assertEqual((first['sourceFrame'],last['sourceFrame']),(1,9))
        self.assertIsNotNone(first['nativeContextROI'])
        self.assertIsNotNone(last['nativeHexLayer']['resultROI'])
        for i,(out,record,src) in enumerate(((a,first,clips[0].images[0]),(b,last,clips[1].images[1]))):
            layer,=record['layers']
            self.assertEqual(layer['row'],i)
            x,y,w,h=layer['targetRect']
            self.assertIsNone(ImageChops.difference(out.crop((x,y,x+w,y+h)),
                _view(src,layer['sourceCrop'],layer['targetRect'])).getbbox())
        self.assertIsNone(ImageChops.difference(b,lens.ending(clips,rows,plan,0)[0]).getbbox())

    def test_refuses_different_clip_or_merely_similar_palette(self):
        rows,clips=fixture()
        rows[1]['surface']['beforeSig']='7'*64
        clips[1].row=deepcopy(rows[1])
        self.assertIsNone(lens.select(rows,clips))
        rows,clips=fixture()
        rows[1]['hash']='e'*64
        clips[1].row=deepcopy(rows[1])
        self.assertIsNone(lens.select(rows,clips))
