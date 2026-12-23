import io,unittest,hashlib,tempfile,types,zipfile,copy,os
from unittest.mock import patch
from pathlib import Path
from PIL import Image,ImageDraw
from backend.cinema.builder import begin,minimum,eligible
from backend.cinema.camera import drag_path,delta,thumb,mask
from backend.cinema.environment import safe_path
from backend.cinema.isolation import Container
from backend.cinema.direction import compile_edit,authorize,chosen
from backend.cinema.screen import evidence
from backend.cinema.specimen import transcript
from backend.core import Request,save,load

class Film(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        q=Request(repo='example/inbox',seconds=15,builder=False,local=True,container=False).model_dump()
        self.runjob=types.SimpleNamespace(q=q,path=Path(td.name),check=lambda:None,log=lambda *a:None,
          j=dict(request=q,repo={'name':'inbox'},brief={'promise':'value'}))
        begin(self.runjob)
        self.takes=[]
        for i in range(2):
            file=Path(td.name)/('take%02d.clip'%i)
            with zipfile.ZipFile(file,'w') as z:
                for k in range(2):
                    b=io.BytesIO()
                    im=Image.new('RGB',(800,450),'#102030')
                    ImageDraw.Draw(im).rectangle((30,105+k*40,660,300),'#fbd420')
                    im.save(b,'JPEG')
                    z.writestr(str(k)+'.jpg',b.getvalue())
            self.takes.append(dict(file=file.name,id=i,op='click',kind='button',purpose='act',label='Add',control=[.4,.5,.1,.2],
                point=[.4,.5],effect=[.4,.6,.4,.4],times=[0.,1.],pixels=3400,hash=hashlib.sha256(file.read_bytes()).hexdigest()))
        save(self.runjob.path/'rushes.json',self.takes)
        self.proposal=dict(intent=dict(scenes=[dict(id=i,role='build',purpose='a',duration=3) for i in range(2)],
           story='A',opening='Open',ending='Done',verified={'resultId':1}),art={})
    def compile(self):
        return compile_edit(self.runjob.j,self.proposal,self.takes)
    def test_cannot_disable(self):
        self.assertTrue(self.runjob.q['builder'] and self.runjob.q['container'])
        self.assertFalse(self.runjob.q['local'])
        self.assertTrue(load(self.runjob.path/'builder.json')['required'])
    def test_no_static_or_login(self):
        self.assertFalse(eligible(dict(op='click',purpose='登录',pixels=350)))
        self.assertFalse(eligible(dict(op='hover',purpose='data',pixels=100)))
        self.assertFalse(eligible(dict(op='click',purpose='data',pixels=2)))
        self.assertEqual(list(map(minimum,[15,30,45,60])),[2,4,7,10])
    def test_fails_without_verified(self):
        with self.assertRaises(ValueError):authorize(self.runjob,self.compile())
    def test_time_and_hash_chain(self):
        j=self.runjob.j;j['builder']['verified']=True
        plan=self.compile();authorize(self.runjob,plan)
        self.assertEqual(plan,self.compile())
        self.assertTrue(all(r['op']=='take' and not r['caption'] for r in plan['studio']['scenes'][:-1]))
        self.assertEqual(sum(s['end']-s['start'] for s in plan['shots']),15)
        self.assertTrue(all(0<=e['time']<15 for e in plan['events']))
        (self.runjob.path/'take01.clip').write_bytes(b'bad')
        with self.assertRaises(ValueError):authorize(self.runjob,plan)
    def test_invalid_reference(self):
        self.proposal['intent']['scenes'][0]['id']=5
        with self.assertRaises(ValueError):self.compile()
    def test_no_text_substitution(self):
        plan=self.compile()
        self.runjob.j['builder']['verified']=True
        plan['studio']['scenes'][0]['op']='kinetic'
        with self.assertRaises(ValueError):authorize(self.runjob,plan)
    def test_image_origin(self):
        row=dict(index=0,file=self.takes[0]['file'],frame=[960,540,1920,1080],tilt=[0,0,0])
        with zipfile.ZipFile(self.runjob.path/row['file']) as z:
            im=Image.open(io.BytesIO(z.read('0.jpg')))
            self.assertGreater(evidence(self.runjob.path,row,im)['match'],.98)
            self.assertLess(evidence(self.runjob.path,row,Image.new('RGB',im.size,'white'))['match'],.05)
    def test_path_filter(self):
        for p in ['../a','C:/temp/a','foo/.env','../evil','css/aux.js','a/credentials.json','//foo','bad\\test']:
            self.assertFalse(safe_path(p))
        self.assertTrue(safe_path('src/main.tsx'))
    def test_handle_and_canvas_motion(self):
        a,z=drag_path([105,65,12,12],{'delta':[80,50]},True)
        self.assertEqual(z,[a[0]+80,a[1]+50])
        with self.assertRaises(ValueError):drag_path([0,0,5,6],{'delta':[2,3]},True)
        self.assertEqual(drag_path([0,0,500,300],{'from':[.5,.5],'to':[.8,.8]},False)[1],[400,240])
    def test_isolated_runtime(self):
        with patch('backend.cinema.isolation.ensure',return_value={'Id':'sha256:fake','Config':{'User':'app'}}),patch('backend.cinema.isolation.helper',return_value=self.runjob.path/'readonly'):
            cmd=Container(self.runjob,'public/example:latest',[8080]).cmd
            self.assertTrue(all(flag in cmd for flag in ['--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges']))
            self.assertNotIn('-p',cmd)
            self.assertNotIn('--privileged',cmd)
    @unittest.skipUnless(os.name=='nt','Windows Studio fonts')
    def test_measured_terminal(self):
        rows=transcript('python ./sample.py','23 records',0,self.runjob)
        self.assertEqual(rows[-1]['after'],'23 records')
        self.assertTrue(all(r['pixels']>19 for r in rows))
        with self.assertRaises(ValueError):transcript('cmd','usage: help',0,self.runjob)

    def test_text_selection_must_be_followed_by_edit(self):
        r=dict(self.takes[1],id=2,op='highlight')
        self.takes.append(r)
        self.proposal['intent']['scenes'].append(dict(id=2,role='resolve',purpose='select',duration=2))
        self.assertEqual([r['id'] for r in self.compile()['studio']['scenes'][:-1]],[0,1])
    def test_no_made_up_action_during_replanning(self):
        from backend.cinema.direction import select
        j=self.runjob.j
        j['production']=dict(brief=dict(product='notes',value='record'),request=dict(example='invented scene'))
        answers=iter([{'reject':'unavailable'},{'idea':'add one item'},self.proposal['intent'],dict(reject=False,resultId=1,outcome='created'),{}])
        inputs=[]
        def ask(role,prompt,payload,*args):
            inputs.append(payload)
            return next(answers)
        p=select(self.runjob,types.SimpleNamespace(ask=ask),self.takes)
        self.assertEqual(p['intent']['verified']['resultId'],1)
        self.assertNotIn('concept',inputs[2])
        self.assertNotIn('purpose',inputs[2]['takes'][0])
    def test_reject_no_result(self):
        from backend.cinema.direction import select
        self.runjob.j['production']=dict(brief=dict(product='notes',value='record'),request={})
        with self.assertRaises(ValueError):
            select(self.runjob,types.SimpleNamespace(ask=lambda *a:{'reject':'unsupported'}),self.takes)
    def test_choreography_matches_capture_clock(self):
        self.takes[1].update(op='fill',times=[0,.12,.44,.94,1],value='text')
        p=self.compile()
        shot=p['shots'][1]
        keys=[s['time'] for s in p['events'] if s['action']=='key']
        self.assertEqual(len(keys),3)
        self.assertAlmostEqual(keys[0],shot['start']+shot['beats'][1]*(shot['end']-shot['start']),delta=.0167)
    def test_two_pixel_contrast(self):
        import numpy as np
        first=np.zeros((250,400),dtype='int16')
        last=first.copy()
        last[20:40,20:100]=255
        count,roi=delta(first,last)
        self.assertEqual(count,1600)
        self.assertLess(roi[0],.19)
