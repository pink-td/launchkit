from copy import deepcopy
import unittest
from PIL import Image, ImageChops, ImageDraw

from backend.cinema import complete_workflow_lens as lens
from backend.cinema.comparison_lens import NATIVE, _view


class Clip:
    def __init__(self,row):
        self.row=dict(row)
        plain=Image.new('RGB',(320,200),(245,233,205))
        self.after=plain.copy()
        ImageDraw.Draw(self.after).rectangle((286,85,319,112),fill=(49,81,92))
        self.before=plain

    def get(self,u):
        return (self.before,2) if u==0 else (self.after,7)


class Outcome(unittest.TestCase):
    def test_full_paired_result_keeps_every_native_glyph_without_widening_other_types(self):
        from tools.native_paired_table_compare import DIGESTS,KIND,ROLES,SCOPE,VALUES
        roles=ROLES["field-arrow"]
        evidence=[dict(role=k,roi=[.2+i*.12,.4,.04,.02]) for i,k in enumerate(roles)]
        final=[dict(**q,literalText=q["role"] in VALUES,value=VALUES.get(q["role"],"")) for q in evidence]
        proof=dict(kind=KIND,scope=SCOPE,mode="field-arrow",nativeExactDelta=True,negativeNoCommit=True,
                   independentReplays=2,syntheticInputDigests=list(DIGESTS),witnesses=evidence)
        row=dict(resultKind=KIND,surface=proof,singleNativeWitnesses=final)
        self.assertEqual(len(lens._witnesses(row)),len(roles))
        for wrong in (row|{"resultKind":"native-field"}, row|{"singleNativeWitnesses":final[:-1]},
                      row|{"singleNativeWitnesses":[dict(final[0],value="not the original value"),*final[1:]]}):
            with self.assertRaises(ValueError):lens._witnesses(wrong)

    def test_wide_paired_camera_keeps_the_real_narrow_direction_mark_readable(self):
        row={"resultKind":"native-paired-table-compare"}
        boxes=[(.19,.805,.0458,.015),(.362,.806,.0202,.013),(.407,.805,.0549,.015),
               (.44,.805,.0046,.015),(.474,.805,.0549,.015)]
        witnesses=[("fixture"+str(i),b,True,"test") for i,b in enumerate(boxes)]
        result=(.334,.805,.335,.016)
        chosen=lens._ending_placement((1600,1000),result,result,row,witnesses)
        self.assertIsNotNone(chosen)
        for b in boxes:
            m=lens._strictly_mapped(lens._bbox_px(b,(1600,1000)),*chosen)
            self.assertGreaterEqual(m[2],24)
            self.assertGreaterEqual(m[3],14)
        boxes[3]=(.44,.805,.003,.015)
        impossible=[("fixture"+str(i),b,True,"test") for i,b in enumerate(boxes)]
        self.assertIsNone(lens._ending_placement((1600,1000),result,result,row,impossible))

    def test_record_reveal_uses_the_original_visible_result_not_a_later_frame_or_overlay(self):
        row=dict(proved=True,mediaSource="native_capture",file="take.clip",hash="e"*64,
                 sourceFrames=[2,7],resultROI=[.23,.40,.30,.15],resultKind="native-persisted-record",
                 surface=dict(kind="native-persisted-record",scope="same-local-owner-record-reopened/v1",
                              persistedAfterIndependentReopens=True))
        class Sequence(Clip):
            def __init__(self,row):
                super().__init__(row)
                self.after=self.before.copy()
                pen=ImageDraw.Draw(self.after)
                for i in range(30,116,5):
                    pen.rectangle((i,69,i+2,88),fill=(25,48,75))
            def get(self,u):
                if u==0:return self.before,2
                if u<.5:return self.before,4
                return self.after,(7 if u==1 else 6)
        clip=Sequence(row)
        plan=lens.select(row,clip)
        self.assertIsNotNone(plan)
        self.assertIn("recordRevealCrop",plan)
        for position in (.53,1.):
            after,_=lens.record_reveal(clip,row,plan,position,verify=True)
            x,y,w,h=plan["rect"]
            expected=_view(clip.after,plan["recordRevealCrop"],plan["rect"])
            self.assertIsNone(ImageChops.difference(after.crop((x,y,x+w,y+h)),expected).getbbox())
        with self.assertRaisesRegex(ValueError,"earlier"):
            lens.record_reveal(clip,row,plan,.43,verify=True)
        with self.assertRaises(ValueError):
            lens.record_reveal(Sequence(dict(row,hash="0"*64)),row,plan,.53,verify=True)

    def test_svg_reveal_shows_both_original_witnesses_at_the_actual_beat(self):
        label=[.29,.46,.16,.11];stroke=[.68,.49,.40,.10]
        r=dict(proved=True,mediaSource="native_capture",file="take.clip",hash="6"*64,sourceFrames=[2,7],
            resultROI=list(lens._union_roi(label,stroke)),resultKind="native-svg-series",
            identityVerified=True,verifiedIdentityROI=list(lens._union_roi(label,stroke)),
            singleNativeWitnesses=[dict(role="svg-series-name",roi=label,literalText=False,value=""),
                                   dict(role="svg-series-painted-trace",roi=stroke,literalText=False,value="")],
            surface=dict(kind="native-svg-series",scope="native-named-svg-series-append/v1",nativePaintedSeries=True,
                         hoverUnchanged=True,persistenceProved=False,independentReplays=2,labelROI=label,strokeROI=stroke))
        class Series(Clip):
            def __init__(self,row):
                super().__init__(row); self.after=self.before.copy()
                draw=ImageDraw.Draw(self.after)
                for x in range(73,114,4):draw.rectangle((x,87,x+2,99),fill=(37,56,77))
                self.incomplete=self.after.copy()
                draw.line([(156,99),(277,99)],fill=(41,123,140),width=3)
            def get(self,u):
                return (self.before,2) if u==0 else (self.incomplete,4) if u<.5 else (self.after,7 if u==1 else 6)
        clip=Series(r); plan=lens.select(r,clip)
        self.assertTrue(lens.native_result_reveal(r))
        self.assertIsNotNone(plan)
        self.assertTrue(plan.get("recordRevealCrop"))
        actual,_=lens.record_reveal(clip,r,plan,.65,verify=True)
        x,y,w,h=plan["rect"]
        self.assertIsNone(ImageChops.difference(actual.crop((x,y,x+w,y+h)),_view(clip.after,plan["recordRevealCrop"],plan["rect"])).getbbox())
        with self.assertRaises(ValueError):lens.record_reveal(clip,r,plan,.4,verify=True)
        missing=deepcopy(r);missing["singleNativeWitnesses"].pop()
        self.assertFalse(lens.native_result_reveal(missing))

    def test_terminal_result_preserved_at_real_edge_and_rejects_other_hash(self):
        row=dict(proved=True,mediaSource=next(iter(NATIVE)),file='take.clip',hash='a'*64,
                 sourceFrames=[2,7],resultROI=[.95,.5,.1,.14])
        clip=Clip(row)
        plan=lens.select(row,clip)
        self.assertIsNotNone(plan)
        a,record=lens.frame(clip,row,plan,0)
        b,last=lens.frame(clip,row,plan,1)
        self.assertIsNone(ImageChops.difference(a,b).getbbox())
        self.assertEqual(record,last)
        layer,=record['layers']
        self.assertEqual(layer['sourceSha256'],row['hash'])
        self.assertEqual(layer['sourceFrame'],7)
        self.assertEqual(record['holdSec'],3.3)
        x,y,w,h=layer['targetRect']
        self.assertIsNone(ImageChops.difference(a.crop((x,y,x+w,y+h)),
                          _view(clip.after,plan['crop'],plan['rect'])).getbbox())
        rx,ry,rw,rh=layer['resultROI']
        self.assertGreater(min(rw,rh),25)
        self.assertLessEqual(rx+rw,x+w)
        other=Clip(dict(row,hash='b'*64))
        self.assertIsNone(lens.select(row,other))
        with self.assertRaises(ValueError):lens.frame(other,row,plan,.5)

    def test_opening_uses_only_pre_action_clip_endpoint(self):
        row=dict(proved=True,mediaSource=next(iter(NATIVE)),file='take.clip',hash='c'*64,
                 sourceFrames=[2,7],resultROI=[.95,.5,.1,.14],controlROI=[.15,.3,.12,.12])
        clip=Clip(row)
        for y in (34,50,66,82):
            ImageDraw.Draw(clip.before).rectangle((21,y,142,y+3),fill=(42,62,76))
        plan=lens.select(row,clip)
        for progress in (0.,.2,1.):
            out,record=lens.opening(clip,row,plan,progress,product='Unrendered opening name')
            layer,=record['layers']
            x,y,w,h=layer['targetRect']
            self.assertEqual(record['sourceFrame'],2)
            self.assertEqual(record['sourceRole'],'original-pre-action')
            self.assertFalse(record['qualifiedForDecode'])
            self.assertIsNotNone(record['nativeContextROI'])
            self.assertEqual(record['sourceNativeContextROI'],layer['sourceNativeContextROI'])
            self.assertIsNone(layer['sourceResultROI'])
            self.assertIsNone(ImageChops.difference(out.crop((x,y,x+w,y+h)),
                _view(clip.before,layer['sourceCrop'],layer['targetRect'])).getbbox())
        still,record=lens.opening(clip,row,plan,0)
        self.assertEqual(record['layers'][0]['sourceCrop'],[0.,0.,320.,200.])
        self.assertIsNone(ImageChops.difference(still,lens.opening(clip,row,plan,0,product='Distinct')[0]).getbbox())
        with self.assertRaises(ValueError):
            lens.opening(Clip(dict(row,hash='d'*64)),row,plan,0)
        with self.assertRaises(ValueError):
            lens.opening(clip,dict(row,controlROI=[.5,.5,.1,.1]),plan,0)
        self.assertEqual(lens.signoff(plan,0,'Studio')[1]['layers'],[])
        self.assertIsNone(lens.signoff(plan,0,'https://external.invalid'))

    def test_fractional_camera_edge_context_stays_inside_native_crop(self):
        from backend.cinema.comparison_lens import _bbox_px
        image=Image.new('RGB',(1600,1000),(18,17,15))
        for x in range(22,255,13):
            ImageDraw.Draw(image).rectangle((x,280,x+7,650),fill=(229,221,212))
        crop=(11.148345724172486,6.842570232122966,1600.,1000.)
        target=(166,44,1587,992)
        native,screen=lens._context(image,crop,target,None)
        self.assertIsNotNone(screen)
        l,t,r,b=_bbox_px(native,image.size)
        self.assertGreater(l,crop[0]+.1)
        self.assertGreater(t,crop[1])
        self.assertLess(r,crop[2])
        self.assertLess(b,crop[3])
        self.assertGreater(screen[2],24)

    def test_scope_bound_terminal_witnesses_are_mapped_and_cannot_be_dropped(self):
        first=[.70,.43,.13,.08];second=[.72,.58,.12,.07]
        row=dict(proved=True,mediaSource=next(iter(NATIVE)),file='take.clip',hash='a'*64,
                 sourceFrames=[2,7],resultROI=[.95,.5,.1,.14],identityVerified=True,
                 verifiedIdentityROI=lens._union_roi(first,second),
                 singleNativeWitnesses=[dict(role='source-label',roi=first,literalText=True,value='Words'),
                                        dict(role='second-glyph',roi=second,literalText=True,value='47')])
        clip=Clip(deepcopy(row))
        p=lens.select(row,clip)
        self.assertIsNotNone(p)
        _,result=lens.frame(clip,row,p,1)
        self.assertEqual(set(result['witnessLayers']),{'source-label','second-glyph'})
        for fact in row['singleNativeWitnesses']:
            m=result['witnessLayers'][fact['role']]
            self.assertEqual((m['sourceFrame'],m['opacity'],m['sourceResultROI'],m['value']),
                             (7,1.,fact['roi'],fact['value']))
        with self.assertRaises(ValueError):
            lens.frame(clip,row,dict(p,identityROI=None),1)
        changed=deepcopy(row)
        changed['singleNativeWitnesses'][0]['value']='Fake'
        self.assertIsNone(lens.select(changed,clip))
        changed=deepcopy(row)
        changed['verifiedIdentityROI']=first
        self.assertIsNone(lens.select(changed,Clip(deepcopy(changed))))

    def test_opposite_editor_controls_do_not_crop_the_original_two_heading_lines(self):
        from backend.cinema.comparison_lens import _bbox_px
        from backend.cinema.frame_check import capture_reference
        kind="native-rich-heading-preview"
        result=[.239,.44,.341,.115];fmt=[.33,.56,.505,.06]
        control=[.961,.905,.062,.04]
        row=dict(proved=True,mediaSource=next(iter(NATIVE)),file="take.clip",hash="a"*64,
            sourceFrames=[2,7],resultKind=kind,resultROI=result,controlROI=control,identityVerified=True,
            verifiedIdentityROI=fmt,singleNativeWitnesses=[dict(role="native-preserved-heading-format",
                roi=fmt,literalText=False,value="")],
            surface=dict(kind=kind,contextROI=fmt,editingActivationVerified=True,originalStructureKept=True,
                         viewerModeConfirmed=True),
            actions=[dict(op="click",nativeControlROI=[.969,.96,.046,.04],setupOnly=True),
                      dict(op="fill",nativeControlROI=[.31,.44,.48,.115],setupOnly=True),
                      dict(op="rich_heading_preview",nativeControlROI=control,setupOnly=False)])
        clip=Clip(deepcopy(row))
        ImageDraw.Draw(clip.before).rectangle((24,79,102,96),fill=(245,110,98))
        ImageDraw.Draw(clip.after).rectangle((25,80,126,96),fill=(25,51,72))
        plan=lens.select(row,clip)
        self.assertIsNotNone(plan)
        subject,scene=lens.rich_heading_bounds(row)
        self.assertGreater(scene[0]+scene[2]/2,.99)
        self.assertLess(subject[0]-subject[2]/2,.09)
        for pos in (0.,.5,1.):
            image,view=lens.scoped_action(clip,row,plan,pos,pos)
            l,t,r,b=_bbox_px(subject,clip.before.size);x,y,w,h=view
            self.assertTrue(x<=l<r<x+w and y<t<b<y+h)
            self.assertGreater(min((r-l)*1920/w,(b-t)*1080/h),110)  # Small 320px synthetic source.
            self.assertEqual(image.size,(1920,1080))
        altered=deepcopy(row);altered["actions"][0]["nativeControlROI"]=[.9,.8,.045,.040]
        with self.assertRaises(ValueError):lens.scoped_action(clip,altered,plan,.5,.5)
        with self.assertRaisesRegex(ValueError,"protected heading area"):
            capture_reference(None,clip,(1.,(25.,0.,295.,200.)),
                dict(row,resultROI=[.105,.50,.06,.18]),34,1,require_intact=True)

    def test_director_signoff_keeps_native_terminal_and_all_witnesses(self):
        from backend.cinema.native_lens import Director
        witness=[.76,.46,.12,.08]
        row=dict(proved=True,mediaSource=next(iter(NATIVE)),file='take.clip',hash='a'*64,
                 sourceFrames=[2,7],resultROI=[.95,.5,.1,.14],identityVerified=True,
                 verifiedIdentityROI=witness,
                 singleNativeWitnesses=[dict(role='source-label',roi=witness,literalText=True,value='Words')])
        clip=Clip(deepcopy(row))
        d=Director.__new__(Director)
        d.readout_design=d.palette_design=d.state_matte=None
        d.rows=[row];d.clips=[clip];d.product='Studio'
        d.single_ending=lens.select(row,clip)
        self.assertIsNotNone(d.single_ending)
        segment=dict(role='end',row=0,frames=150,nativeHoldFrames=109)
        first=d.frame(segment,108)
        expected=d.map_overlay
        for k in (109,125,149):
            final=d.frame(segment,k)
            self.assertEqual(d.map_overlay,expected)
            self.assertEqual(d.map_overlay['kind'],lens.KIND)
            self.assertTrue(d.map_overlay['qualifiedForDecode'])
            self.assertEqual(d.map_overlay['witnessLayers']['source-label']['sourceFrame'],7)
            x,y,w,h=d.map_overlay['layers'][0]['targetRect']
            diff=ImageChops.difference(first,final)
            self.assertIsNone(diff.crop((x,y,x+w,y+h)).getbbox())
            if k==149:
                self.assertIsNotNone(diff.getbbox())
                self.assertGreaterEqual(diff.getbbox()[1],y+h)

class EntranceCamera(unittest.TestCase):
    def test_wider_start_eases_to_the_original_bound_close_without_losing_pixels(self):
        source=[.76,.46,.12,.08]
        row=dict(proved=True,mediaSource=next(iter(NATIVE)),file='take.clip',hash='a'*64,
                 sourceFrames=[2,7],resultROI=[.95,.5,.1,.14],identityVerified=True,
                 verifiedIdentityROI=source,resultIsLiteralText=True,
                 singleNativeWitnesses=[dict(role='source-label',roi=source,literalText=True,value='47')])
        clip=Clip(deepcopy(row))
        font=lens._font(15)
        for native in (clip.before,clip.after):
            d=ImageDraw.Draw(native)
            d.text((231,82),'47',font=font,fill=(28,54,59))
            d.rectangle((175,56,197,76),fill=(131,105,76))
        plan=lens.select(row,clip)
        self.assertIsNotNone(plan)
        self.assertIn('entranceCrop',plan)
        positions=(0.,.13,.31,lens.ENTRANCE_SETTLE,.57,1.)
        widths=[]
        prior=None
        for progress in positions:
            image,record=lens.frame(clip,row,plan,progress,signoff_alpha=0)
            layer,=record['layers']
            witness=record['witnessLayers']['source-label']
            self.assertTrue(record['qualifiedForDecode'])
            self.assertEqual(layer['sourceFrame'],7)
            self.assertEqual((witness['sourceSha256'],witness['sourceFrame']),(row['hash'],7))
            self.assertEqual(witness['value'],'47')
            self.assertGreaterEqual(witness['resultROI'][3],24)
            crop=layer['sourceCrop'];widths.append(crop[2]-crop[0])
            self.assertLessEqual(crop[2],clip.after.width)
            self.assertLessEqual(crop[3],clip.after.height)
            x,y,w,h=layer['targetRect']
            self.assertIsNone(ImageChops.difference(image.crop((x,y,x+w,y+h)),
                                 _view(clip.after,crop,layer['targetRect'])).getbbox())
            if progress>=lens.ENTRANCE_SETTLE:
                self.assertEqual(crop,list(plan['crop']))
            if prior:
                self.assertLessEqual(widths[-1],prior+1e-9)
            prior=widths[-1]
        self.assertGreater(widths[0],widths[1])
        self.assertGreater(widths[1],widths[2])
        self.assertGreater(widths[0]/widths[-1],1.1)
        with self.assertRaisesRegex(ValueError,'entrance crop'):
            lens.frame(clip,row,dict(plan,entranceCrop=(0.,0.,10.,20.)),.13)

    def test_marginal_numeric_witness_keeps_old_static_mapping(self):
        native=[.76,.47,.026,.024]
        row=dict(proved=True,mediaSource=next(iter(NATIVE)),file='take.clip',hash='c'*64,
                 sourceFrames=[2,7],resultROI=[.95,.5,.1,.14],identityVerified=True,
                 verifiedIdentityROI=native,resultIsLiteralText=True,
                 singleNativeWitnesses=[dict(role='tiny-number',roi=native,literalText=True,value='1')])
        clip=Clip(deepcopy(row))
        p=lens.select(row,clip)
        self.assertIsNotNone(p)
        self.assertNotIn('entranceCrop',p)
        a,earlier=lens.frame(clip,row,p,.13)
        b,last=lens.frame(clip,row,p,1)
        self.assertEqual(earlier,last)
        self.assertIsNone(ImageChops.difference(a,b).getbbox())

    def test_comparison_keeps_its_previous_two_exact_maps(self):
        kind='native-table-sort'
        row=dict(proved=True,mediaSource=next(iter(NATIVE)),file='native-sort.clip',hash='b'*64,
                 sourceFrames=[2,7],resultROI=[.53,.52,.55,.54],resultIsLiteralText=False,
                 resultKind=kind,surface={'kind':kind})
        clip=Clip(deepcopy(row))
        for ix in range(5):
            start=64+ix*20
            ImageDraw.Draw(clip.after).rectangle((124,start,222,start+8),fill=(44,64+ix*20,107))
            ImageDraw.Draw(clip.before).rectangle((124,start,181,start+8),fill=(112,67+ix*20,32))
        plan=lens.select(row,clip)
        self.assertIsNotNone(plan)
        self.assertIn('originalContrast',plan)
        self.assertIsNotNone(plan.get('entranceCrop'))
        _,early=lens.frame(clip,row,plan,.13)
        self.assertNotIn('originalContrastBefore',early)
        self.assertNotEqual(early['layers'][0]['sourceCrop'],list(plan['crop']))
        pair=plan['originalContrast']
        for u in (.59,.75,1.):
            _,later=lens.frame(clip,row,plan,u)
            first,after=later['originalContrastBefore'],later['layers'][0]
            self.assertEqual((first['sourceFrame'],after['sourceFrame']),(2,7))
            self.assertEqual((first['sourceCrop'],first['targetRect']),
                             (list(pair[0][0]),list(pair[0][1])))
            self.assertEqual((after['sourceCrop'],after['targetRect']),
                             (list(pair[1][0]),list(pair[1][1])))



class NoteSidebarCamera(unittest.TestCase):
    def fixture(self):
        import hashlib
        sec=[0,.3,.67,1.04,1.30,1.50,1.75,1.99,2.17,2.51,2.67,2.76,2.94,3.21]
        source={i:(str(i)*90).encode() for i in range(len(sec))}
        hashes={k:dict(index=i,sec=sec[i],sha256=hashlib.sha256(source[i]).hexdigest())
                for k,i in (("beforeSave",4),("saved",6),("reopened",9))}
        clip=dict(seconds=sec,times=[v/sec[-1] for v in sec],
                  frameSources=["cdp" if i in (1,3,5,7,8,10,11) else "screenshot" for i in range(len(sec))])
        a=[dict(op=op,setupOnly=i<3,atSec=t,nativeControlROI=b) for i,(op,t,b) in enumerate((
            ("fill",.2,[.51,.18,.44,.05]),("fill",.91,[.58,.43,.48,.48]),
            ("local_note_sidebar_create",1.42,[.57,.94,.55,.045]),
            ("local_note_sidebar_readback",2.59,[.09,.26,.16,.08])))]
        step=dict(resultKind="native-note-sidebar",beginFrameIndex=0,resultFrameIndex=13,firstResultSec=sec[12],
                  actions=a,proof=dict(independentReplays=2,separateReopenWitnesses=2,
                      negativeHoverFocusDidNotProduceResult=True,separateLiveReplayMatchedContinuousTake=True),
                  nativeSaveReadback=dict(reopenAtSec=1.91,sameEntry=True,sameBrowserContext=True,cameraFrames=hashes))
        return step,clip,source

    def test_exact_and_older_or_misplaced_sources(self):
        step,c,source=self.fixture()
        read=lambda i:source[i]
        got=lens.sidebar_capture_points(step,c,read)
        self.assertEqual(got["indices"],[4,6,9,12])
        # The production campaign ROI validator takes JSON-list-shaped regions.
        from backend.product_campaign import safe_roi
        self.assertTrue(all(safe_roi(region) for region in got["controls"]))
        for invalid in (
            lambda x:x["nativeSaveReadback"].pop("cameraFrames"),
            lambda x:x["nativeSaveReadback"]["cameraFrames"]["saved"].update(index=8),
            lambda x:x["nativeSaveReadback"]["cameraFrames"]["reopened"].update(sec=2.55),
            lambda x:x["proof"].update(separateReopenWitnesses=1),
            lambda x:x["nativeSaveReadback"].update(reopenAtSec=1.66),
            lambda x:x["actions"][3].update(op="click"),
        ):
            s=deepcopy(step);invalid(s)
            self.assertIsNone(lens.sidebar_capture_points(s,c,read))
        self.assertIsNone(lens.sidebar_capture_points(step,c,lambda i:source[0] if i==9 else source[i]))

    def test_clock_cuts_only_between_bound_bookmarks_and_keeps_operations(self):
        import bisect
        from backend.cinema import action_clock as clock
        step,c,source=self.fixture()
        q=lens.sidebar_capture_points(step,c,source.__getitem__)
        row=dict(noteSidebarCamera=q,sourceClock=dict(act=.80,settle=.91,recordedSeconds=3.21))
        mark=clock.markers(row,dict(frames=357,start=1.1,visibleStoryPacing="native-note-sidebar-readback"),100)
        chosen=[bisect.bisect_right(c["times"],clock.position(mark,k)+1e-8)-1 for k in range(357)]
        self.assertEqual(chosen,sorted(chosen))
        self.assertEqual([chosen[k] for k in mark["sidebarProofFrames"].values()],q["indices"])
        self.assertEqual(chosen[197:199],[6,9])
        self.assertNotIn(7,chosen);self.assertNotIn(8,chosen)
        self.assertIn(5,chosen);self.assertIn(11,chosen)
        self.assertAlmostEqual(clock.position(mark,151),q["actionPositions"][2])
        self.assertAlmostEqual(clock.position(mark,278),q["actionPositions"][3])
        self.assertGreaterEqual(chosen.count(6),30)
        self.assertGreaterEqual(chosen.count(9),60)
        old=clock.markers(dict(sourceClock=row["sourceClock"]),dict(frames=230,start=1.1,
            visibleStoryPacing="single-complete-native-workflow"),100)
        self.assertNotIn("sidebarKnots",old)

    def test_editor_uses_new_clock_only_for_proved_silent_camera(self):
        from backend.cinema.reel_render import _native_decode_windows,edit
        step,c,src=self.fixture()
        q=lens.sidebar_capture_points(step,c,src.__getitem__)
        j=dict(nativeProduction=True,completeWorkflow=True,request={"repo":"fixtures/notes"},
               finalPlan={"bpm":100})
        r=dict(op="local_note_sidebar_readback",resultKind="native-note-sidebar",purpose="Original note",
               noteSidebarCamera=q,sourceClock=dict(act=.80,settle=.91,recordedSeconds=3.21),
               actions=step["actions"],surface={"kind":"native-note-sidebar"})
        seq=edit(j,{},[r],video_only=True)[0]
        self.assertEqual([s["frames"] for s in seq],[33,357,61])
        self.assertIn("sidebarKnots",seq[1]["actionClock"])
        from backend.cinema.action_clock import position
        from bisect import bisect_right
        mark=seq[1]["actionClock"]
        windows=_native_decode_windows(seq[1])
        self.assertEqual(windows,(335,352))
        self.assertTrue(all(bisect_right(c["times"],position(mark,k)+1e-8)-1>=q["indices"][3] for k in windows))
        self.assertTrue(all(k not in mark["sidebarProofFrames"].values() for k in windows))
        with self.assertRaises(ValueError):
            _native_decode_windows(dict(seq[1],frames=352))
        legacy=edit(j,{},[dict(r,noteSidebarCamera=None)],video_only=True)[0]
        self.assertNotIn("sidebarKnots",legacy[1]["actionClock"])
        self.assertEqual(_native_decode_windows(legacy[1]),tuple(round(legacy[1]["frames"]*f) for f in (.78,.94)))
        other=edit(j,{},[r],video_only=False)[0]
        self.assertNotIn("sidebarKnots",other[1]["actionClock"])

    def test_camera_uses_one_intact_source_not_pasted_notice(self):
        from PIL import Image
        step,c,source=self.fixture()
        q=lens.sidebar_capture_points(step,c,source.__getitem__)
        row=dict(proved=True,mediaSource="native_capture",file="take00.clip",hash="c"*64,
                 sourceFrames=[0,13],resultROI=[.4,.31,.45,.02],noteSidebarCamera=q,actions=step["actions"])
        class Native:
            def __init__(self):
                self.row=row
                self.saved=Image.new("RGB",(1600,1000),"#304050")
                ImageDraw.Draw(self.saved).rectangle((50,880,1560,980),fill="#4caafa")
            def get(self,u):return self.saved,6
        clip=Native();scene=dict(sourceSize=clip.saved.size,openingPalette=((22,31,44),(12,14,17),(30,40,50)))
        photo,_=lens.sidebar_action(clip,row,scene,q["positions"][1],expected=6)
        crop,rect=lens._opening_placement(clip.saved.size,None,0)
        x,y,w,h=rect
        self.assertIsNone(ImageChops.difference(photo.crop((x,y,x+w,y+h)),_view(clip.saved,crop,rect)).getbbox())
        with self.assertRaises(ValueError):
            lens.sidebar_action(clip,row,scene,q["positions"][1],expected=9)
