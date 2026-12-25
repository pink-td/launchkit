"""Portable tests for exact public tree provenance, without making a network request."""
from io import BytesIO
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tools import compact_github_browser_source as C

REPO="fresh/sample"
REV="a"*40
TREE="b"*40
ROOT=C.API+REPO+"/git/"


def model(path,data):
    return dict(path=path,mode="100644",type="blob",size=len(data),sha=C.blob_id(data))


class Reply(BytesIO):
    status=200
    headers={"Content-Encoding":"identity"}
    def __init__(self,url,data):
        super().__init__(data)
        self.url=url
    def geturl(self):
        return self.url


class CompactBrowserSource(unittest.TestCase):
    def setUp(self):
        self.index=b'<!DOCTYPE html><script src="app.js"></script>'
        self.app=b'document.title="Demo";'
        self.tree=[
            model("index.html",self.index),model("app.js",self.app),
            dict(path="big.jpg",mode="100644",type="blob",size=4000000,sha="c"*40),
            model("assets/song.mp3",b""),
            dict(path="alias.js",mode="120000",type="blob",size=20,sha="abc"*13+"a"),
            model("tests/host.js",b"never read")
        ]
        self.used=[]
        self.urls={
            ROOT+"commits/"+REV:self.encode(dict(sha=REV,tree={"sha":TREE})),
            ROOT+"trees/"+TREE+"?recursive=1":self.encode(dict(sha=TREE,truncated=False,tree=self.tree)),
            C.RAW+REPO+"/"+REV+"/index.html":self.index,
            C.RAW+REPO+"/"+REV+"/app.js":self.app,
        }

    @staticmethod
    def encode(obj):
        return json.dumps(obj).encode()

    def fetch(self,req,timeout):
        self.assertEqual(req.get_method(),"GET")
        self.assertNotIn("Authorization",req.headers)
        self.used.append(req.full_url)
        return Reply(req.full_url,self.urls[req.full_url])

    def test_only_bound_small_bytes_and_reproducible_projection(self):
        a,h=C.acquire(REPO,REV,opener=self.fetch)
        with ZipFile(BytesIO(a)) as z:
            self.assertEqual(set(z.namelist()),{"sample-"+REV+"/"+n for n in ("index.html","app.js")})
            self.assertEqual(z.read("sample-"+REV+"/app.js"),self.app)
        self.assertEqual(len(self.used),4)
        self.assertEqual((a,h),C.acquire(REPO,REV,opener=self.fetch))
        self.assertEqual(h["verifiedGitTree"],TREE)
        self.assertFalse(h["fullRepositoryArchive"])
        self.assertFalse(h["hostExecutedProjectCode"])

    def test_bad_commit_or_incomplete_server_listing_stops_before_bytes(self):
        self.urls[ROOT+"commits/"+REV]=self.encode(dict(sha="c"*40,tree={"sha":TREE}))
        with self.assertRaisesRegex(ValueError,"compact_commit_tree_mismatch"):
            C.acquire(REPO,REV,opener=self.fetch)
        self.assertEqual(len(self.used),1)
        self.urls[ROOT+"commits/"+REV]=self.encode(dict(sha=REV,tree={"sha":TREE}))
        self.urls[ROOT+"trees/"+TREE+"?recursive=1"]=self.encode(dict(sha=TREE,truncated=True,tree=self.tree))
        with self.assertRaisesRegex(ValueError,"compact_commit_tree_mismatch"):
            C.acquire(REPO,REV,opener=self.fetch)

    def test_wrong_bytes_fail_even_when_size_is_same(self):
        self.urls[C.RAW+REPO+"/"+REV+"/app.js"]=self.app.replace(b"Demo",b"Faux")
        with self.assertRaisesRegex(ValueError,"compact_original_member_digest_mismatch"):
            C.acquire(REPO,REV,opener=self.fetch)

    def test_path_collision_or_missing_core_refuses(self):
        with self.assertRaisesRegex(ValueError,"compact_ambiguous_member_case"):
            C.select_tree([*self.tree,model("INDEX.HTML",self.index)])
        with self.assertRaisesRegex(ValueError,"compact_no_root_browser_entry"):
            C.select_tree([model("../../index.html",self.index),model("a.css",b"body{}")])

    def test_only_exact_still_omission_before_action_and_never_as_content(self):
        _,m=C.acquire(REPO,REV,opener=self.fetch)
        self.assertEqual(m["omittedLargeStillImages"],[dict(path="big.jpg",bytes=4000000,gitBlob="c"*40)])
        opts=dict(paths={"big.jpg"},entry="index.html",requested="big.jpg",method="GET",
                  resource="image",main_frame=True,initial=True,previous=set())
        self.assertTrue(C.missing_initial_image(**opts))
        for invalid in (dict(requested="other.jpg"),dict(method="POST"),dict(resource="fetch"),
                        dict(resource="script"),dict(main_frame=False),dict(initial=False),
                        dict(entry="gallery.html"),dict(previous={"big.jpg"})):
            self.assertFalse(C.missing_initial_image(**{**opts,**invalid}),invalid)

    def test_rehash_and_receipt_cannot_call_projection_full_archive(self):
        data,m=C.acquire(REPO,REV,opener=self.fetch)
        with TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            p=root/(m["sourceArchiveSha256"]+".zip")
            p.write_bytes(data)
            self.assertEqual(C.verify_zip(p,m,REPO,REV,m["sourceArchiveSha256"]),m)
            task=dict(schema="studio/public-github-diagnosis/v1",id="diag-"+"e"*18,
                      sourceClass="public-github",sourceCoverage=C.COVERAGE,repo=REPO,revision=REV,
                      officialSource=m["commitMetadata"],compactTree=m,archiveSha256=m["sourceArchiveSha256"],
                      archiveName=p.name)
            where=root/"workbench"/"diagnoses"
            where.mkdir(parents=True)
            record=where/(task["id"]+".json")
            record.write_text(json.dumps(task),encoding="utf8")
            self.assertEqual(C.scope_for_worker(root,task["id"],p,REPO,REV,m["sourceArchiveSha256"]),m)
            for alternate in (dict(archiveName="elsewhere.zip"),dict(sourceClass="synthetic-local-fixture"),
                              dict(officialSource=C.API+"elsewhere"),dict(repo="elsewhere/project")):
                record.write_text(json.dumps({**task,**alternate}),encoding="utf8")
                with self.assertRaises(C.Refused):
                    C.scope_for_worker(root,task["id"],p,REPO,REV,m["sourceArchiveSha256"])
            for altered in ({**m,"fullRepositoryArchive":True},{**m,"verifiedGitTree":"f"*40}):
                with self.assertRaises(C.Refused):C.verify_zip(p,altered,REPO,REV,m["sourceArchiveSha256"])
            claims=deepcopy(m)
            claims["omittedLargeStillImages"][0]["path"]="app.js"
            with self.assertRaises(C.Refused):C.verify_zip(p,claims,REPO,REV,m["sourceArchiveSha256"])
            p.write_bytes(data[:-1]+b"!") # Same length is not the same archive.
            with self.assertRaisesRegex(C.Refused,"compact_archive_digest_mismatch"):
                C.verify_zip(p,m,REPO,REV,m["sourceArchiveSha256"])

    def test_git_direct_fetch_never_reads_large_or_music_bytes(self):
        from tools import public_git_browser_tree as git
        endpoint="https://github.com/"+REPO+".git/git-upload-pack"
        tracked=[{k:v for k,v in it.items() if k!="size"} for it in self.tree]
        raw_base=C.RAW+REPO+"/"+REV+"/"
        logs=[]
        def request(req,timeout):
            logs.append((req.method,req.full_url))
            if req.method=="HEAD" and req.full_url==raw_base+"big.jpg":
                reply=Reply(req.full_url,b"")
                reply.headers={**reply.headers,"Content-Length":str(4000000)}
                return reply
            return self.fetch(req,timeout)
        with patch.object(git,"read_tree",return_value=(TREE,tracked,endpoint,"f"*40)):
            data,proof=C.acquire_git(REPO,REV,opener=request)
        self.assertEqual(proof["metadataTransport"],git.TRANSPORT)
        self.assertTrue(proof["commitTreeObjectsVerified"])
        self.assertEqual(proof["commitMetadata"],endpoint)
        self.assertEqual(proof["omittedLargeStillImages"],[dict(path="big.jpg",bytes=4000000,gitBlob="c"*40)])
        self.assertEqual(set(logs),{("GET",raw_base+"app.js"),("GET",raw_base+"index.html"),("HEAD",raw_base+"big.jpg")})
        self.assertEqual(data,C.acquire(REPO,REV,opener=self.fetch)[0])
        with self.assertRaises(C.Refused):
            C.validate({**proof,"commitMetadata":"https://api.github.com/other"},REPO,REV,proof["sourceArchiveSha256"])

    def test_redirected_or_embedded_media_not_admitted(self):
        with self.assertRaisesRegex(ValueError,"compact_official_origin_changed"):
            C.acquire(REPO,REV,opener=lambda req,timeout:Reply("https://outside.invalid/",b"other"))
        bad=b'document.title="data:audio/mp3;base64,xx";'
        self.tree[1]=model("app.js",bad)
        self.urls[ROOT+"trees/"+TREE+"?recursive=1"]=self.encode(dict(sha=TREE,truncated=False,tree=self.tree))
        self.urls[C.RAW+REPO+"/"+REV+"/app.js"]=bad
        with self.assertRaisesRegex(ValueError,"compact_embedded_media_not_admitted"):
            C.acquire(REPO,REV,opener=self.fetch)

if __name__=="__main__":
    unittest.main()
