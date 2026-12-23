import unittest
from backend.motion.artwork import artwork,visible,pose,attach
from backend.motion.production import compile_edit,critique
from backend.acquisition.regions import detail
from PIL import Image,ImageDraw

class ArtTests(unittest.TestCase):
    def test_safe_shapes(self):
        data={'sprites':{'item':[['rect','BBaaff',1,2,55,30,4],['circle',0,50,50,30],['poly',1,9,5,6,7,5],['external','file:///','',1,2,3]]},
              'cues':{'1':[{'id':'item','repeat':1000,'keys':[[80,60,70,80,45],[0,40,50,60,-45]]},{'id':'unknown'}]}}
        sprites,cues=artwork(data)
        self.assertEqual(len(sprites['item']),2)
        self.assertEqual(len(cues['1']),1)
        self.assertEqual(cues['1'][0]['repeat'],12)
        self.assertEqual(pose(cues['1'][0]['keys'],40),[50,60,70,0])
        self.assertTrue(visible(cues['1']))
        self.assertFalse(visible([dict(keys=[[0,-20,15,0,0]])]))
        self.assertEqual(artwork({'sprites':[],'cues':True}),({},{}))
    def test_without_subtitles(self):
        job=dict(request=dict(seconds=15,language='中文',fps=60),brief=dict(promise=''),repo=dict(name='X',media=[]))
        score=dict(shots=[dict(op='canvas',action='The first object moves to the left'),dict(op='rewrite',a='1',b='2',caption='Explanation'),dict(op='canvas',action='Object returns alone')])
        plan=compile_edit(job,{},score)
        self.assertIn('时长分配失衡',critique(plan))
        self.assertFalse(any(r['caption'] for r in plan['studio']['scenes'][:-1]))
        self.assertEqual([r['op'] for r in plan['studio']['scenes']],['canvas','rewrite','canvas','seal'])
    def test_find_subject(self):
        im=Image.new('RGB',(800,450),'#111111')
        ImageDraw.Draw(im).rectangle((120,150,320,300),fill='white')
        x,y,w=detail(im)
        self.assertAlmostEqual(x,.275,delta=.03)
        self.assertAlmostEqual(y,.5,delta=.03)
        self.assertLess(w,.55)

    def test_geometry_is_local(self):
        layers,_=artwork({'sprites':{'a':[['mark','search',0,'chrome']],'b':[['mark','http://example.org',1,'chrome']]}})
        self.assertIn('a',layers)
        self.assertNotIn('b',layers)

    def test_setup_is_not_value(self):
        from backend.motion.production import SETUP
        for command in ('npm install tool','pip install app','git clone repo','brew install product'):
            self.assertTrue(SETUP.search(command))
        self.assertFalse(SETUP.search('document.open()'))

    def test_screenshot_aspect(self):
        from backend.acquisition.capture import picture
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as tmp:
            items=[]
            for size in [(384,800),(2400,345),(300,100)]:
                img=Image.new('RGB',size,'white')
                ImageDraw.Draw(img).ellipse((20,20,60,60),fill='black')
                picture(Path(tmp),img,items,'repo','test','example')
            self.assertEqual(len(items),2)

    def test_batches_do_not_overwrite_each_other(self):
        from backend.motion.artwork import collect
        def part(k,mark):
            return dict(sprites={'subject':[['mark',mark,0,'metal']]},cues={k:[dict(id='subject',keys=[[0,50,50,65,0]])]})
        result=collect([part('0','search'),{'invalid':'JSON'},part('3','moon')])
        self.assertEqual(len(result['sprites']),2)
        a,b=(result['cues'][str(n)][0]['id'] for n in [0,3])
        self.assertNotEqual(a,b)
        self.assertEqual(result['sprites'][b][0][2],'moon')
    def test_single_failed_shot_recovery(self):
        from backend.motion.artwork import draw_score
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        class Fake:
            def __init__(self):self.keys=[]
            def ask(self,role,prompt,data,label,limit):
                keys=list(data['shots'])
                self.keys.append(keys)
                return dict(sprites={'ink':[['mark','search',0,'metal']]},
                    cues={keys[0]:[dict(id='ink',keys=[[0,50,50,66,0]])]})
        with tempfile.TemporaryDirectory() as root:
            agent=Fake()
            scenes=[dict(op='canvas',event=.42,action='sample',style='milk') for _ in range(2)]
            result=draw_score(SimpleNamespace(path=Path(root)),agent,dict(studio=dict(story='test',palette=[],scenes=scenes)))
            self.assertEqual(agent.keys,[['0','1'],['1']])
            self.assertEqual(len(result['cues']),2)

    def test_unseen_call_is_rejected(self):
        from backend.motion.production import unsupported
        plan={'studio':{'scenes':[dict(op='rewrite',a='obj.check(value)',b='true')]}}
        self.assertEqual(unsupported(plan,{'s':dict(text='function check(v)')}),[])
        self.assertEqual(unsupported(plan,{'s':dict(text='function precheck(v)')}),['check'])

    def test_preserve_the_valid_cut(self):
        from backend.motion.production import choose_score
        job=dict(request=dict(seconds=15,language='中文',fps=60),brief=dict(promise=''),repo=dict(name='X',media=[]))
        parts=[dict(op='canvas',action='paper scrolls out'),dict(op='rewrite',a='1',b='2'),dict(op='canvas',action='We close on the output')]
        valid=dict(shots=parts)
        broken=dict(shots=[parts[0],dict(op='rewrite',a='missing result'),parts[2]])
        self.assertEqual(choose_score(job,{},[valid,broken],{})[0],0)
        self.assertEqual(choose_score(job,{},[broken,valid],{})[0],1)
        with self.assertRaises(ValueError):choose_score(job,{},[broken],{})
        job['repo']['media']=[dict(name='asset0.img',regions=[])]
        self.assertEqual(choose_score(job,{},[valid,broken],{})[0],0)
        broken['shots'][2]=dict(op='scan',a='asset0')
        p=choose_score(job,{},[broken],{})[1]
        self.assertEqual(p['studio']['scenes'][1]['op'],'input')
