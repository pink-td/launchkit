import sys, unittest, json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import studio, report, live, packages, campaign, trial
from source import save,sha
from PIL import Image

class Boundaries(unittest.TestCase):
    def test_resume_gate(self):
        from resume_batch import StopGate,interrupted,BillingPause
        self.assertFalse(interrupted(dict(end='done',error='KVM issue')))
        self.assertTrue(interrupted(dict(end='done',error='402 Payment Required')))
        self.assertTrue(interrupted({}))
        g=StopGate()
        g.observe(Mock(status_code=200))
        g.check(None)
        with self.assertRaises(BillingPause):g.observe(Mock(status_code=402))
        with self.assertRaises(BillingPause):g.check(None)

    def test_public_input(self):
        self.assertEqual(studio.parse_repo('https://github.com/acme/demo.git/'),'acme/demo')
        for url in ['http://github.com/a/b','https://github.com.evil/a/b','https://github.com/o/a/p',
                'https://github.com/u/..','https://github.com/u/q?x=y','file:///x','https://token@github.com/o/p']:
            with self.assertRaises(ValueError): studio.parse_repo(url)

    def test_registry_paths(self):
        self.assertEqual(packages.target('/npm/@foo%2fbar'),'https://registry.npmjs.org/@foo%2fbar')
        self.assertEqual(packages.target('/simple/demo/'),'https://pypi.org/simple/demo/')
        for bad in ('/npm/../x','/npm/%2e%2e/x','/npm/package?url=//example.org','/simple/a/b/','//example.org','/npm/pkg%0A'):
            with self.assertRaises(ValueError):packages.target(bad)

    def test_manifest(self):
        self.assertEqual(len({r[1].casefold() for r in trial.listing('cohort')}),100)
        self.assertIn('vm/guest.py',campaign.fingerprint())

    def test_room_actions(self):
        r=live.Room()
        r.key='t';r.vm=Mock();r.vm.rpc.return_value=dict(frame='sample',url='http://127.0.0.1:8080/',controls='4 button example')
        r.demo=[[dict(op='click',id=4)]]
        for invalid in [[dict(op='open',url='http://localhost')],[dict(op='click',id=4)]]:
            with self.assertRaises(ValueError):r.interact('t',invalid)
        with self.assertRaises(ValueError):r.advance('other')
        r.interact('t',[]);self.assertEqual(r.get()['remaining'],1)
        r.advance('t');self.assertEqual(r.get()['remaining'],0)
        r.demo=[[dict(op='fill')]]
        r.interact('t',[dict(op='click',x=20,y=30)])
        self.assertEqual(r.get()['remaining'],0)

    def test_evidence(self):
        with TemporaryDirectory() as d,patch.object(report,'DATA',Path(d)):
            f=Path(d)/'tests/local/001';f.mkdir(parents=True)
            frames=[]
            for i in [0,1]:
                p=f/f'frame-{i:02}.jpg'
                Image.new('RGB',(1366,820),(i*50,0,0)).save(p)
                frames.append(dict(file=p.name,hash=sha(p),delta=i,act=bool(i),visible=True))
            calls=[dict(role=role,model='deepseek-flash',tokens=42) for role in ('engineer','review')]
            x=dict(index=1,category='local',repo='org/example',stage='complete',prompt='',end='done',calls=calls,
                frames=frames,finish=dict(blocked=False),review=dict(app=True,passed=True,sample=False,evidence='</script>'),
                level=5,tools=[])
            save(f/'result.json',x);report.publish()
            self.assertTrue(report.records()[0]['verified'])
            self.assertNotIn('"note": "</script>',(Path(d)/'index.html').read_text('utf8'))
            for change in (dict(prompt='directed'),dict(finish=dict(blocked=True)),dict(calls=calls[:1]),
                           dict(review=dict(app=True,passed=False)),dict(level=4)):
                save(f/'result.json',{**x,**change})
                self.assertFalse(report.records()[0]['verified'])
            p.write_bytes(b'corrupt')
            with self.assertRaises((AssertionError,ValueError)):report.records()

if __name__=='__main__':unittest.main()
