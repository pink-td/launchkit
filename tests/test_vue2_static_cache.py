"""Independent official Vue cache/registry wiring. Offline tests use owned bytes."""
from __future__ import annotations
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.parse import urlsplit
from unittest import TestCase,main
from unittest.mock import patch,Mock
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/".runtime")]
from backend.repo_shape import inspect
from tools import locked_cdn_fetch as F,registry_prepare as G
from tools import vue2_static_cache as C,vue2_static_precompile as V
from tools.locked_cdn_assets import Refuse


HTML=("<!doctype html><html><head><script src=\""+V.DECLARED+"\"></script></head><body>"
      "<div id=app><h1>{{title}}</h1></div><script>var app=new Vue({el:'#app',"
      "data:{title:'Owned fixture'}});</script></body></html>").encode()
REV="1"*40
REPO="owned/fixture"


class Cache(TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory(prefix="test-exact-vue-",dir=ROOT/"workbench")
        self.addCleanup(td.cleanup)
        self.dir=Path(td.name)
        self.assets={name:("owned "+name).encode() for name in V.PACKAGES}
        fake={n:tuple(row[:-1])+(sha256(self.assets[n]).hexdigest(),) for n,row in V.PACKAGES.items()}
        for p in (patch.object(F,"CACHE",self.dir),patch.dict(V.PACKAGES,fake,clear=True),patch.object(C,"enough_for")):
            p.start();self.addCleanup(p.stop)

    def zip(self,raw=HTML,entry="index.html"):
        path=self.dir/"owned-input.zip"
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("fixture-"+REV+"/"+entry,raw)
        return path

    def test_atomic_publish_checked_read_and_no_arbitrary_reuse(self):
        self.assertIsNone(C.cached())
        C._publish(self.assets)
        self.assertEqual(C.cached(),self.assets)
        original=C._cache().read_bytes()
        C._publish(self.assets)
        self.assertEqual(C._cache().read_bytes(),original)
        got=json.loads(original)
        got["files"]["he"]=base64.b64encode(b"foreign bytes").decode()
        C._cache().write_text(json.dumps(got),encoding="ascii")
        with self.assertRaisesRegex(V.Rejected,"digest_mismatch"):C.cached()
        self.assertEqual(len(list(self.dir.iterdir())),1)

    def test_exact_download_uses_fixed_addresses_no_queries_or_secrets(self):
        calls=[]
        def send(opener,url,budget,mimes,deadline):
            u=urlsplit(url)
            self.assertEqual((u.scheme,u.query,u.username,u.password),("https","",None,None))
            self.assertIn(u.netloc,("registry.npmjs.org","cdn.jsdelivr.net"))
            calls.append(url)
            if url==V.DECLARED:return self.assets["vue"]
            choices=V.registry_requests()
            for n,m in choices.items():
                if url==m["metadata"]:return json.dumps({"name":n}).encode()
                if url==m["archive"]:return ("raw "+n).encode()
            self.fail("unexpected fixed request")
        def member(name,metadata,raw):
            self.assertEqual(metadata,{"name":name})
            self.assertEqual(raw,("raw "+name).encode())
            return self.assets[name]
        with patch.object(F,"_bounded",side_effect=send),patch.object(V,"verified_member",side_effect=member):
            self.assertEqual(C._download(time.monotonic()+3),self.assets)
        self.assertEqual(len(calls),9)
        self.assertEqual(calls[-1],V.DECLARED)

    def test_mismatch_or_network_failure_does_not_publish(self):
        # Independent fake plan isolates registry-cache behavior from AST fixtures.
        ready=Mock(source_sha256="1"*64,template="<div>Owned</div>",root="app")
        with patch.object(V,"plan",return_value=ready),patch.object(C,"_download",side_effect=Refuse(
                "official_cdnjs_transport_unavailable")):
            with self.assertRaises(Refuse):C.prepare_original(HTML,deadline=time.monotonic()+3)
        self.assertIsNone(C.cached())
        with patch.object(V,"plan",side_effect=V.Rejected("vue_ambiguous_root")),patch.object(C,"_download") as download:
            with self.assertRaises(V.Rejected):C.prepare_original(HTML,deadline=time.monotonic()+3)
            download.assert_not_called()
        self.assertIsNone(C.cached())

    def test_registry_keeps_prepared_separate_from_running(self):
        path=self.zip()
        r=inspect(path,REPO,REV)
        self.assertTrue(r["possibleExactVue2"])
        prepare=dict(schema=V.PROFILE,state="official-dependencies-ready-for-isolated-compile",compiled=False,
                     installedPackages=False,openedApplication=False,ranRepositoryCode=False)
        with patch.object(G,"allowed_archive",return_value=True),patch.object(G.vue_cache,"prepare_original",return_value=prepare):
            out=G.run(path,REPO,REV,sha256(path.read_bytes()).hexdigest())
        item=out["attempts"][0]
        self.assertEqual(item["status"],"prepared")
        self.assertFalse(item["officialVuePreparation"]["openedApplication"])
        self.assertFalse(item["officialVuePreparation"]["compiled"])

    def test_other_or_comment_or_nested_version_does_not_prefetch(self):
        for idx,(raw,entry) in enumerate((
            (HTML.replace(b"2.6.14",b"2.5.16"),"index.html"),
            (HTML.replace(b'<script src=',b'<!-- <script src=',1).replace(b'></script></head>',b'></script> --></head>',1),"index.html"),
            (HTML,"views/index.html"),
        )):
            with self.subTest(i=idx):
                p=self.zip(raw,entry)
                self.assertFalse(inspect(p,REPO,REV)["possibleExactVue2"])
                with patch.object(G,"allowed_archive",return_value=True),patch.object(G.vue_cache,"prepare_original") as prep:
                    G.run(p,REPO,REV,sha256(p.read_bytes()).hexdigest())
                prep.assert_not_called()


if __name__=="__main__":
    main()
