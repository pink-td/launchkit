import unittest
from types import SimpleNamespace
from tools.native_gradient_position_action import _fragment,_sample,target,declared_archive_icon,_icon_request
from tools.native_gradient_position_proof import observation


class NativeGradientActionTest(unittest.TestCase):
    def setUp(self):
        self.css='linear-gradient(90deg, #000000 0%, #a0a0a0 28%, #ffffff 100%)'
        self.state=observation(self.css,self.css,'28%')

    def test_dynamic_target_and_exact_fragment(self):
        self.assertEqual(target(self.state),36)
        self.assertTrue(_fragment('https://preview.invalid/index.html#0:000000-28:A0A0A0-100:FFFFFF',self.state))
        for fragment in ('#0:000000-29:A0A0A0-100:FFFFFF','#0:000000-28:a0a0a0-100:fffffe','#key=value'):
            self.assertFalse(_fragment('https://preview.invalid/index.html'+fragment,self.state))

    def test_matching_decorations_only(self):
        raw={'label':'Color stop position in percent','p':'28%','box':[0,0,100,30],
             'authored':self.css,'cssBox':[5,55,400,140],
             'paint':[{'c':self.css,'b':[5,5,180,20]},{'c':self.css,'b':[5,10,120,20]}]}
        url='https://preview.invalid/index.html'
        self.assertEqual(_sample(raw,url)['state'],self.state)
        raw['paint'][1]['c']=self.css.replace('28%','31%')
        self.assertIsNone(_sample(raw,url))

    def test_icon_exact_source_type_path_and_method(self):
        png=bytes.fromhex("89504e470d0a1a0a0000000d49484452")+bytes(17)
        source=b'<link rel="shortcut icon" type="image/x-icon" href="a.ico"><link rel="icon" type="image/png" href="assets/a.png">'
        snap=SimpleNamespace(content_type=lambda p,_: 'text/html' if p.endswith('html') else 'image/png',
                             raw=lambda p: source if p.endswith('html') else png,
                             read=lambda p,_: png,
                             route_asset=lambda _,p:p if p=='assets/a.png' else None)
        url=declared_archive_icon(snap,'index.html')
        self.assertEqual(url,'https://preview.invalid/assets/a.png')
        req=SimpleNamespace(url=url,method='GET',resource_type='other',is_navigation_request=lambda:False)
        self.assertTrue(_icon_request(req,url))
        for kind in ('fetch','xhr','document','image'):
            req.resource_type=kind
            self.assertFalse(_icon_request(req,url))
        req.resource_type='other'
        req.url=url+'?different'
        self.assertFalse(_icon_request(req,url))
        source=source.replace(b'assets/a.png', b'https://example.org/assets/a.png')
        self.assertIsNone(declared_archive_icon(snap,'index.html'))

    def test_complete_story_allows_fill_and_enter_on_same_bound_position(self):
        from copy import deepcopy
        from tests.test_single_outcome_story import example
        from tools.single_outcome_story import qualify
        from tools.native_gradient_position_action import KIND,SCOPE,OP,PROBE
        step, clip=example()
        step.update(resultKind=KIND,visibleResult='36%',resultIsLiteralText=False)
        step['surface'].update(kind=KIND, scope=SCOPE, literalText=False, sameDocument=True,
                               hoverStayedOriginal=True, independentPositiveReplays=2,
                               probe=PROBE,value='36%',paintROI=[.5,.18,.25,.05])
        a,b,c=step['actions']
        a.update(op='click',probe='')
        b.update(probe='',nativeControlROI=list(step['control']))
        c.update(op=OP,probe=PROBE)
        story=qualify(step,clip)
        self.assertEqual(story['viewKind'],'original-gradient-position-and-css')
        for kind in ('wrong_commit','missing_reload_negative','overlapping_regions'):
            bad=deepcopy(step)
            if kind=='wrong_commit':bad['actions'][-1]['op']='click'
            elif kind=='missing_reload_negative':bad['surface']['hoverStayedOriginal']=False
            else:bad['surface']['paintROI']=bad['resultROI']
            self.assertIsNone(qualify(bad,clip))

    def test_color_band_decode_rejects_flat_reversed_or_discolored(self):
        from PIL import Image
        from backend.cinema.frame_check import compare_painted_gradient
        src=Image.new('RGB',(320,36))
        src.putdata([(x//2,30+x//3,210-x//2) for y in range(36) for x in range(320)])
        mild=src.point(lambda x:min(x+3,255))
        self.assertEqual(compare_painted_gradient(src,mild)['verifiedGradientBands'],8)
        for bad in (Image.new('RGB',src.size,(70,80,100)),src.transpose(Image.Transpose.FLIP_LEFT_RIGHT),
                    src.point(lambda x:min(x+25,255))):
            self.assertRaises(ValueError,compare_painted_gradient,src,bad)
