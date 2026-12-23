import io
import unittest
from PIL import Image,ImageDraw
from tools import native_palette_proof as P

KEY='id:palette'
A=[(245,33,60),(40,175,230),(42,234,114)]
B=[(76,53,216),(230,199,37),(225,49,188)]
C=[(39,228,219),(246,157,41),(156,39,145)]
D=[(141,240,87),(230,23,117),(67,67,191)]


def native(stamp,colors):
    entries=[]
    width=720//len(colors)
    for i,rgb in enumerate(colors):
        x=220+i*width
        entries.append(dict(key='id:swatch'+str(i),hex='#'+''.join('%02x'%n for n in rgb),rgb=rgb,
                            box=[x,230,width-6,250],sampleBox=[x+10,245,width-26,145],
                            labelBox=[x+20,412,83,23]))
    return dict(kind=P.KIND,key=KEY,stamp=stamp,box=[210,220,740,280],entries=entries,
                generate=dict(key='id:generate',box=[225,120,130,32],label='Generate palette'),
                size=dict(key='id:size',box=[530,120,250,32],label='Palette size',min=2,max=8,step=1,value=len(colors)))


def jpeg(p,stripes=False,hide_last=False):
    im=Image.new('RGB',(1600,1000),'white');d=ImageDraw.Draw(im)
    for index,e in enumerate(p['entries']):
        x,y,w,h=e['box'];rgb=e['rgb']
        d.rectangle((x,y,x+w-1,y+h-1),fill=rgb)
        if stripes:
            for offset in range(0,w,16):d.rectangle((x+offset,y,x+offset+8,y+h-1),fill='gray')
        if hide_last and index==len(p['entries'])-1:continue
        x,y,w,h=e['labelBox']
        ink='black' if .299*rgb[0]+.587*rgb[1]+.114*rgb[2]>125 else 'white'
        for j in range(8,w-8,10):
            d.rectangle((x+j,y+4,x+j+4,y+h-4),fill=ink)
            d.rectangle((x+j,y+h//2,x+j+6,y+h//2+2),fill=ink)
    o=io.BytesIO();im.save(o,'JPEG',quality=94);return o.getvalue()


def run(stamp,pre,result,fail=None):
    a=native(stamp,pre);b=native(stamp,result);c=native(stamp,result)
    if fail=='text':c['entries'][0]['hex']='#123456'
    if fail=='count':c['size']['value']+=1
    x=jpeg(a);y=jpeg(b,stripes=fail=='hatch')
    return dict(surfaces=[[a],[b],[c]],frames=[(0,x),(1,y),(2,y)])


def plan(op,n=None):
    p=dict(op='palette_step',value=op,row={'paletteKey':KEY})
    if n is not None:p['paletteIntent']={'count':n}
    return [p]


class PaletteProof(unittest.TestCase):
    def test_invariants_not_rng_equality(self):
        n,a,b=run(1,A,A),run(2,A,B),run(3,C,D)
        v,np=P.verify(n,a,b,plan(P.GENERATE))
        self.assertGreater(np,0)
        s=v['surface']; self.assertEqual(P.claim_replay(b,s),s['claimSig'])
        self.assertEqual(P.claim_at(b['surfaces'][-1],s),s['claimStateSig'])
        self.assertNotEqual(P.state_at(b['surfaces'][-1],s),s['afterSig'])
        self.assertNotEqual(s['claimSig'],s['claimStateSig'])
        self.assertIsNone(P.claim_replay(n,s))
        for neg,right in ((n,run(3,C,B)),(n,run(3,C,D,'hatch')),(n,run(3,C,D,'text')),(run(1,A,B),b)):
            self.assertEqual(P.verify(neg,a,right,plan(P.GENERATE)),(None,0))
        resized,np=P.verify(n,run(2,B,C[:2]),run(3,D,A[:2]),plan(P.RESIZE,2),prior=v)
        self.assertGreater(np,0)
        self.assertEqual(resized['surface']['count'],2)
        self.assertFalse(resized['surface']['persistenceProved'])
        self.assertEqual(P.verify(n,run(2,B,C[:2]),run(3,D,A[:2],'count'),plan(P.RESIZE,2)),(None,0))

    def test_fixed_count_result_needs_every_native_hex(self):
        n,a,b=run(1,A,A),run(2,A,B),run(3,A,D)
        for result in (n,a,b):
            for group in result['surfaces']:
                sample=group[0]
                count=len(sample['entries'])
                sample['size']=dict(key=sample['key'],box=sample['box'],label='Observed swatch count',
                                    mode='observed-fixed-count',min=count,max=count,step=1,value=count)
        v,_=P.verify(n,a,b,plan(P.GENERATE))
        self.assertTrue(v['surface']['allNativeHexLabelsIndependentlyPainted'])
        self.assertEqual([w['hex'] for w in v['surface']['swatchWitnesses']],v['surface']['observedNativeColors'])
        hidden=jpeg(b['surfaces'][-1][0],hide_last=True)
        b['frames'][1:]=[(1,hidden),(2,hidden)]
        v,_=P.verify(n,a,b,plan(P.GENERATE))
        self.assertIsNotNone(v)
        self.assertNotIn('allNativeHexLabelsIndependentlyPainted',v['surface'])
        b['surfaces'][-1][0]['size']['box']=[111,222,333,444]
        self.assertEqual(P.verify(n,a,b,plan(P.GENERATE)),(None,0))
