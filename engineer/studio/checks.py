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

if __name__=='__main__':unittest.main()
