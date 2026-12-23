import unittest
from backend.motion.compiler import compile_motion
from backend.motion.tracks import project,camera
from backend.motion.inspect import rehearsal
from backend.motion.polish import apply_patch
BASE="stage(0,'efefef','324456')\n"
class MotionTests(unittest.TestCase):
    def test_no_python_runtime(self):
        for stmt in ['import os','open("x")','x=().__class__','if True: pass','print(1)','while True: pass','x=2**1000','x=eval("0")','x="a"*90000','for i in range(500): pass']:
            with self.subTest(stmt=stmt),self.assertRaises(ValueError):
                compile_motion(BASE+stmt+"\nput('x','disc','-','fff',(0,100,100,120),(1,100,100,120))",1)
    def test_local_time(self):
        ir=compile_motion("cut(0,'aaa','111')\nput('o','orb','-','eee',(0,10,10,100),(1,500,500,100))\ncut(3,'ccc','222')\nput('t','type','x','fff',(0,10,10,150),(1,10,10,180))\nhit(.5,'tap')",7)
        self.assertEqual(ir['nodes'][1]['keys'][0][0],3)
        self.assertEqual(ir['sounds'][0]['time'],5)
    def test_many(self):
        ir=compile_motion(BASE+"many(30,'x','orb','-','fff',(0,960,540,54,'grid:5'),(4,960,540,64,'split:5'))",4)
        n=ir['nodes'][0];c=camera(2,ir)
        self.assertEqual(len(list(project(2,n,c))),30)
        self.assertEqual(list(project(1,n,c)),list(project(1,n,c)))
        self.assertNotEqual(list(project(0,n,c)),list(project(4,n,c)))
    def test_identifier_and_curves(self):
        ir=compile_motion(BASE+"for i in range(5):\n put('b'+str(i),'disc','-','FFFFFF',(0,120+i*90,400,60),(1,120+i*90,540+200*sin(i*pi/3),60))",1)
        self.assertEqual(len(ir['nodes']),5)
    def test_missing_capture(self):
        with self.assertRaises(ValueError):compile_motion(BASE+"put('a','photo','asset7','fff',(0,0,0,1),(1,1,1,1))",3)
    def test_stale_target(self):
        with self.assertRaises(ValueError):compile_motion(BASE+"put('a','photo','asset1@r9','fff',(0,0,0,1),(1,1,1,1))",3,[dict(name='asset1.img',regions=[])])
    def test_rehearsal(self):
        ir=compile_motion(BASE+"put('t','type','hello','fff',(0,0,540,480),(1,0,540,480))",1)
        self.assertTrue(rehearsal(ir,[])['issues'])
        p=apply_patch(ir,{'patch':[['t',950,0,1,'-']],'remove':['t']})
        self.assertFalse(rehearsal(p,[])['issues'])
        self.assertEqual(ir['nodes'][0]['keys'][0][1],0)
    def test_finite(self):
        for x in ['1e9999','-10','0/0','4000*6000']:
            with self.assertRaises(ValueError):compile_motion(BASE+f"put('a','disc','-','fff',(0,0,0,{x}),(1,10,10,40))",1)
    def test_budget(self):
        with self.assertRaises(ValueError):compile_motion(BASE+"many(4000,'x','disc','-','fff',(0,0,0,1,'row'),(1,0,0,1,'row'))",1)
    def test_broken_link(self):
        with self.assertRaises(ValueError):compile_motion(BASE+"put('x','disc','-','fff',(0,0,0,100),(1,1,1,120))\nlink('x','missing','fff',0,1)",1)

