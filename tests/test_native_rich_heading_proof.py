from copy import deepcopy
from io import BytesIO
from unittest import TestCase
from PIL import Image, ImageDraw, ImageFont

from tools import native_rich_heading_proof as proof

OLD='Project release notes'
KEY='semantic:main-rich-heading'
TOGGLE='semantic:rich-edit-toggle'
PLAN=[dict(row=dict(richHeadingKey=KEY,richToggleKey=TOGGLE),op=proof.OP,value=proof.PROBE)]


def screen(head,theme=False):
    img=Image.new('RGB',(1600,1000),(40,77,90) if theme else (249,243,238));d=ImageDraw.Draw(img)
    f=ImageFont.load_default(size=59)
    def put(xy,t,c):
        l,u,r,b=d.textbbox(xy,t,font=f);d.text(xy,t,font=f,fill=c);return [l,u,r-l,b-u]
    g=put((180,120),head,(31,34,44))
    g=[g[0],121,g[2],70]  # DOM Range line box includes font metrics
    c=put((180,255),'Same colored heading',(138,40,95))
    buf=BytesIO();img.save(buf,format='PNG')
    return buf.getvalue(),g,c


def run(stamp,negative=False,*,theme=False):
    want=OLD if negative else proof.SAMPLE
    old,og,oc=screen(OLD);end,eg,ec=screen(want,theme)
    def state(text,g,ctx,editable=False):
        return dict(kind=proof.KIND,key=KEY,toggleKey=TOGGLE,stamp=stamp,
            url='https://preview.invalid/index.html',heading=text,editable=editable,
            glyphBox=g,box=[172,og[1]+13,900,141],contextBox=ctx,contextSha256='a'*64,structureSha256='b'*64)
    a=state(OLD,og,oc); b=state(OLD,og,oc,True); c=state(want,eg,ec)
    return dict(surfaces=[[a],[c],[c]],surfaceFrames=[(0.,old),(.95,end),(1.3,end)],
        richHeadingReceipt=dict(openedAt=.18,at=.36,previewAt=.61,openBox=[94,18,95,45],
            toggleBox=[102,18,95,45],before=a,started=b,after=c,modeOnlyControl=negative,
            sameElementBeforeAfter=True,originalStructureKept=True,savesClaimed=False))


class RichProof(TestCase):
    def test_only_first_line_and_readonly_replay(self):
        neg,one,two=run(1,True),run(2),run(3)
        found,p=proof.verify(neg,one,two,PLAN)
        self.assertGreater(p,100)
        s=found['surface']
        self.assertEqual(s['value'],proof.SAMPLE)
        self.assertTrue(s['editingActivationVerified'])
        self.assertFalse(s['persistenceProved'])
        self.assertEqual(proof.state_at(two['surfaces'][-1],s),s['afterSig'])
        self.assertNotEqual(s['contextROI'],s['resultROI'])

    def test_rejects_wrong_structure_missing_edit_theme_and_same_cold_run(self):
        neg,one,two=run(1,True),run(2),run(3)
        cases=[run(2),run(3,theme=True)]
        for f,v in (('structureSha256','c'*64),('editable',False)):
            x=deepcopy(two);x['richHeadingReceipt']['started'][f]=v;cases.append(x)
        x=deepcopy(two);x['richHeadingReceipt']['previewAt']=.38;cases.append(x)
        for x in cases:self.assertEqual(proof.verify(neg,one,x,PLAN),(None,0))
