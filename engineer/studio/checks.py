"""Offline regression tests. No repository, VM or API access."""
import unittest
from production import schedule,timing
import json,asyncio
from playback import quality
from score import arrange

class Checks(unittest.TestCase):
 def plan(self,*lengths):
    return schedule(dict(shots=[dict(seconds=s,action='move') for s in lengths]))
 def test_bounds(self):
    for s in [15,18.2,47,120]:
        self.assertEqual(self.plan(s)['seconds'],s)
    for s in [14.9,120.1,0,-1]:
        with self.assertRaises(ValueError):self.plan(s)
 def test_continuity(self):
    plan=self.plan(.5,1.3,3.7,10)
    shots=plan['shots']
    self.assertEqual([s['from'] for s in shots],[0,15,54,165])
    self.assertEqual(shots[-1]['to'],465)
 def test_no_silent_padding(self):
    with self.assertRaises(ValueError):self.plan(16,.01)
    with self.assertRaises(ValueError):schedule(dict(shots=[dict(seconds=15,action=' ')]))
 def test_directed(self):
    p=arrange(23,dict(directed=True,hits=[.15,2,23.1],bpm=129,style='drive'))
    self.assertEqual(p['hits'],[.15,2])
    self.assertEqual(p['bpm'],129)
 def test_hold(self):
    from publish import tighten,retime
    cuts=tighten([0]*599,[{'from':0,'to':600}],600)
    self.assertEqual(retime(20,cuts),15)
    self.assertEqual(retime(.1,cuts),.1)
    self.assertFalse(tighten([30]*599,[{'from':0,'to':600}],600))
 def test_director_retimes(self):
    class Agent:
        async def ask(self,*a,**k):return json.dumps(dict(weights=[0,1],action=['start','finish']))
    for a,b,expected in [(7,7,15),(100,21,120)]:
        x=asyncio.run(timing(Agent(),json.dumps(dict(shots=[dict(seconds=s,action='move') for s in (a,b)]))))
        self.assertEqual(x['seconds'],expected)
        self.assertEqual(x['shots'][0]['to'],a*30)
 def test_frozen(self):
    self.assertTrue(quality([[.1,0,i] for i in range(16)],self.plan(16))[0])
    self.assertFalse(quality([[1,15,i] for i in range(16)],self.plan(16))[0])

class BoardTests(unittest.IsolatedAsyncioTestCase):
 def setUp(self):
    from board import Board
    import sqlite3
    from types import SimpleNamespace
    self.logs=[]
    self.db=sqlite3.connect(':memory:')
    self.t=SimpleNamespace(db=self.db,emit=lambda *x:self.logs.append(x))
    self.cap=SimpleNamespace(job=SimpleNamespace(data={'frames':[], 'tools':[]}))
    self.b=Board(self.t,self.cap)
 def tearDown(self):self.db.close()
 async def test_reentry(self):
    from board import Board
    self.b.post('runtime','director','request','start')
    self.db.execute("update work set status='running'")
    b=Board(self.t,self.cap)
    calls=[]
    async def ask(w,*args,**kw):
        calls.append(w)
        return json.dumps(dict(result='ok',orders=[dict(to='motion',kind='revise',goal='shot 4')] if len(calls)==1 else []))
    self.t.ask=ask
    await b.drain()
    self.assertEqual(calls,['director','motion','director'])
    self.assertFalse(b.post('runtime','director','request','start'))
    self.assertFalse(b.post('motion','motion','request','again'))
 async def test_infinite_bounce(self):
    async def ask(w,*args,**kw):
        to='motion' if w=='director' else 'director'
        return json.dumps(dict(result='ok',orders=[dict(to=to,kind='request',goal=str(i)+str(len(args[0]))) for i in range(3)]))
    self.t.ask=ask
    self.b.post('runtime','director','request','start')
    await asyncio.wait_for(self.b.drain(),2)
    self.assertLessEqual(self.db.execute('select count(*) from work').fetchone()[0],32)
    self.assertEqual(self.db.execute("select count(*) from work where status!='done'").fetchone()[0],0)
 def test_reserved_capacity(self):
    for i in range(16):self.assertTrue(self.b.post('runtime','review','request',str(i)))
    self.assertFalse(self.b.post('runtime','review','request','more'))
    self.assertTrue(self.b.post('review','director','reply','delivered',1,5))
    self.b.phase='design'
    self.assertTrue(self.b.post('director','builder','revise','new angle'))
 def test_assets(self):
    self.cap.job.data['frames']=[dict(visible=v,hash=h) for v,h in [(False,'a'),(True,'b'),(True,'b'),(True,'c')]]
    self.assertEqual(self.b.assets(),[1,3])
 def test_splice(self):
    from pickup import splice
    js=splice('function shot(){}',{4:'function retake(){}'})
    self.assertIn('case 4:',js)
    self.assertNotIn('case 3:',js)
    self.assertIn('default:return originalShot',js)
if __name__=='__main__':unittest.main()
