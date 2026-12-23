"""Contract tests: anonymous, changing inputs; no per-project overrides."""
import unittest
import json
from backend.motion.production import compile_edit, relief, paths

def scenario(length=30,language='中文',name='untitled'):
    job=dict(request=dict(track='auto',fps=60,seconds=length,language=language),
        brief=dict(promise='example'),repo=dict(name=name,media=[]))
    action=['sculpt','rewrite','strike','trace','flow','kinetic','compare','cascade']
    rows=[dict(op=op,object='cube',a='a',b='b',event=.27+(n%5)*.074,
               duration=1+(n%3),style='dark') for n,op in enumerate(action*2)]
    return job,dict(palette=['#cc7021','BADHEX',None],story='test'),dict(shots=rows[:length//3])

class Studio(unittest.TestCase):
    def test_determinism(self):
        args=scenario()
        p=compile_edit(*args)
        self.assertEqual(compile_edit(*args),json.loads(json.dumps(p)))
        self.assertEqual(len(p['studio']['palette']),3)
        for c in p['studio']['palette']:self.assertEqual(len(bytes.fromhex(c)),3)

    def test_editorial_clock(self):
        for seconds in (15,30,45,60):
            for fps in (30,60):
                args=scenario(seconds)
                args[0]['request']['fps']=fps
                p=compile_edit(*args)
                self.assertEqual(p['shots'][0]['start'],0)
                self.assertEqual(p['shots'][-1]['end'],seconds)
                self.assertTrue(all(0<=e['time']<seconds for e in p['events']))
                for shot,scene in zip(p['shots'],p['studio']['scenes']):
                    self.assertGreater(shot['end']-shot['start'],.8)
                    event=shot['start']+(shot['end']-shot['start'])*scene['event']
                    self.assertTrue(any(abs(e['time']-event)<.51/fps for e in p['events']))
                for prev,nxt in zip(p['shots'],p['shots'][1:]):
                    self.assertEqual(prev['end'],nxt['start'])
                    self.assertAlmostEqual(nxt['start']*fps,round(nxt['start']*fps))
    def test_material_and_camera_limits(self):
        self.assertEqual(relief([[3,0,0,0,0,0,0]]),[])
        self.assertEqual(paths([[0,1],[0,float('nan')]]),[[0,1],[0,.5]])
        self.assertEqual(len(relief([[2,0,0,50,0,25,50]]*20)),7)
    def test_no_phantom_capture(self):
        j,b,d=scenario()
        d['shots'][1].update(op='scan',a='asset0')
        self.assertNotIn('scan',[r['op'] for r in compile_edit(j,b,d)['studio']['scenes']])
        with self.assertRaises(ValueError):compile_edit(j,b,{'shots':d['shots'][1:2]})
        j['repo']['media']=[{'name':'asset0.img','regions':[{'label':'r1'}]}]
        d['shots'][1]['b']='r1, r8'
        self.assertEqual(compile_edit(j,b,d)['studio']['scenes'][1]['b'],'r1')
    def test_renaming_preserves_all_decisions(self):
        j,b,d=scenario()
        b.update(soundtrack='Pivot',palette=['222222','aa7777','aabbdd'])
        p=compile_edit(j,b,d)
        j['repo']['name']='something-else'
        p2=compile_edit(j,b,d)
        self.assertEqual(p['studio']['scenes'][:-1],p2['studio']['scenes'][:-1])
        self.assertEqual(p['events'],p2['events'])
    def test_program_is_inert(self):
        a,b,c=scenario()
        c['shots'][0]['op']='open("arbitrary.py")'
        with self.assertRaises(ValueError):compile_edit(a,b,c)
        c['shots'][0]['op']='sculpt'
        c['shots'][0]['object']='__class__'
        self.assertEqual(compile_edit(a,b,c)['studio']['scenes'][0]['object'],'cube')
