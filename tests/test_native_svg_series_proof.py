"""Synthetic independent SVG replay observations and image evidence."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import unittest

from PIL import Image,ImageDraw,ImageFilter,ImageFont
from tools import native_svg_series_proof as V


OWNER,SVG,BUTTON="0/1","0/1/0","0/2/1"
RGB=(24,83,179)

def track(i, horizontal=False):
    label=f"Signal {i+1}"
    y=140+70*i
    pts=[[370+j*38,y+(0 if horizontal else [0,-8,15,0,-14,11,6,-5,0][j])] for j in range(9)]
    xx,yy=zip(*pts)
    bb=[min(xx),min(yy),max(xx)-min(xx),max(yy)-min(yy)]
    return dict(key=f"0/1/0/{i}",labelHash=sha256(label.encode()).hexdigest(),labelBox=[254,y-10,84,24],
                strokeBox=bb,strokeGeometry="path:"+str(pts),strokeColor=list(RGB),strokeWidth=3.,points=pts,siblingStrokes=[])

def frame(rows, fake=None):
    im=Image.new("RGB",(1600,1000),(244,245,241))
    dr=ImageDraw.Draw(im)
    for i,row in enumerate(rows):
        x,y,w,h=row["labelBox"]
        if i<2 or fake!="missing-title":
            dr.text((x+1,y+1),f"Signal {i+1}",fill=(20,30,34),font=ImageFont.load_default(size=17))
        if i<2 or fake not in ("no-stroke","blur","carpet"):
            dr.line([tuple(p) for p in row["points"]],fill=RGB,width=3)
        elif fake=="blur":
            layer=im.copy()
            ImageDraw.Draw(layer).line([tuple(p) for p in row["points"]],fill=RGB,width=3)
            blur=layer.filter(ImageFilter.GaussianBlur(7))
            im.paste(blur.crop((365,y-22,687,y+55)),(365,y-22))
        elif fake=="carpet":
            l,t,w,h=row["strokeBox"]
            dr.rectangle((l-4,t-5,l+w+4,t+h+5),fill=RGB)
    s=BytesIO();im.save(s,format="JPEG",quality=94);return s.getvalue()

def data(horizontal=False,fake=None):
    before=[track(i,horizontal) for i in range(2)]
    after=before+[track(2,horizontal)]
    initial,final=frame(before),frame(after,fake)
    runs=[]
    for s,stamp in enumerate(("1710000000001","1710000000002","1710000000003")):
        views=[];frames=[]
        for j,ts in enumerate((0.,.55,1.0)):
            live=s>0 and j>0
            views.append([dict(ownerKey=OWNER,svgKey=SVG,stamp=stamp,box=[200,65,790,490 if live else 430],
                          viewBox=[0,0,790,490 if live else 430],series=deepcopy(after if live else before))])
            frames.append((ts,final if live else initial))
        runs.append(dict(svgSeriesStates=views,surfaceFrames=frames))
    return runs+[[dict(op=V.OP,value=V.PROBE,row=dict(ownerKey=OWNER,svgKey=SVG,buttonKey=BUTTON,box=[1010,60,80,30]))]]

class SVGSeriesProof(unittest.TestCase):
    def test_named_waveform_and_native_zero_height_line(self):
        for flat in (False,True):
            with self.subTest(flat=flat):
                args=data(flat)
                q,n=V.verify(*args)
                self.assertIsNotNone(q)
                s=q["surface"]
                self.assertEqual(s["kind"],V.KIND)
                self.assertEqual(s["afterCount"],s["beforeCount"]+1)
                self.assertEqual(q["matched"],["One named SVG series added"])
                self.assertGreater(s["nativeStrokePixels"],20)
                self.assertGreater(s["nativeLabelPixels"],40)
                if flat:
                    self.assertGreaterEqual(s["strokeROI"][3],.016)
                    self.assertLess(s["strokeInkROI"][3],s["strokeROI"][3])
                self.assertFalse(V.shows(args[1],0,s))
                self.assertTrue(V.shows(args[2],2,s))

    def test_reject_missing_or_painted_blurry_only_witness(self):
        for fake in ("missing-title","no-stroke","blur","carpet"):
            with self.subTest(fake=fake):
                self.assertIsNone(V.verify(*data(True,fake))[0])

    def test_replay_binds_every_old_sibling_and_rejects_new_decoration(self):
        z=data()
        def legacy_stroke(offset=8.):
            src=track(0)
            p=[[x,y+offset] for x,y in src["points"]]
            x,y,w,h=src["strokeBox"]
            return dict(strokeBox=[x,y+offset,w,h],strokeGeometry="line:"+str(p),
                        strokeColor=src["strokeColor"],strokeWidth=3.,points=p)
        connector=dict(strokeBox=[420.,165.,6.2,13.],strokeGeometry="line:local short connector",
                       strokeWidth=2.,strokeColor=RGB,points=[[420.+6.2*k/8,165.+13.*k/8] for k in range(9)])
        self.assertIsNone(V._stroke(connector))
        self.assertIsNotNone(V._stroke(connector,primary=False))
        for run in z[:3]:
            for state in run["svgSeriesStates"]:
                state[0]["series"][0]["siblingStrokes"]=[legacy_stroke(8.+k*.2) for k in range(21)]+[deepcopy(connector)]
        self.assertIsNotNone(V.verify(*z)[0])
        self.assertIsNone(V._series(dict(z[0]["svgSeriesStates"][0][0]["series"][0],
                     siblingStrokes=[legacy_stroke(8.+k*.2) for k in range(24)])))
        shifted=deepcopy(z)
        shifted[2]["svgSeriesStates"][1][0]["series"][0]["siblingStrokes"][0]["strokeColor"]=[17,33,55]
        self.assertIsNone(V.verify(*shifted)[0])
        for run in z[1:3]:
            for state in run["svgSeriesStates"][1:]:
                state[0]["series"][-1]["siblingStrokes"]=[legacy_stroke()]
        self.assertIsNone(V.verify(*z)[0])

    def test_refuses_unrelated_or_unstable_dom(self):
        for name,change in (
          ("changed baseline",lambda z:z[1]["svgSeriesStates"][2][0]["series"][0].update(labelHash="a"*64)),
          ("reorder",lambda z:z[1]["svgSeriesStates"][2][0]["series"].reverse()),
          ("collapsed replay",lambda z:[x[0].update(stamp="1710000000001") for x in z[1]["svgSeriesStates"]]),
          ("control also appended",lambda z:z[0]["svgSeriesStates"][2][0].update(series=z[1]["svgSeriesStates"][2][0]["series"])),
          ("owner zoom",lambda z:z[1]["svgSeriesStates"][2][0].update(box=[200,65,850,530])),
          ("label-less",lambda z:z[1]["svgSeriesStates"][1][0]["series"][-1].pop("labelHash")),
          ("different orientation",lambda z:z[2]["svgSeriesStates"][2][0]["series"][-1].update(strokeGeometry="path:mismatch")),
          ("fake hover using click",lambda z:z[3][0].update(op="click")),
          ("unrelated container",lambda z:z[2]["svgSeriesStates"][1][0].update(svgKey="1/2")),
          ("no true stroke",lambda z:z[2]["svgSeriesStates"][2][0]["series"][-1].update(strokeWidth=0.)),
          ("caption over control",lambda z:z[3][0]["row"].update(box=z[1]["svgSeriesStates"][2][0]["series"][-1]["labelBox"])),
        ):
            with self.subTest(name=name):
                z=data();change(z)
                self.assertIsNone(V.verify(*z)[0])

if __name__=="__main__":unittest.main()
