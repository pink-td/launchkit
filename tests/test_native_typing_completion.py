"""Pure synthetic proof/receipt contracts; no browser or third-party input."""
import copy
import hashlib
import io
import unittest

from PIL import Image, ImageDraw
from tools import native_typing_completion as M


def shot(phase):
    im=Image.new('RGB',(1600,1000),'white')
    d=ImageDraw.Draw(im)
    for i in range(24):
        x=200+15*i
        t='black' if phase!=1 or i>=11 else 'gray'
        d.rectangle((x+2,210,x+7,220),fill=t)
    d.rectangle((380,301,384 if phase!=1 else 399,310),fill='black')
    if phase==2:
        for x,y,w,h in [(600,400,190,28),(650,472,80,28),(650,505,90,25),(760,472,56,28),
                         (760,505,86,25),(885,472,44,28),(885,505,64,25)]:
            for i in range(x+2,x+w,7):
                d.line((i,y+2,i,y+h-2),fill='black',width=2)
    out=io.BytesIO();im.save(out,'JPEG',quality=96)
    return out.getvalue()


def make(stamp,positive, frames):
    f=dict(kind=M.KIND,phase='initial',key='id:field@id:prompt',fieldKey='id:field',
           documentStamp=stamp,entered=0,marks='0'*36,fieldBox=[140,204,40,40],
           letterMask='111111111101111111111111',
           promptSha256=hashlib.sha256(str(stamp).encode()).hexdigest(),
           glyphs=[dict(box=[200+15*i,205,12,20], style='initial') for i in range(24)],
           metric=dict(value=0,name='WPM',key='id:wpm',box=[370,290,38,28]))
    z=copy.deepcopy(f)
    s=copy.deepcopy(f)
    if positive:
        z.update(entered=11,phase='partial',marks='1'*10+'0'*26)
        for g in z['glyphs'][:10]:g['style']='correct'
        z['metric']['value']=57+stamp
        s=dict(kind=M.KIND,phase='settled',key=f['key'],documentStamp=stamp,
               promptSha256=f['promptSha256'],elapsed=3.9,disabledFieldMatched=True,panel=dict(
                   heading='Test Completed!',box=[600,400,190,28],metrics={
                       'accuracy':dict(label='Accuracy',value='100%',box=[650,472,80,28],labelBox=[650,505,90,25]),
                       'mistakes':dict(label='Mistakes',value='0',box=[760,472,56,28],labelBox=[760,505,86,25]),
                       'rate':dict(label='WPM',value=str(61+stamp),box=[885,472,44,28],labelBox=[885,505,64,25])}))
    f0,f1,f2=frames
    return dict(surfaces=[f,s,copy.deepcopy(s)],
                surfaceFrames=[(0,f0),(3.7,f2 if positive else f0),(4.,f2 if positive else f0)],
                typingProgress=dict(fact=z,frame=(1.2,f1 if positive else f0)))


class Complete(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames=[shot(i) for i in range(3)]

    def exercise(self):
        runs=[make(i+1,i>0,self.frames) for i in range(3)]
        plan=[dict(op=M.OP,value=M.PROBE,row=M._row(runs[0]['surfaces'][0]))]
        return runs,plan

    def test_success_with_different_prompts_and_original_three_surface_slots(self):
        run,p=self.exercise()
        q,pixels=M.verify(*run,p)
        self.assertGreater(pixels,80)
        self.assertEqual(q['visibleResult'],'100%')
        sf=q['surface']
        self.assertEqual(sf['accuracyROI'],q['resultROI'])
        self.assertNotEqual(sf['panelROI'],sf['accuracyROI'])
        self.assertEqual(M.state_at(run[2]['surfaces'][0],sf),sf['beforeSig'])
        self.assertEqual(M.state_at(run[2]['surfaces'][2],sf),sf['afterSig'])
        self.assertTrue(M.visible_in(run[2],1,sf))
        self.assertTrue(M.visible_in(run[2],2,sf))
        self.assertFalse(M.visible_in(run[2],0,sf))
        self.assertTrue(sf['syntheticPerformance'])

    def test_early_focus_or_missing_independent_terminal_pixels_fails(self):
        for kind in ('early','pixels','mistakes','same-stamp','negative-motion','negative-terminal','edited-field-not-bound'):
            with self.subTest(kind=kind):
                r,p=self.exercise()
                if kind=='early':
                    r[1]['typingProgress']['frame']=(.1,self.frames[1])
                if kind=='pixels':
                    r[2]['surfaceFrames'][1]=(3.7,self.frames[0])
                if kind=='mistakes':
                    r[1]['surfaces'][2]['panel']['metrics']['mistakes']['value']='1'
                if kind=='same-stamp':
                    for x in r[2]['surfaces']+[r[2]['typingProgress']['fact']]:
                        x['documentStamp']=2
                if kind=='negative-motion':
                    r[0]['typingProgress']['frame']=(1.2,self.frames[1])
                if kind=='negative-terminal':
                    r[0]['surfaces'][2]['phase']='settled'
                if kind=='edited-field-not-bound':
                    r[1]['surfaces'][2]['disabledFieldMatched']=False
                self.assertEqual(M.verify(*r,p),(None,0))
