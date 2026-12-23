"""Offline tests. No remote agents, shell commands or public HTTP requests."""
import io, zipfile, tempfile, unittest, wave
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image, ImageDraw
from backend.core import Request
from backend.acquisition.demo import entries, response, changes
from backend.acquisition.producer import classify, vision
from backend.acquisition.container import cli
from backend.acquisition.sources import fetch, links
from backend.understanding.repository import Index
from backend.editing.framing import compose
from backend.editing.studio_score import arrange
from backend.motion.film import clean, check_story, compile_film

class Acquisition(unittest.TestCase):
    def test_consent_default_and_media_paths(self):
        r=Request(repo='example/tool')
        self.assertTrue(r.builder and r.container)
        self.assertFalse(r.external or r.vision)
        self.assertTrue(type(r)(repo=r.repo,builder=False).builder)
        with self.assertRaises(ValueError): Request(repo='example/tool',uploads=['../media'])
    def test_linked_input_and_output(self):
        from backend.acquisition.examples import examples
        facts={str(i):dict(kind='doc',file='readme',line=i,text=s) for i,s in enumerate(['fmt(10);',"//=> 'ten'",'>>> sum([2, 3])','5'],1)}
        results=examples(facts)
        self.assertEqual([(r['input'],r['output']) for r in results.values()],[('fmt(10)','ten'),('sum([2, 3])','5')])
        data=dict(examples=results,evidence={'1':'fmt(10)'},media={},brief=dict(proof=[],length=15))
        rows,_=check_story(dict(ending='clear',shots=[dict(kind='change',example='X1',a='made up',b='wrong')]),data)
        self.assertEqual((rows[0]['a'],rows[0]['b']),('fmt(10)','ten'))
    def test_no_silent_fallback_to_external_vision(self):
        with patch('httpx.post') as post:
            self.assertIsNone(vision(SimpleNamespace(q={},config={}),[],''))
            self.assertIsNone(vision(SimpleNamespace(q={'vision':True},config={}),[],''))
            post.assert_not_called()
    def test_avoid_mistaking_installation_for_benefit(self):
        self.assertEqual(classify(dict(regions=[{'text':'App-Level Tokens'}])),'setup')
        self.assertEqual(classify(dict(path='docs/architecture.svg')),'diagram')
        self.assertEqual(classify(dict(kind='runtime')),'session')
    def test_links(self):
        rows=['[Demo](https://public.example/demo)','https://sample.example/shields.io/a.png','https://media.example/preview.mp4','https://example.org/a.png?token=abc']
        got=links(SimpleNamespace(repo='a/b',readme='README',paths=[],lines=lambda _:rows))
        self.assertEqual([x[0] for x in got],['page','file'])
    def test_web_scope(self):
        for u in ['file:///secret','http://localhost','https://127.0.0.1','https://169.254.169.254','https://user:password@host/','https://10.0.0.1']:
            with self.assertRaises(ValueError):fetch(u)
    def test_bundled_scripts_for_runtime_only(self):
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w') as z:
            for fn in ('index.html','demo/vendor.min.js','tests/index.html','api/password.min.js','.env'):
                z.writestr('project/'+fn,'text')
        idx=Index('a/b','head',stream)
        try:
            self.assertEqual(entries(idx),['index.html'])
            self.assertNotIn('demo/vendor.min.js',idx.paths)
            self.assertEqual(response(idx,'/demo/vendor.min.js')['body'],b'text')
            for bad in ('/api/password.min.js','/.env','/%2e%2e/index.html','/missing.js'):
                self.assertIsNone(response(idx,bad))
        finally:idx.close()
    def test_container_absence_is_explicit(self):
        with patch('shutil.which',return_value=None):
            with self.assertRaisesRegex(ValueError,'Docker'):cli(None,None,None)
    def test_no_response_not_proof(self):
        def frame(box=None):
            im=Image.new('L',(1440,900),'white')
            if box:ImageDraw.Draw(im).rectangle(box,fill='black')
            p=io.BytesIO();im.save(p,'PNG');return p.getvalue()
        action=[dict(op='fill',box=[100,100,350,60])]
        with self.assertRaisesRegex(ValueError,'输入框'):changes([frame(),frame((111,110,177,130))],action)
        result,area=changes([frame(),frame((100,190,200,290))],action)
        self.assertAlmostEqual(result[0],150/1440,places=2)
    def test_different_compositions_follow_geometry(self):
        def lens(box,b):
            return compose(dict(actions=[dict(op='fill',i=0,box=box)],actionBox=b))[0]
        self.assertEqual(lens([8,8,1050,23],[.13,.19,.15,.16]),'split')
        self.assertEqual(lens([235,220,333,36],[.27,.32,.19,.08]),'field')
        self.assertIsNone(compose(dict(actions=[])))

class Direction(unittest.TestCase):
    def test_line_breaks_and_data(self):
        self.assertEqual(clean('a    b\ncd',50),'a    b\ncd')
        self.assertEqual(clean('sk-'+'a'*20,50),'')
    def test_actual_session_drives_edit(self):
        data=dict(brief=dict(length=15,proof=['proof']),media={'asset0.img':dict(kind='session',visible='result',proof=[0],anchors={},operations=[{'op':'enter'}],seconds=3)},evidence={})
        for start in ('live','reveal'):
            rows,issues=check_story(dict(opening=start,shots=[],ending='quick results'),data)
            self.assertFalse(issues)
            self.assertEqual(rows[0]['segment'],'reveal' if start=='reveal' else 'action')
            self.assertEqual(rows[-1]['segment'],'result')
    def test_wrong_asset_never_in_timeline(self):
        data=dict(brief=dict(length=15,proof=[]),media={},evidence={})
        rows,issues=check_story(dict(shots=[dict(kind='screen',asset='bad.img')],ending='ok'),data)
        self.assertFalse(rows)
        self.assertTrue(issues)
    def test_beat_timing_and_refusal(self):
        a=dict(name='asset0.img',kind='runtime',footage=dict(duration=3.2,times=[0,.82,1.02]),actions=[dict(op='enter')])
        r=dict(kind='screen',segment='action',seconds=3.2,a='',b='',asset=a['name'],proof=0,why='commit',phase='action',source='',targets=[])
        p=dict(intent=dict(scenes=[r],story='a',ending='b'),art=dict(arrangement='breaks'),flags=[])
        j=dict(production=dict(usable=[]),request=dict(seconds=15,fps=30),repo=dict(media=[a],name='t'),brief=dict(promise='p'))
        with self.assertRaises(ValueError):compile_film(j,p)
        j['production']['usable'].append(a['name'])
        plan=compile_film(j,p)
        self.assertEqual(plan['shots'][-1]['end'],15)
        self.assertTrue(any(e['action']=='ping' for e in plan['events']))
        self.assertEqual(plan['studio']['arrangement'],'breaks')
    def test_sound_orchestration_changes_audio(self):
        p=dict(soundtrack='Pivot',shots=[dict(start=i*2,end=i*2+2,energy=.65,device='screen') for i in range(3)])
        with tempfile.TemporaryDirectory() as d:
            waves=[]
            for form in ('chamber','ambient','breaks','pulse'):
                path=Path(d)/'test.wav'
                arrange(dict(p,studio=dict(arrangement=form)),6,path)
                with wave.open(str(path)) as f:
                    a=np.frombuffer(f.readframes(f.getnframes()),'<i2').astype(float)/32768
                    self.assertGreater(a.std(),.04)
                    waves.append(a)
            for i,a in enumerate(waves):
                for b in waves[:i]:self.assertGreater((a-b).std(),.02)
