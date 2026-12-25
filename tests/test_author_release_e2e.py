"""Opt-in, no-network author-release path through the application HTTP entry.

The official source/release transport is synthetic. Build rejection, official
release selection logic, ZIP integrity/normalization, browser and native
replays are real. The ordinary mode halts before encoding; the separate
encode mode uses a private disposable shelf, never the user reel library.
"""
from contextlib import nullcontext
import io
import json
import os
from pathlib import Path
import re
from secrets import token_hex
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from zipfile import ZipFile

from fastapi.testclient import TestClient
from backend import api, github_trial as G, release_preview as RP, evidence_reel as E
from backend.evidence_reel import sha
from tools.job_storage import archive_dir, job_dir
from tools.preview_contract import selected


HTML = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Example Grid Studio</title><meta name=description content="Explore local tabular data, then order the same records by their measured values.">
<style>body{font:22px Segoe UI;background:#edf2ed;color:#193c37}main{max-width:860px;margin:60px auto}h1{font-size:50px}input,button{font:inherit;margin:10px 14px 10px 0}table{margin:15px 0;border-collapse:collapse;font-size:30px;width:100%;background:#fdfdf6}td,th{padding:8px 12px;text-align:left;border-bottom:2px solid #9faea5}</style>
<main><h1>Grid Study</h1><p>Explore a local table without uploading data.</p><label>Open local CSV <input id=src type=file accept=".csv,text/csv"></label><button id=sorter type=button hidden>Sort by units</button><table id=grid aria-label="Data table"><thead><tr><th>Category</th><th>Units</th><th>Region</th></tr></thead><tbody id=body></tbody></table></main>
<script src="app.js"></script>"""
JS = """const input=document.getElementById('src'), list=document.querySelector('#grid tbody'), sorter=document.getElementById('sorter');
let rows=[];
function draw(){
 list.replaceChildren();
 for(const cells of rows){
  const tr=document.createElement('tr');
  tr.id='record'+cells[0];
  for(const v of cells){const td=document.createElement('td');td.textContent=v;tr.append(td)}
  list.append(tr);
 }
}
input.onchange=async()=>{
 const raw=await input.files[0].text();
 rows=raw.trim().split(String.fromCharCode(10)).slice(1).map(s=>s.split(','));
 draw();sorter.hidden=false;
};
sorter.onclick=()=>{ rows.sort((l,r)=>Number(l[1])-Number(r[1])); draw(); };
"""


class Reply(io.BytesIO):
    def __init__(self, body):
        super().__init__(body)
        self.headers = {"Content-Length":str(len(body)),"Content-Encoding":"identity"}
        self.status = 200


class Wire:
    """Zero-network transport: exact public URL shape or refuse."""
    def __init__(self, repo, revision, blob, tampered, *, standalone=False):
        self.repo, self.revision, self.blob = repo, revision, blob
        self.tampered = tampered
        self.asset_name = "grid-portable-v1.html" if standalone else "grid-browser.zip"
        self.calls = []
        self.root = "https://api.github.com/repos/"+repo
        self.dest = "https://release-assets.githubusercontent.com/github-production-release-asset/123456/08d42111-aabf-42a6-bc77-aa4771882211?fixture=1"

    def open(self, req, timeout=None):
        from hashlib import sha256
        q = req.full_url
        self.calls.append(q)
        if q==self.root+"/releases?per_page=30&page=1":
            return Reply(json.dumps([dict(id=123456, tag_name="v1", immutable=True,
                draft=False, prerelease=False, assets=[dict(id=123457,state="uploaded",
                name=self.asset_name,size=len(self.blob),digest="sha256:"+sha256(self.blob).hexdigest(),
                url=self.root+"/releases/assets/123457")])]).encode("utf8"))
        if q==self.root+"/git/ref/tags/v1":
            return Reply(json.dumps(dict(ref="refs/tags/v1",
                object=dict(sha=self.revision,type="commit"))).encode("utf8"))
        if q==self.root+"/releases/assets/123457":
            raise HTTPError(q,302,"Fixture CDN redirect",{"Location":self.dest},io.BytesIO())
        if q==self.dest:
            if self.tampered:
                return Reply(self.blob[:-1]+bytes((self.blob[-1]^1,)))
            return Reply(self.blob)
        raise AssertionError("Unexpected official transport path")


def make_asset(*, standalone=False):
    if standalone:
        return HTML.replace('<script src="app.js"></script>', "<script>"+JS+"</script>").encode("utf-8")
    f=io.BytesIO()
    with ZipFile(f,"w") as z:
        z.writestr("dist/index.html",HTML)
        z.writestr("dist/app.js",JS)
    return f.getvalue()


@unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_AUTHOR_RELEASE_E2E")=="1",
                     "opt in on Windows; uses the actual local isolated Edge runner")
class AuthorReleaseE2ETest(unittest.TestCase):
    def _case(self, tampered, *, encode=False, standalone=False, prompt=""):
        token=token_hex(5)
        repo="example-lab/author-fixture-"+token
        name=repo.split("/")[1]
        rev=token*4
        blob=make_asset(standalone=standalone)
        source=archive_dir(new=True)/("author-fixture-"+token+".zip")
        with source.open("xb") as out, ZipFile(out,"w") as z:
            z.writestr(f"{name}-{rev}/Dockerfile","FROM scratch\n")
            z.writestr(f"{name}-{rev}/README.md","# Synthetic recovery test; the source has no browser build.\n")
            if standalone:
                z.writestr(f"{name}-{rev}/index.html",'<title>Grid</title><script src="missing.js"></script>')
                z.writestr(f"{name}-{rev}/public/404.html", "<title>Page introuvable | Grid</title><a href='/'>Accueil</a>")
                z.writestr(f"{name}-{rev}/public/terms.en.html", "<title>Terms | Grid</title><p>Usage policy.</p>")
        digest=sha(source)
        official=f"https://codeload.github.com/{repo}/zip/{rev}"
        wire=Wire(repo,rev,blob,tampered,standalone=standalone)
        saved={}
        ordinary_reels=E.REELS
        def real_replay_without_publication(doc, archive, update):
            self.assertEqual(doc["recoveryMode"],"author-browser-release")
            self.assertFalse(tampered)
            self.assertTrue(RP.verify_lineage(doc,repo,rev,doc["archiveSha256"]))
            path=G.ROOT/"tools"/"narrative_capture.py"
            r=subprocess.run([sys.executable,"-ISB",str(path),"--diagnosis-id",doc["id"],
                              "--archive",str(archive)],cwd=G.ROOT,stdin=subprocess.DEVNULL,
                             capture_output=True,timeout=180,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            n=json.loads((job_dir(doc["id"])/"narrative"/"narrative.json").read_bytes())
            saved.update(returncode=r.returncode,narrative=n)
            update("capture","fixture_capture_only" if n.get("status")=="verified" else "failed",
                   "test_stopped_before_publication" if n.get("status")=="verified" else n.get("reason",""),
                   capturedSteps=len(n.get("steps",[])),narrativeStatus=n.get("status"),filmPass=False)
        with tempfile.TemporaryDirectory(prefix="author-release-e2e-",dir=G.DATA/"tmp") as directory:
            shelf=Path(directory)
            (shelf/"diagnoses").mkdir()
            scratch=shelf/"scratch"
            scratch.mkdir()
            isolated_reels=shelf/"reels"
            from backend import product_campaign as P
            real_run=subprocess.run
            def execute(argv,*args,**kwargs):
                # Execute literally only LaunchKit's trusted campaign entry
                # inside this same process, so all private shelf paths stay
                # patched. Real browser, narrative and codec commands go to
                # their unchanged handlers; no received command is adapted.
                if (isinstance(argv,list) and len(argv)==6 and
                    argv[:5]==[sys.executable,"-B","-S","-m","backend.product_campaign"]):
                    did=argv[5]
                    self.assertRegex(did,r"^diag-[0-9a-f]{18}$")
                    d=json.loads((shelf/"diagnoses"/(did+".json")).read_bytes())
                    self.assertEqual((d["id"],d["repo"],d["revision"],d["recoveryMode"]),
                                     (did,repo,rev,"author-browser-release"))
                    self.assertNotIn("renderJob",saved)
                    saved["renderJob"]=did
                    try:
                        with patch.dict(os.environ,{k:str(scratch) for k in ("TEMP","TMP","TMPDIR")}):
                            m=P.build(did)
                        result={k:m[k] for k in ("id","duration","sha256")}
                        return subprocess.CompletedProcess(argv,0,json.dumps(result).encode(),b"")
                    except Exception as exc:
                        result=dict(stage=getattr(exc,"stage","edit"),error=str(exc)[:190],
                                    stagedId=getattr(exc,"stagedId",None))
                        return subprocess.CompletedProcess(argv,1,json.dumps(result).encode(),b"")
                return real_run(argv,*args,**kwargs)
            with patch.object(api,"DATA",shelf),patch.object(G,"DATA",shelf),patch.object(RP,"DATA",shelf), \
                 patch.object(P,"DATA",shelf),patch.object(E,"DATA",shelf),patch.object(E,"REELS",isolated_reels), \
                 patch.object(E,"scratch_root",return_value=scratch), \
                 patch.object(G,"pin_selection",return_value=G.refs.Selection(repo,rev,"main","default")), \
                 patch.object(G,"download",return_value=(source,digest,source.stat().st_size,official)), \
                 patch.object(RP.request,"build_opener",return_value=wire), \
                 (patch.object(G.subprocess,"run",side_effect=execute) if encode else nullcontext()), \
                 (nullcontext() if encode else patch.object(G,"finish_campaign",side_effect=real_replay_without_publication)) as finish:
                with TestClient(api.app,base_url="http://127.0.0.1:44328") as cli:
                    html=cli.get("/").text
                    session=re.search('name="session" content="([0-9a-f]+)"',html)[1]
                    payload={"url":"https://github.com/"+repo}
                    if prompt:payload["prompt"]=prompt
                    submit=cli.post("/api/diagnosis",headers={"x-session":session},json=payload)
                    self.assertEqual(submit.status_code,202,submit.text)
                    parent_id=submit.json()["id"]
                    expires=time.monotonic()+310
                    while time.monotonic()<expires:
                        if not cli.get("/api/diagnosis/status").json()["task"]["busy"]:
                            break
                        time.sleep(.3)
                    else:self.fail("fixture diagnosis timeout")
                    parent=cli.get("/diagnosis/"+parent_id+"/receipt.json").json()
                    self.assertEqual((parent["stage"],parent["status"],parent["reason"]),
                                     ("build","failed","unbuilt_or_missing_script" if standalone else "no_offline_html_entry"))
                    if standalone:
                        parent_trial=json.loads((job_dir(parent_id)/"trial.json").read_bytes())
                        self.assertEqual([r["entry"] for r in parent_trial["runs"]],["index.html"])
                    if prompt:
                        self.assertEqual(parent["filmDirection"],dict(schema="launchkit/film-direction/v1",
                            palette="warm",pacing="result-hold"))
                        self.assertNotIn(prompt,json.dumps(parent,ensure_ascii=False))
                    self.assertFalse(parent["singleActionVerified"])
                    self.assertFalse(parent["filmPass"])
                    self.assertEqual(parent["archiveSha256"],digest)
                    rec=parent["automaticRecovery"]
                    self.assertFalse(rec["releaseApproved"])
                    recovery=rec["authorPreview"]
                    self.assertEqual(len(wire.calls),4)
                    child_id=recovery.get("diagnosis")
                    self.assertIsNotNone(child_id,recovery)
                    child=cli.get("/diagnosis/"+child_id+"/receipt.json").json()
                    self.assertEqual(child["parent"],parent_id)
                    self.assertFalse(child["firstPass"])
                    self.assertFalse(child["filmPass"])
                    if not encode:self.assertNotIn("nativeCandidate",child)
                    if tampered:
                        self.assertEqual((child["stage"],child["reason"]),("release","release_asset_digest_mismatch"))
                        finish.assert_not_called()
                        self.assertFalse((job_dir(child_id)/"trial.json").exists())
                    else:
                        if not encode:finish.assert_called_once()
                        gate=json.loads((job_dir(child_id)/"trial.json").read_bytes())
                        self.assertEqual(gate["browser"]["engine"],"Edge Chromium")
                        self.assertEqual(gate["chosenEvidence"]["entry"],"index.html")
                        self.assertTrue(selected(gate,child["archiveSha256"],need_action=True))
                        self.assertTrue(child["singleActionVerified"])
                        self.assertEqual(child["status"],"author_candidate" if encode else "fixture_capture_only",
                                         (child["reason"],saved))
                        self.assertEqual(recovery["status"],"candidate" if encode else "unavailable")
                        self.assertFalse(child["authorRelease"]["sourceBuildReproduced"])
                        self.assertFalse(child["authorRelease"]["hostExecutedProjectCode"])
                        self.assertEqual(child["authorRelease"]["sourceFormat"],"single-html" if standalone else "browser-zip")
                        if prompt:self.assertEqual(child["filmDirection"],parent["filmDirection"])
                        if standalone:
                            self.assertEqual(child["authorRelease"]["sourceEntry"],wire.asset_name)
                        self.assertEqual(child["sourceArchiveSha256"],digest)
                        self.assertNotEqual(child["archiveSha256"],digest)
                        if encode:
                            self.assertEqual(saved["renderJob"],child_id)
                            rid=child["nativeCandidate"]
                            self.assertFalse((ordinary_reels/rid).exists())
                            self.assertFalse(child["commercialApproved"])
                            manifest=cli.get("/review-media/"+rid+"/review.json").json()
                            self.assertEqual(manifest["provenance"],"author-browser-release")
                            self.assertEqual((manifest["source"],manifest["revision"],manifest["archiveSha256"]),
                                             (child_id,rev,child["archiveSha256"]))
                            self.assertEqual(manifest["sourceArchiveSha256"],digest)
                            self.assertEqual(manifest["authorRelease"],child["authorRelease"])
                            for key in ("sourceBuildReproduced","automaticFirstPass","releaseApproved"):
                                self.assertIs(manifest[key],False)
                            self.assertEqual(manifest["audioMode"],"video-only")
                            self.assertEqual(manifest["sha256"],child["filmSha256"])
                            if prompt:
                                self.assertEqual(manifest["filmDirection"],parent["filmDirection"])
                                self.assertGreater(manifest["duration"],16.45)
                                self.assertNotIn(prompt,json.dumps(manifest,ensure_ascii=False))
                            self.assertEqual(manifest["sha256"],recovery["filmSha256"])
                            film=isolated_reels/rid/"film.mp4"
                            self.assertEqual(manifest["sha256"],sha(film))
                            checks=manifest["cut"]["nativeDecodedChecks"]
                            action_checks=[x for x in checks if not x.get("verificationRole")]
                            scene_ids={x["scene"] for x in action_checks}
                            self.assertEqual(len(scene_ids),2)
                            self.assertGreaterEqual(min(sum(x["scene"]==i for x in action_checks) for i in scene_ids),2)
                            narrative=json.loads((job_dir(child_id)/"narrative"/"narrative.json").read_bytes())
                            expected={P.plain(x["visibleResult"],150) for x in narrative["steps"]}
                            self.assertEqual(len(expected),2)
                            self.assertEqual({x["visibleResult"] for x in action_checks},expected)
                            self.assertGreaterEqual(len(checks),4)
                            ffprobe=json.loads(subprocess.check_output([E.tool("ffprobe"),"-v","error",
                                "-show_entries","stream=codec_type,codec_name","-of","json",str(film)],timeout=15))
                            self.assertEqual(ffprobe["streams"],[{"codec_name":"h264","codec_type":"video"}])
                            range_response=cli.get("/review-media/"+rid+"/film.mp4",headers={"Range":"bytes=0-31"})
                            self.assertEqual(range_response.status_code,206)
                            self.assertEqual(range_response.content,film.read_bytes()[:32])
                            self.assertEqual(range_response.headers["content-range"],f"bytes 0-31/{film.stat().st_size}")
                            narrative=json.loads((job_dir(child_id)/"narrative"/"narrative.json").read_bytes())
                            saved.update(decoded=len(checks),filmSha=manifest["sha256"],duration=manifest["duration"])
                        else:
                            self.assertEqual(saved["returncode"],0)
                            narrative=saved["narrative"]
                        self.assertEqual(narrative["seedEntry"],"index.html")
                        self.assertEqual(len(narrative["steps"]),2)
                        self.assertTrue(narrative["validation"]["negativeMatchedForEveryMilestone"])
                    print(json.dumps({"case":"tampered" if tampered else "positive",
                        "sourceJob":parent_id,"authorJob":child_id,"revision":rev,
                        "sourceArchiveSha256":digest,"derivedArchiveSha256":child.get("archiveSha256"),
                        "sourceStage":parent["stage"],"sourceReason":parent["reason"],
                        "authorStage":child["stage"],"authorStatus":child["status"],"authorReason":child["reason"],
                        "nativeSteps":child.get("capturedSteps",0),"realFilm":encode,
                        "decodedNativeChecks":saved.get("decoded"),"testShelfFilmSha256":saved.get("filmSha"),
                        "duration":saved.get("duration"),
                        "network":"fixture source/release transport only","userReleaseApproved":False}))

    def test_author_release_passes_real_isolated_action(self):
        self._case(False)

    def test_tampered_release_never_reaches_browser(self):
        self._case(True)

    def test_standalone_release_rescues_a_failed_main_page_not_a_reference(self):
        self._case(False,standalone=True)

    def test_tampered_standalone_release_never_reaches_browser(self):
        self._case(True,standalone=True)

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_AUTHOR_RELEASE_ENCODE")=="1",
                         "also opt in to the explicit temporary silent encode QA")
    def test_standalone_release_silent_encode_and_range(self):
        self._case(False,standalone=True,encode=True)

    @unittest.skipUnless(os.environ.get("STUDIO_TEST_AUTHOR_RELEASE_ENCODE")=="1",
                         "also opt in to the explicit temporary silent encode QA")
    def test_standalone_release_film_direction_survives_into_real_export(self):
        self._case(False,standalone=True,encode=True,prompt="\u6696\u8272\uff0c\u628a\u6210\u54c1\u7559\u4e45\u4e00\u70b9")


    @unittest.skipUnless(os.environ.get("STUDIO_TEST_AUTHOR_RELEASE_ENCODE")=="1",
                         "also opt in to the explicit temporary silent encode QA")
    def test_author_release_silent_encode_and_range(self):
        self._case(False,encode=True)
