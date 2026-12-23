"""Synthetic PIL-only regression tests: no real source, app, browser, or codec."""
import copy
import unittest
from PIL import Image, ImageDraw
from backend.cinema import comparison_lens as L


class Clip:
    def __init__(self,before,after,index):
        self.before=before;self.after=after;self.index=index;self.calls=[]

    def get(self,position):
        self.calls.append(position)
        return (self.before,self.index-5) if position==0 else (self.after,self.index)


def records(kind='native-text'):
    rows=[]
    for i,(value,out) in enumerate((('10','80 units'),('20','160 units'))):
        rows.append(dict(proved=True,id=i,hash='a'*64,file='take00.clip',sourceFrames=[i*6,i*6+5],
                        resultROI=[.57,.50,.32,.16],control=[.23,.20,.17,.09],resultKind=kind,
                        after=out,label='Apply amount',op='fill',value=value,
                        actions=[dict(op='fill',label='Amount',probe=value),dict(op='click',label='Apply amount',probe='')]))
    return rows


def frame(result,tone,width=1600,height=1000):
    im=Image.new("RGB",(width,height),(215,223,219))
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,width,75),fill=(127,151,139))
    for x in range(40,width-60,100):d.rectangle((x,35,x+45,45),fill=(15,28,19))
    d.rounded_rectangle((int(width*.15),int(height*.15),int(width*.32),int(height*.24)),radius=12,fill=(19,78,56))
    cx,cy,w,h=result
    x,y,r,b=(int((cx-w/2)*width),int((cy-h/2)*height),int((cx+w/2)*width),int((cy+h/2)*height))
    d.rectangle((x,y,r,b),fill=tone)
    d.rectangle((x+7,y+7,r-7,y+18),fill=(40,47,39))
    return im


class ComparisonTests(unittest.TestCase):
    def test_only_same_control_same_take_and_different_real_results(self):
        rows=records()
        self.assertEqual(L.select(rows)['rows'],[0,1])
        for changed in ('hash','control','resultROI','after','mediaSource','op','probe','overlap'):
            with self.subTest(changed=changed):
                r=copy.deepcopy(rows)
                if changed=='hash':r[1]['hash']='b'*64
                if changed=='control':r[1]['control']=[.76,.20,.17,.09]
                if changed=='resultROI':r[1]['resultROI']=[.92,.50,.05,.16]
                if changed=='after':r[1]['after']=r[0]['after']
                if changed=='mediaSource':r[1]['mediaSource']='operator_recording_matched_to_verified_step'
                if changed=='op':r[1]['actions'][-1]['op']='enter'
                if changed=='probe':r[1]['actions'][0]['probe']=r[0]['actions'][0]['probe']
                if changed=='overlap':r[1]['sourceFrames']=[4,9]
                self.assertIsNone(L.select(r))

    def test_calculator_pair_requires_one_example_change_and_the_same_result_slot(self):
        rows=records()
        for i,(r,n) in enumerate(zip(rows,('10','20'))):
            r.update(surface={'kind':'native-numeric-panel','key':'result','slot':1,'label':'Measured total',
                              'calculatorKey':'inputs','syntheticInputs':True,'afterSig':str(i)*64},
                     actions=[{'op':'fill','label':'Distance','probe':n,'setupOnly':True},
                              {'op':'fill','label':'Duration','probe':'6','setupOnly':True},
                              {'op':'numeric_panel','label':'Calculate','probe':('numeric:a','numeric:b')[i]}])
        plan=L.select(rows)
        self.assertTrue(plan['syntheticCalculationExamples'])
        self.assertEqual([s['value'] for s in plan['recordedSettingContext']],['10','20'])
        copied=copy.deepcopy(rows)
        copied[1]['actions'][1]['probe']='8'
        self.assertIsNone(L.select(copied))
        rows[1]['surface']['slot']=2
        self.assertIsNone(L.select(rows))

    def test_opening_uses_first_frame_and_safe_crop_of_actual_control(self):
        r=records()[0]
        cold=frame(r['resultROI'],(170,140,10))
        later=frame(r['resultROI'],(201,17,10))
        clip=Clip(cold,later,5)
        for u in (.0,.43,1.):
            visual,geo=L.opening_frame(clip,r,u,"Native product",[(41,68,87)])
            self.assertEqual((visual.size,visual.mode),((1920,1080),'RGB'))
            p=geo['layers'][0];self.assertEqual(p['sourceFrame'],0);self.assertIsNotNone(p['controlROI'])
            self.assertGreaterEqual(min(p['sourceCrop']),0);self.assertLessEqual(p['sourceCrop'][2],1600)
            self.assertLessEqual(p['sourceCrop'][3],1000);self.assertEqual(p['opacity'],1)
        self.assertEqual(clip.calls,[0,0,0])

    def test_both_landed_regions_are_uncovered_true_native_at_75_80_94(self):
        rows=records()
        colors=[(177,26,40),(27,43,212)]
        clips=[Clip(frame(r['resultROI'],(125,125,125)),frame(r['resultROI'],tone),5+i*6)
               for i,(r,tone) in enumerate(zip(rows,colors))]
        for u in (.75,.80,.94,1.):
            out,geo=L.comparison_frame(clips,rows,L.select(rows),u,"Amount study",[(213,225,211)])
            self.assertEqual(out.mode,'RGB');self.assertEqual(out.size,(1920,1080))
            self.assertTrue(geo['qualifiedForDecode'])
            layers=geo['layers'];self.assertEqual([x['sourceFrame'] for x in layers],[5,11])
            self.assertEqual([x['opacity'] for x in layers],[1,1])
            for layer,color in zip(layers,colors):
                x,y,w,h=layer['resultROI']
                self.assertEqual(out.getpixel((int(x+w/2),int(y+h/2))),color)
                l,t,r,b=layer['sourceCrop'];xx,yy,ww,hh=layer['targetRect']
                self.assertTrue(0<=l<r<=1600.001 and 0<=t<b<=1000.001)
                self.assertAlmostEqual((r-l)/(b-t),ww/hh,7)
                self.assertTrue(xx<=x and yy<=y and x+w<=xx+ww+.05 and y+h<=yy+hh+.05)
            self.assertLess(layers[0]['resultROI'][0]+layers[0]['resultROI'][2],layers[1]['resultROI'][0])

    def test_transition_maps_opacity_and_final_wide_graphical_results(self):
        rows=records('svg')
        for i,r in enumerate(rows):
            r["resultROI"]=[.5,.63,.94,.19]
            r["after"]="2 shape changes"
            r["surface"]={"kind":"svg","key":"plot","afterSig":str(i)*64}
        p=L.select(rows);self.assertIsNotNone(p)
        clips=[Clip(frame(r['resultROI'],(145,145,145)),frame(r['resultROI'],(150,20+i*101,20)),i*6+5) for i,r in enumerate(rows)]
        _,g0=L.comparison_frame(clips,rows,p,0,None,None);self.assertEqual(len(g0['layers']),1)
        _,g1=L.comparison_frame(clips,rows,p,.43,None,None);self.assertFalse(g1['qualifiedForDecode'])
        self.assertTrue(0<g1['layers'][1]['opacity']<1)
        _,g2=L.comparison_frame(clips,rows,p,.78,None,None);self.assertTrue(g2['qualifiedForDecode'])
        self.assertTrue(all(r['resultROI'][2]>500 for r in g2['layers']))

    def test_different_proven_text_and_color_use_same_non_marketing_mechanism(self):
        for kind,data in [('native-text',('Amber','Dove')),('canvas',('#17583a','#e78e36'))]:
            r=records(kind)
            for row,p in zip(r,data):
                row['actions'][0]['probe']=p
            self.assertIsNotNone(L.select(r))

    def test_bare_tall_region_and_edge_are_not_cropped(self):
        rows=records('canvas')
        for i,r in enumerate(rows):
            r["resultROI"]=[.18,.499,.30,.97]
            r["after"]="colour witness "+str(i)
        plan=L.select(rows);self.assertTrue(plan)
        clips=[Clip(frame(r['resultROI'],(145,145,145)),frame(r['resultROI'],(150,20+i*101,20)),i*6+5) for i,r in enumerate(rows)]
        _,last=L.comparison_frame(clips,rows,plan,.95,'Palette',None)
        self.assertTrue(last['qualifiedForDecode'])


    def test_filter_uses_exact_connected_originals_in_two_vertical_views(self):
        rows=records('native-collection-filter')
        for i,r in enumerate(rows):
            r['op']='filter_step'
            label='Filter by category'
            selected=('filter:first','filter:contrast')[i]
            r['actions']=[dict(op='filter_step',label=label,probe=selected)]
            r['resultROI']=[.50,.47,.52,.20]
            r['surface']=dict(kind='native-collection-filter',key='demo',collectionKey='table',fieldKey='filter',
                              baselineSig='a'*64,beforeSig=('a'*64 if not i else 'b'*64),
                              afterSig=('b'*64 if not i else 'c'*64),probe=selected,
                              retainedRowROIs=[[.50,.46,.43,.025],[.50,.51,.43,.025]])
        plan=L.select(rows)
        self.assertEqual(plan['kind'],'native-filtered-collection')
        for role in ('baselineSig','collectionKey','fieldKey','beforeSig'):
            wrong=copy.deepcopy(rows);wrong[1]['surface'][role]='d'*64
            self.assertIsNone(L.select(wrong))
        clips=[Clip(frame(r['resultROI'],(125,140,135)),frame(r['resultROI'],(150,20+i*100,20)),i*6+5) for i,r in enumerate(rows)]
        for u in (.8,.94):
            _,m=L.comparison_frame(clips,rows,plan,u,'Catalog',None)
            self.assertTrue(m['qualifiedForDecode'])
            a,b=m['layers']
            self.assertLessEqual(a['targetRect'][1]+a['targetRect'][3],b['targetRect'][1])
            for row,layer in zip(rows,(a,b)):
                self.assertEqual(row['sourceFrames'][1],layer['sourceFrame'])
                self.assertTrue(layer['controlROI'])
                for roi in row['surface']['retainedRowROIs']:
                    shown=L._map(L._bbox_px(L._roi(roi),(1600,1000)),layer['sourceCrop'],layer['targetRect'])
                    self.assertIsNotNone(shown)

if __name__=='__main__':
    unittest.main()
