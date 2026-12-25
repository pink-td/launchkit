import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest

from tools import blind_product_run as run

URL = 'https://github.com/sample-owner/sample-repo'
REPO = 'sample-owner/sample-repo'
DID = 'diag-'+'a'*18
RID = 'e'*16
SHA = 'b'*64
REV = 'c'*40
FREEZE = {'tag':'test-freeze','fingerprint':'d'*64}
BUILD = {'instance':'test-instance','launchBuildId':'0'*24,'productFingerprint':'d'*64,'busy':False}


class Stub:
    base = 'http://127.0.0.1:45439'

    def __init__(self, *, busy=False, bad_build=False, status='candidate'):
        self.build = dict(BUILD,busy=busy)
        if bad_build:
            self.build['productFingerprint']='9'*64
        self.doc = dict(id=DID,repo=REPO,sourceRefKind='default',revision=REV,status=status,
                        stage='delivery',sourceClass='public-github',singleActionVerified=True,
                        filmPass=True,archiveSha256=SHA,nativeCandidate=RID,filmSha256=SHA)
        self.meta = dict(provenance='native-github-single-session',source=DID,revision=REV,
                         archiveSha256=SHA,technicalCandidate=True,automaticFirstPass=True,
                         duration=15,sha256=SHA,cut={'nativeDecodedChecks':[1,2,3,4]})

    def json(self,path):
        if path=='/api/launch/build':
            return self.build
        if path=='/diagnosis/'+DID+'/receipt.json':
            return self.doc
        if path=='/api/launch/'+DID:
            return dict(current=self.doc,busy=False)
        if path=='/review-media/'+RID+'/review.json':
            return self.meta
        raise AssertionError(path)

    def video_hash(self,rid):
        return self.meta['sha256']


class HomeLedger(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.out=self.root/'blind.json'
        self.clicks=0

    def click(self,base,url,reserve):
        self.assertEqual(url,URL)
        reserve()
        self.clicks+=1
        self.assertEqual(json.loads(self.out.read_text())['status'],'submission_unknown')
        return DID

    def go(self,http,click=None,timeout=5):
        return run.run_home_once(out=self.out,registered='blind-example-preregistration.json',
            freeze=FREEZE,url=URL,repo=REPO,slot='01',http=http,click=click or self.click,
            verify=lambda:None,instance='test-instance',timeout=timeout,pause=lambda _:None)

    def test_technical_is_not_sample_quality_and_no_overwrite(self):
        result=self.go(Stub())
        self.assertEqual(result['revision'],REV)
        self.assertTrue(result['technicalPass'])
        self.assertEqual(result['sampleQuality'],'pending_independent_review')
        self.assertFalse(result['fullPass'])
        self.assertEqual(json.loads(self.out.read_text()),result)
        with self.assertRaises(FileExistsError):
            self.go(Stub())
        self.assertEqual(self.clicks,1)

    def test_ambiguous_submission_stays_unknown_with_single_click(self):
        def unknown(*args):
            self.click(*args)
            raise TimeoutError
        result=self.go(Stub(),unknown)
        self.assertEqual(result['status'],'submission_unknown')
        self.assertIsNone(result['id'])
        self.assertEqual(self.clicks,1)

    def test_busy_fingerprint_timeout_and_failed_native_receipt_keep_slots(self):
        for i,(stub,limit,want,clicks) in enumerate(((Stub(busy=True),5,'blocked',0),
                (Stub(bad_build=True),5,'blocked',0),(Stub(),0,'timed_out',1),
                (Stub(status='failed'),5,'failed',1))):
            with self.subTest(want=want,i=i):
                self.out=self.root/f'case-{i}.json'
                self.clicks=0
                result=self.go(stub,timeout=limit)
                self.assertEqual(result['status'],want)
                self.assertFalse(result['technicalPass'])
                self.assertEqual(self.clicks,clicks)
                self.assertEqual(json.loads(self.out.read_text()),result)

    def test_terminal_receipt_is_not_final_while_home_reports_same_job_busy(self):
        class Deferred(Stub):
            polls=0
            def json(self,path):
                if path=='/api/launch/'+DID:
                    self.polls+=1
                    if self.polls==1:
                        view=dict(self.doc)
                        self.doc.update(status='failed',reason='confirmed_worker_outcome',stage='editor')
                        return dict(current=view,busy=True)
                    if self.polls==2:
                        return dict(current=dict(self.doc,stage='build'),busy=False)
                return super().json(path)
        stub=Deferred()
        row=self.go(stub)
        self.assertEqual(stub.polls,3)
        self.assertEqual(self.clicks,1)
        self.assertEqual(row['reason'],'confirmed_worker_outcome')
        self.assertEqual(row['stages'],['delivery','editor'])
        self.assertFalse(row['technicalPass'])

    def test_home_status_cannot_belong_to_another_job(self):
        class Other(Stub):
            def json(self,path):
                if path=='/api/launch/'+DID:
                    return dict(current=dict(self.doc,id='diag-'+'f'*18),busy=False)
                return super().json(path)
        row=self.go(Other())
        self.assertEqual(row['reason'],'home_job_status_does_not_match_reserved_case')
        self.assertFalse(row['technicalPass'])
        self.assertEqual(self.clicks,1)

    def test_root_registration_and_independent_base(self):
        self.assertEqual(run.root_link(URL),REPO)
        for url in (URL+'/tree/main',URL+'/commit/'+REV,URL+'?x=1'):
            with self.assertRaises(run.HomeBlocked):
                run.root_link(url)
        for base in ('http://127.0.0.1:44328','http://127.0.0.1:4328','https://example.test:4567'):
            with self.assertRaises(run.HomeBlocked):
                run.home_base(base)
        cases=[dict(slot=slot,repo=REPO if i==0 else f'someone/repo-{i}',sourceRefKind='default')
               for i,slot in enumerate(run.HOME_SLOTS)]
        reg=self.root/'blind-example-preregistration.json'
        reg.write_text(json.dumps(dict(freeze=FREEZE['tag'],fingerprint=FREEZE['fingerprint'],cases=cases)))
        self.assertEqual(reg.name,run.registered_home(self.root,FREEZE,'01',REPO))
        cases[9]['repo']=REPO
        reg.write_text(json.dumps(dict(freeze=FREEZE['tag'],fingerprint=FREEZE['fingerprint'],cases=cases)))
        with self.assertRaises(run.HomeBlocked):
            run.registered_home(self.root,FREEZE,'01',REPO)


class AuthoredBrowserFixture(unittest.TestCase):
    def test_real_edge_click_uses_only_root_url_and_acceptance_response(self):
        seen=[]
        html=b"""<!doctype html><html><body><form id="launch-form">
        <input id="launch-url"><textarea id="launch-prompt"></textarea>
        <button id="launch-start">Start</button></form><script>
        document.querySelector('form').onsubmit = async e => {e.preventDefault();
          let data={url:document.querySelector('#launch-url').value};
          await fetch('/api/launch',{method:'POST',headers:{'content-type':'application/json'},
                                    body:JSON.stringify(data)});
          await fetch('/api/launch',{method:'POST',headers:{'content-type':'application/json'},
                                    body:JSON.stringify(data)});
        };</script></body></html>"""
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_GET(self):
                self.send_response(200)
                self.send_header('Content-Type','text/html')
                self.end_headers()
                self.wfile.write(html)
            def do_POST(self):
                data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                seen.append((self.path,data))
                self.send_response(202)
                self.send_header('Content-Type','application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'id':DID}).encode())
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as host:
            thread=threading.Thread(target=host.serve_forever,daemon=True)
            thread.start()
            clicks=[]
            try:
                base='http://127.0.0.1:'+str(host.server_port)
                self.assertEqual(run.click_home_once(base,URL,lambda:clicks.append('clicked')),DID)
            finally:
                host.shutdown()
                thread.join()
        self.assertEqual(seen,[('/api/launch',{'url':URL})])
        self.assertEqual(clicks,['clicked'])


if __name__=='__main__':
    unittest.main()
