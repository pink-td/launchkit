import copy
import io
import unittest

from PIL import Image, ImageDraw
from tools import native_quiz_proof as quiz


def intro():
    return dict(kind='native-quiz',key='/app',stamp=9.,stage='intro',box=[390,255,120,40],startBox=[390,255,120,40])


def question(n):
    return dict(kind='native-quiz',key='/app',stamp=9.,stage='question',n=n,total=3,
                question=f'Visible question {n}?',box=[325,235,450,360],questionBox=[335,250,300,46],
                saveBox=[375,620,100,43],saveDisabled=False,nextBox=[540,620,100,43],nextDisabled=False,
                options=[dict(text=f'Option {n}:{i}',box=[355,345+i*60,23,23],checked=False) for i in range(3)])


def snap(before,after,same_pixels=False):
    def jpg(r):
        im=Image.new('RGB',(1600,1000),'#fbf8ec')
        d=ImageDraw.Draw(im)
        if r['stage']=='question':
            x,y,_,_=r['questionBox']
            if r['n']==1:d.rectangle((x+5,y+4,x+160,y+19),fill='#1f2236')
            else:d.rectangle((x+87,y+16,x+270,y+30),fill='#0e3369')
        s=io.BytesIO();im.save(s,'JPEG',quality=90);return s.getvalue()
    a=jpg(before);b=a if same_pixels else jpg(after)
    return {'surfaces':[[before],[after],[after]],'frames':[(0.,a),(.4,b),(.9,b)]}


class QuizProof(unittest.TestCase):
    def test_native_transitions_and_continuity(self):
        first,second,third=intro(),question(1),question(2)
        rows=quiz._rows(first)+[{}]
        self.assertTrue(second['saveBox'])
        self.assertEqual([x['i'] for x in quiz._rows(second)],[47001,47003])
        q,n=quiz.verify(snap(first,first),snap(first,second),snap(first,second),quiz.plans(rows)[0])
        self.assertGreater(n,100)
        progression=quiz.plans(quiz._rows(second))[0]
        self.assertEqual([x['value'] for x in progression],['quiz:choose','quiz:next'])
        with self.assertRaises(quiz.QuizRejected):quiz.apply(None,{},'quiz:save')
        replay=snap(second,third)
        q2,n=quiz.verify(snap(second,second),replay,replay,progression,prior=q)
        self.assertGreater(n,100)
        self.assertTrue(quiz.linked(replay,q,q2))
        self.assertFalse(q2['surface']['correctnessEvaluated'])

    def test_intro_only_anchor_and_same_url_navigation(self):
        class Page:
            url='https://preview.invalid/app'
            main_frame=object()
            def __init__(self):
                self.identity=9.;self.initial=True;self.events={};self.args=[]
            def on(self,name,f):self.events[name]=f
            def evaluate(self,source,arg):
                self.args.append(arg)
                if self.initial:return dict(intro(),stamp=self.identity)
                if arg=={'path':'/app','stamp':self.identity}:return dict(question(1),stamp=self.identity)
                return None
        p=Page()
        self.assertEqual(quiz.observe(p)['stage'],'intro')
        p.initial=False
        self.assertEqual(quiz.observe(p)['stage'],'question')
        self.assertEqual(p.args[-1],{'path':'/app','stamp':9.})
        p.events['framenavigated'](p.main_frame)
        self.assertIsNone(quiz.observe(p))
        self.assertIsNone(p.args[-1])
        q=Page();q.initial=False
        self.assertIsNone(quiz.observe(q))   # No anchor from another Page.
        p.initial=True;quiz.observe(p)
        p.initial=False;p.identity=10.
        self.assertIsNone(quiz.observe(p))  # Older stamp cannot orient new document.

    def test_reject_control_navigation_mismatched_ordinal_and_unchanged_image(self):
        begin,q1,q2=intro(),question(1),question(2)
        p=quiz.plans(quiz._rows(begin))[0]
        self.assertEqual(quiz.verify(snap(begin,q1),snap(begin,q1),snap(begin,q1),p),(None,0))
        self.assertEqual(quiz.verify(snap(begin,begin),snap(begin,q1,True),snap(begin,q1),p),(None,0))
        changed=copy.deepcopy(q2);changed['stamp']=10.
        p2=quiz.plans(quiz._rows(q1))[0]
        self.assertEqual(quiz.verify(snap(q1,q1),snap(q1,changed),snap(q1,q2),p2),(None,0))
        self.assertEqual(quiz.verify(snap(q1,q1),snap(q1,question(3)),snap(q1,question(3)),p2),(None,0))


if __name__=='__main__':
    unittest.main()
