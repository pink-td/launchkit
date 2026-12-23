import io,tempfile,unittest,zipfile
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
import httpx
from backend.understanding import github as g
from backend.core import Cancelled

SHA='a'*40
def archive(commit=SHA):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as z:
        z.comment=commit.encode()
        z.writestr('public-HEAD/README.md','# Project\nA sample repository')
    return stream.getvalue()
def rate():
    r=httpx.Response(403,headers={'x-ratelimit-remaining':'0'},request=httpx.Request("GET","https://api.github.com/repos/o/r/commits/HEAD"))
    return httpx.HTTPStatusError('limited',request=r.request,response=r)
class ImportTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.memo={};self.logs=[];self.urls=[]
        self.run=SimpleNamespace(q=dict(repo='o/r'),log=self.logs.append,check=lambda:None)
        def mem(k,data=None):
            if data is None:return self.memo.get(k)
            self.memo[k]=data
        self.enterContext(patch.object(g,'CACHE',self.root))
        self.enterContext(patch.object(g,'cached',mem))
    def acquire(self,values):
        def get(url,*args,**kwargs):
            self.urls.append(url)
            value=values.pop(0)
            if isinstance(value,Exception):raise value
            if 'sink' in kwargs:kwargs['sink'].write(value)
            else:return value
        with patch.object(g,'public_get',get):
            idx=g.acquire(self.run)
            self.addCleanup(idx.close)
            return idx
    def test_new_repository_no_rest(self):
        idx=self.acquire([archive()])
        self.assertEqual(idx.ref,SHA)
        self.assertEqual(self.urls,['https://codeload.github.com/o/r/zip/HEAD'])
        self.assertEqual(idx.lines('README.md')[0],'# Project')
    def test_quota_web_pinned_archive(self):
        idx=self.acquire([httpx.ReadTimeout('slow'),rate(),('{"currentOid":"'+SHA+'"}').encode(),archive()])
        self.assertEqual(idx.ref,SHA)
        self.assertIn('限流',' '.join(self.logs))
        self.assertTrue(self.urls[-1].endswith(SHA))
    def test_broken_zip_partial_removed(self):
        with self.assertRaisesRegex(ValueError,'完整 ZIP'):
            self.acquire([b'invalid',rate(),httpx.ReadTimeout('slow')])
        self.assertFalse(list(self.root.rglob('*.partial')))
        self.assertNotIn('latest:o/r',self.memo)
    def test_wrong_commit(self):
        with self.assertRaisesRegex(ValueError,'不一致'):
            with patch.object(g,'public_get',lambda *a,**kw:kw['sink'].write(archive('b'*40))):
                g.snapshot(self.run,'o/r',SHA)
        self.assertFalse(list(self.root.rglob('repo.zip')))
    def test_quota_uses_current_page(self):
        self.acquire([archive()]).close()
        self.acquire([rate(),('{"currentOid":"'+SHA+'"}').encode()]).close()
        self.assertEqual(len(self.urls),3)
    def test_cache_corrupt_refetch(self):
        self.acquire([archive()]).close()
        (self.root/'o/r'/SHA/'repo.zip').write_bytes(b'bad')
        self.assertEqual(self.acquire([('{"sha":"'+SHA+'"}').encode(),archive()]).ref,SHA)
    def test_download_progress(self):
        from contextlib import nullcontext
        r=httpx.Response(200,request=httpx.Request("GET","https://codeload.github.com/o/r/zip/HEAD"),
                         headers={"Content-Length":"4"},content=b"data")
        updates=[]
        out=io.BytesIO()
        with patch.object(g.httpx,"stream",return_value=nullcontext(r)),patch.object(g.time,"monotonic",side_effect=[0,6,6]):
            g.public_get(str(r.url),10,sink=out,progress=lambda n,total:updates.append((n,total)))
        self.assertEqual(updates,[(4,4)])
        self.assertEqual(out.getvalue(),b"data")
    def test_parallel_import_shares_zip(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        entered,waiting=Event(),Event()
        def delayed(url,*args,**kwargs):
            self.urls.append(url)
            entered.set()
            self.assertTrue(waiting.wait(3))
            kwargs['sink'].write(archive())
        second=SimpleNamespace(q=self.run.q,check=self.run.check,log=lambda msg:waiting.set())
        with patch.object(g,'public_get',delayed),ThreadPoolExecutor(2) as pool:
            a=pool.submit(g.acquire,self.run)
            self.assertTrue(entered.wait(3))
            b=pool.submit(g.acquire,second)
            for future in (a,b):
                idx=future.result(timeout=4)
                self.addCleanup(idx.close)
                self.assertEqual(idx.ref,SHA)
            self.assertEqual(len(self.urls),1)
    def test_windows_cache_can_close(self):
        from backend import core
        with patch.object(core,'CACHE',self.root):
            core.cached('key','value')
            self.assertEqual(core.cached('key'),'value')
            (self.root/'index.db').unlink()
    def test_cancel(self):
        with self.assertRaises(Cancelled):self.acquire([Cancelled()])
        self.assertFalse(list(self.root.rglob('*.partial')))
    def test_cache_only_offline(self):
        self.acquire([archive()]).close()
        self.assertEqual(self.acquire([httpx.ReadTimeout('t')]*3).ref,SHA)
        self.run.q['refresh']=True
        with self.assertRaisesRegex(ValueError,'超时'):self.acquire([httpx.ReadTimeout('t')]*3)
    def test_invalid_path(self):
        self.run.q['repo']='o/../r'
        with self.assertRaises(ValueError):self.acquire([])
    def test_no_unpinned_sha(self):
        with self.assertRaisesRegex(ValueError,'无法核对 ZIP'):self.acquire([archive(''),rate(),httpx.ReadTimeout('t')])

