from copy import deepcopy
from io import BytesIO
from unittest import TestCase

from PIL import Image, ImageDraw, ImageFont

from tools import native_document_title_proof as proof


ORIGINAL='Project Summary'
KEY='semantic:main-h1'
TOGGLE='semantic:edit-preview-toggle'


def screen(head, *, dark=False):
    pil=Image.new('RGB',(1600,1000),(39,48,59) if dark else (247,245,240))
    d=ImageDraw.Draw(pil)
    font=ImageFont.load_default(size=44)
    ink=(244,240,234) if dark else (24,28,37)
    box=d.textbbox((320,148),head,font=font)
    d.text((320,148),head,font=font,fill=ink)
    d.text((334,255),'Stable document body',font=font,fill=ink)
    d.rectangle((100,70,199,108),fill=(70,120,205))
    buf=BytesIO();pil.save(buf,format='PNG')
    return buf.getvalue(),[box[0],box[1],box[2]-box[0],box[3]-box[1]]


def run(stamp,negative=False,*,editable=False,stale=False,dark=False):
    first,before=screen(ORIGINAL)
    last,after=screen(ORIGINAL if negative or stale else proof.SAMPLE,dark=dark)
    true_after=ORIGINAL if negative else proof.SAMPLE
    def rec(heading,editable,box):
        return dict(kind=proof.KIND,key=KEY,toggleKey=TOGGLE,stamp=stamp,
            url='https://preview.invalid/index.html',heading=heading,editable=editable,
            glyphBox=box,box=[310,130,900,110],contextSha256='a'*64)
    a=rec(ORIGINAL,True,before);b=rec(true_after,editable,after)
    return dict(surfaces=[[a],[b],[b]],surfaceFrames=[(0.,first),(.8,last),(1.2,last)],
                documentTitleReceipt=dict(at=.22,previewAt=.39,before=a,after=b,toggleBox=[100,70,100,39],
                modeOnlyControl=negative,sameElementBeforeAfter=True,savesClaimed=False))


PLAN=[dict(row=dict(documentTitleKey=KEY,titleToggleKey=TOGGLE),op=proof.OP,value=proof.PROBE)]


class TitleProof(TestCase):
    def test_stable_original_readonly_update_and_same_mode_negative(self):
        a=run(1,True);b=run(2);c=run(3)
        claim,pixels=proof.verify(a,b,c,PLAN)
        self.assertGreater(pixels,100)
        self.assertEqual(claim['matched'],[proof.SAMPLE])
        s=claim['surface']
        self.assertEqual(proof.state_at(c['surfaces'][-1],s),s['afterSig'])
        self.assertEqual(proof.state_at(c['surfaces'][0],s),s['beforeSig'])
        self.assertFalse(s['persistenceProved'])
        self.assertTrue(s['modeOnlyControlKeptTitle'])

    def test_focus_theme_editable_echo_and_forged_replays_do_not_count(self):
        n=run(1,True);p=run(2)
        wrong=deepcopy(run(3));wrong['surfaces'][-1][0]['key']='id:other'
        same=run(2)
        focused=run(3,stale=True)
        editable=run(3,editable=True)
        theme=run(3,dark=True)
        for replay in (wrong,same,focused,editable,theme):
            self.assertEqual(proof.verify(n,p,replay,PLAN),(None,0))

    def test_context_witness_uses_stable_glyphs_not_metadata_only(self):
        cases=[run(1,True),run(2),run(3)]
        f=ImageFont.load_default(size=44)
        l,t,r,d=ImageDraw.Draw(Image.new('L',(1600,1000))).textbbox((334,255),'Stable document body',font=f)
        box=[l,t,r-l,d-t]
        for case in cases:
            for group in case['surfaces']:
                group[0]['contextBox']=box
        q,_=proof.verify(*cases,PLAN)
        self.assertIsNotNone(q)
        self.assertEqual(q['surface']['value'],proof.SAMPLE)
        self.assertEqual(q['surface']['originalHeading'],ORIGINAL)
        self.assertEqual(q['surface']['contextROI'],proof.M._roi([box]))
        for case in cases:
            for group in case['surfaces']:
                group[0]['contextBox']=[1100,470,110,22]
        self.assertEqual(proof.verify(*cases,PLAN),(None,0))

    def test_two_line_native_title_allows_bounded_text_leading(self):
        from io import BytesIO
        goal=(('Project','Summary'),('Launch notes','preview'))
        def make(index):
            im=Image.new('RGB',(1600,1000),(247,245,240))
            d=ImageDraw.Draw(im);font=ImageFont.load_default(size=58)
            lineboxes=[]
            for i,text in enumerate(goal[index]):
                xy=(320,140+52*i)
                l,t,r,u=d.textbbox(xy,text,font=font)
                d.text(xy,text,font=font,fill=(24,28,37))
                lineboxes.append([l,t,r-l,u-t])
            buf=BytesIO();im.save(buf,format='PNG')
            return buf.getvalue(),lineboxes
        old,ol=make(0);new,nl=make(1)
        cases=[]
        for i in range(3):
            v=run(i+1,i==0)
            for j,group in enumerate(v['surfaces']):
                box=ol if i==0 or j==0 else nl
                group[0].update(glyphLines=box,glyphBox=list(proof._union(box)),box=[310,ol[0][1]+8,900,100])
            v['surfaceFrames']=[(0.,old),(.8,old if i==0 else new),(1.2,old if i==0 else new)]
            cases.append(v)
        self.assertIsNotNone(proof.verify(*cases,PLAN)[0])
        for bad in ([320,148,90,51],[320,148,520,239]):
            q=deepcopy(cases)
            q[2]['surfaces'][-1][0]['glyphBox']=bad
            self.assertEqual(proof.verify(*q,PLAN),(None,0))
