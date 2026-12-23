import unittest, tempfile
from types import SimpleNamespace
from pathlib import Path
from backend.motion.compiler import compile_motion
from backend.motion.tracks import camera,project,join_tracks
from backend.motion.copyfit import layout

START="cut(0,'222','888')\n"
ONE="put('a','orb','-','fff',(0,260,500,100),(1,420,300,150))\n"
TWO="cut(2,'234','abc','silk','match')\nput('a','orb','-','fff',(0,1370,610,460),(1,1660,500,220))\n"

class Continuity(unittest.TestCase):
    def test_camera_is_shot_local(self):
        ir=compile_motion(START+ONE+"cam(.7,1300,400,1.4,6)\n"+TWO,4)
        self.assertEqual(camera(2,ir),(960,540,1,0))
        self.assertEqual(camera(1.99,ir),(1300,400,1.4,6))
    def test_attachment_survives_cut(self):
        ir=join_tracks(compile_motion(START+ONE+TWO+"cam(.4,850,570,1.5,4)",4))
        l,r=ir['nodes']
        a=next(project(1.999999,l,camera(1.999999,ir)))
        b=next(project(2,r,camera(2,ir)))
        for x,y in zip(a,b):self.assertAlmostEqual(x,y,places=3)
    def test_changed_content_has_no_join(self):
        ir=join_tracks(compile_motion(START+ONE+TWO.replace("'orb'","'key'"),4))
        self.assertNotIn('entry',ir['nodes'][1])
    def test_lines(self):
        for pts in ('1,2,3,4,7','(1,2),(3,4),7','[(1,2),(3,4)],7'):
            ir=compile_motion(START+ONE+"ink('icon',('line','fff',"+pts+"))",2)
            self.assertEqual(ir['ink']['icon'][0][2:],[1,2,3,4,7])
    def test_invalid_shape(self):
        for op in ["'polygon','fff',1,2,3,4,5","'line','fff',1,2,3,4,-2","'ellipse','fff',0,0,101,2"]:
            with self.assertRaises(ValueError):compile_motion(START+ONE+"ink('x',("+op+"))",2)
    def test_trace_is_scoped(self):
        ir=compile_motion(START+ONE+TWO+"trace('a','fff',18,.2,.8)",4)
        self.assertEqual(ir['trails'][0],[ir['nodes'][1]['id'],'FFFFFF',18,2.4,3.6,4])
        with self.assertRaises(ValueError):compile_motion(START+ONE+"trace('x','fff',5,0,1)",3)
    def test_terminal_scene_and_time_preserved(self):
        ir=compile_motion(START+ONE+TWO+"put('text','type','last','fff',(.35,800,900,400),(1,900,900,420))",4)
        with tempfile.TemporaryDirectory() as folder:
            run=SimpleNamespace(path=Path(folder),j=dict(repo=dict(media=[]),motionNotes=[]))
            out=layout(run,ir,dict(titles=['wrong','wrong'],edit={'text':'end'}),dict(name='product',value='A short statement'))
        self.assertEqual([n['kind'] for n in out['nodes']],['orb','orb','type'])
        self.assertEqual(out['nodes'][2]['keys'][0][0],2.7)
        self.assertEqual(out['nodes'][2]['label'],'end')
        self.assertEqual(ir['nodes'][2]['label'],'last')
        self.assertEqual(out['nodes'][1]['keys'],ir['nodes'][1]['keys'])



    def test_shape_aliases_and_line_width(self):
        ir=compile_motion(START+"ink('u',('rect','fff',8,10,91,88,4),('disc','fed',50,50,8),('bar','123',14,16,78,26,3))\nput('foo','ink','u','',(0,800,200,20),(1,400,500,110))",2)
        self.assertEqual([p[0] for p in ir['ink']['u']],['round','ellipse','line'])
        self.assertEqual(ir['ink']['u'][1][2:],[46,46,54,54])
    def test_group_member_ordinal(self):
        group=START+"many(4,'g','orb','-','fff',(0,960,560,75,'row'),(1,890,500,150,'fan'))\n"
        for target in ['g_2','g3']:
            ir=compile_motion(group+f"trace('{target}','def',12,0,.6)",3)
            self.assertEqual(ir['trails'][0][-1],2)
        with self.assertRaises(ValueError):compile_motion(group+"trace('g_4','fff',12,0,1)",3)
    def test_linter_collects_more_than_first_error(self):
        from backend.motion.compiler import diagnose
        result=diagnose(START+ONE+"hit(.2,'???')\nink('u',('rect','fff',3))",3)
        self.assertEqual([i for i,_ in result],[3,4])
    def test_solid_layer_only_when_fixed(self):
        from backend.motion.geometry import settle
        ir=compile_motion(START+ONE+"put('x','disc','-','111',(0,960,710,1500),(1,960,710,1500))\nput('y','disc','-','222',(0,960,710,1500),(1,960,710,30))",3)
        settle(ir,[])
        self.assertEqual(ir['nodes'][0]['id'],'x')
        self.assertNotIn('backdrop',ir['nodes'][-1])
