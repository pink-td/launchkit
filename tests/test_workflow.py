import unittest,zipfile,tempfile,threading,os
from pathlib import Path
from backend.core import *
from backend.understanding.repository import Index
from backend.understanding.agents import assignment,verify_study
from backend.direction.plan import compile_plan
from backend.direction.conform import conform
from backend.providers import provider
from types import SimpleNamespace
def shot(mode='result',name="产品完成"):
    return dict(visual=mode,items=['a','b'],headline=name,features=['F1'])
def film():return dict(hook='校验提交',closing='获取数据',shots=[shot(x,x+'x') for x in ['code','compare','result']])
def job():
    return dict(request=Request(repo='demo/abc',seconds=15).model_dump(),repo=dict(media=[],facts=[]),brief={'checks':[],'features':[],'hero':['F1'],'support':[],'capabilities':{'F1':{'refs':['E1'],'title':'功能'}}})
class Workflow(unittest.TestCase):
    def test_public_only(self):
        self.assertEqual(owner('https://github.com/one/two.git'),'one/two')
        for p in ['../folder','file:///foo','github.com/a/b/tree/main','user/repo?xx','a/..','https://github.com@localhost/secret']:
            with self.assertRaises(ValueError):owner(p)
    def test_index(self):
        with tempfile.TemporaryDirectory() as d:
            z=Path(d)/'r.zip'
            with zipfile.ZipFile(z,'w') as f:
                f.writestr('repo/README.md','# Public\nMakes widgets')
                f.writestr('repo/worker.py','def deliver(item):\n    return client.send(item)\n')
                f.writestr('repo/.env','SECRET=do_not_read')
                f.writestr('repo/../escape.py','import os')
            i=Index('o/r','fake',z)
            try:
                self.assertEqual(len(i.files),2)
                self.assertFalse(i.lines('../../private'))
                self.assertIn('client.send',str(i.tool(dict(tool='function',path='worker.py',query='deliver'))))
                self.assertIn('client.send',str(i.tool(dict(tool='callers',query='send'))))
                self.assertFalse(i.tool(dict(tool='shell',query='echo')))
                self.assertTrue(verify_study(dict(journey=[dict(refs=['E99999'])],technical=[],features=[]),i))
            finally:i.close()
    def test_assignment(self):
        self.assertTrue(assignment(dict(hero=['F1'],support=['F1'],omit={}),{'F1':{}}))
        self.assertTrue(assignment(dict(hero=['F1'],support=[],omit={}),{'F1':{},'F2':{}}))
    def test_timing(self):
        for d,n in [(15,3),(30,6),(45,9),(60,12)]:
            for t in BPM:
                j=job();j['request'].update(seconds=d,track=t)
                f=film();f['shots']=[shot(['code','result','sequence'][i%3],'scene'+str(i)) for i in range(n)]
                p=compile_plan(f,j)
                self.assertTrue(all(0<s['start']<s['end']<d for s in p['shots']))
                self.assertEqual(p['bpm'],BPM[t])
                self.assertTrue(all(x['end']==y['start'] for x,y in zip(p['shots'],p['shots'][1:])))
    def test_unknown_asset(self):
        f=film();f['shots'][0]=shot('capture')
        with self.assertRaises(ValueError):compile_plan(f,job())
    def test_no_fake_message(self):
        f=film();f['shots'].append(shot('channels','channels'));j=job()
        j['plan']=compile_plan(f,j)
        with tempfile.TemporaryDirectory() as d:
            r=SimpleNamespace(path=Path(d),j=j,q=j['request'],log=lambda x:None)
            self.assertNotIn('channels',[s['visual'] for s in conform(r)['shots']])
    def test_bad_ref(self):
        f=film();f['shots'][0]['features']=['F9']
        with self.assertRaises(ValueError):compile_plan(f,job())
    def test_optional_marketing(self):
        c=dict(PRODUCT_MODEL='a',PRODUCT_API_KEY='key',PRODUCT_BASE_URL='https://example.org')
        self.assertEqual(provider(c,'MARKETING'),provider(c,'PRODUCT'))
    def test_alt_tracks(self):
        p=compile_plan({**film(),'userEdit':True,'soundtrack':'keys'},job())
        self.assertEqual(p['bpm'],84)
    def test_language(self):
        with self.assertRaises(ValueError):Request(repo='a/b',seconds=16)
    def test_no_commands(self):
        from backend.direction.plan import Scene
        with self.assertRaises(ValueError):Scene(**shot('execute'))
if __name__=='__main__':unittest.main()
