"""Normal diagnosis entry with a controlled private ZIP and true silent encode.

Upstream transport and the already-separate browser worker result are simulated;
the recovery orchestration, two tracked PNG decodes, encoder, custody and HTTP
routes are exercised. This is not a public first-run and does not touch live.
"""
import json
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from fastapi.testclient import TestClient
from backend import api, github_trial as G, release_preview as P, editorial_render as R
from backend.evidence_reel import sha
from tests.test_editorial_render import _image


class RecoveryHttpTest(unittest.TestCase):
    def test_link_only_failure_keeps_native_rejection_and_serves_silent_documentary(self):
        self._round_trip(2)

    def test_link_only_failure_preserves_the_only_licensed_view_as_a_still(self):
        self._round_trip(1)

    def _round_trip(self,stills):
        from backend import editorial_material as M
        rev="e"*40
        repo="example-lab/staged-fullstack"
        for codec in ("ffmpeg","ffprobe"):
            if stills==2 and not Path(R.E.tool(codec)).is_file():
                self.skipTest("copy-local codec missing")
        with tempfile.TemporaryDirectory(prefix="recovery-http-test-",dir=G.DATA/"tmp") as d:
            root=Path(d)
            diag=root/"diagnoses"
            diag.mkdir()
            trial_root=root/"holdouts"
            trial_root.mkdir()
            zip_=root/"synthetic.zip"
            with ZipFile(zip_,"w") as z:
                for i in range(stills):z.writestr("staged-fullstack-"+rev+"/docs/screenshots/desk"+str(i)+".png",_image(i))
                z.writestr("staged-fullstack-"+rev+"/REUSE.toml",'version=1\n[[annotations]]\npath="docs/screenshots/**"\nSPDX-FileCopyrightText="Synthetic Fixture Team"\nSPDX-License-Identifier="CC-BY-4.0"\n')
                z.writestr("staged-fullstack-"+rev+"/Dockerfile","FROM scratch\n")
                z.writestr("staged-fullstack-"+rev+"/README.md","# Synthetic local test project\n")
            h=sha(zip_)
            official="https://codeload.github.com/"+repo+"/zip/"+rev
            real_run=G.subprocess.run
            def browser(cmd,*a,**kw):
                if len(cmd)>3 and Path(cmd[2]).name=="offline_trial.py":
                    id=cmd[cmd.index("--run-id")+1]
                    p=trial_root/id
                    p.mkdir()
                    (p/"trial.json").write_text(json.dumps(dict(repo=repo,revision=rev,archiveSha256=h,runId=id,
                        status="failed",failureStage="build",reason="project_requires_isolated_service",filmPass=False,runs=[])),"utf-8")
                    from subprocess import CompletedProcess
                    return CompletedProcess(cmd,1,b"",b"")
                return real_run(cmd,*a,**kw)
            with patch.object(G,"reports_root",return_value=diag), patch.object(G,"job_dir",side_effect=lambda id:trial_root/id), \
                patch.object(G,"archive_path",return_value=zip_),patch.object(api,"DATA",root),patch.object(R,"DATA",root), \
                patch.object(M,"DATA",root), \
                patch.object(G,"pin_selection",return_value=G.refs.Selection(repo,rev,"main","default")),\
                patch.object(G,"download",return_value=(zip_,h,zip_.stat().st_size,official)), \
                patch.object(G.subprocess,"run",side_effect=browser), \
                patch.object(P,"acquire",side_effect=P.P.Refuse("no_immutable_same_commit_browser_release")) as author:
                c=TestClient(api.app,base_url="http://127.0.0.1:44328")
                token=re.search('name="session" content="([0-9a-f]+)"',c.get("/").text)[1]
                start=c.post("/api/diagnosis",headers={"x-session":token},json={"url":"https://github.com/"+repo})
                self.assertEqual(start.status_code,202,start.text)
                id=start.json()["id"]
                for _ in range(180):
                    listing=c.get("/api/diagnosis/status").json()
                    self.assertTrue(listing["features"]["editorialMaterialStill"])
                    if not listing["task"]["busy"]:break
                    time.sleep(.12)
                self.assertFalse(listing["task"]["busy"])
                doc=c.get("/diagnosis/"+id+"/receipt.json").json()
                self.assertEqual((doc["stage"],doc["status"],doc["reason"]),("build","failed","project_requires_isolated_service"))
                self.assertFalse(doc["filmPass"])
                self.assertEqual(doc["runtimeEvidence"]["reason"],"verified_isolated_runner_unavailable")
                author.assert_called_once_with(repo,rev)
                rec=doc.get("automaticRecovery") or {}
                self.assertEqual(rec["authorPreview"]["status"],"unavailable")
                if stills==1:
                    self.assertEqual(rec["editorial"]["status"],"material",rec)
                    path="/diagnosis/"+id+"/material/"
                    m=c.get(path+"review.json").json()
                    self.assertEqual(m["archiveSha256"],h)
                    self.assertEqual(m["schema"],"launchkit.editorial-material/v1")
                    self.assertEqual(m["asset"]["credit"],"Synthetic Fixture Team")
                    self.assertFalse(m["nativeProof"])
                    p=c.get(path+"poster.jpg")
                    self.assertEqual((p.status_code,p.headers["content-type"]),(200,"image/jpeg"))
                    from hashlib import sha256
                    from PIL import Image
                    from io import BytesIO
                    self.assertEqual(sha256(p.content).hexdigest(),m["posterSha256"])
                    with Image.open(BytesIO(p.content)) as got:
                        self.assertEqual(got.size,(1920,1080))
                        self.assertFalse(got.getexif())
                    self.assertEqual(c.get(path+"poster.jpg",headers={"origin":"https://outside.invalid"}).status_code,403)
                    self.assertEqual(c.get(path+"film.mp4").status_code,404)
                    self.assertEqual(c.get("/diagnosis/"+id+"/documentary/film.mp4").status_code,404)
                    material=M.media_path(id,"poster.jpg")
                    raw=material.read_bytes()
                    try:
                        material.write_bytes(raw+b"modified")
                        self.assertEqual(c.get(path+"poster.jpg").status_code,404)
                    finally:
                        material.write_bytes(raw)
                    doc["archiveSha256"]="0"*64
                    G.record(doc)
                    self.assertEqual(c.get(path+"poster.jpg").status_code,404)
                    return
                self.assertEqual(rec["editorial"]["status"],"candidate",rec)
                path="/diagnosis/"+id+"/documentary/"
                m=c.get(path+"review.json").json()
                self.assertEqual(m["archiveSha256"],h)
                self.assertEqual(m["duration"],10.0)
                self.assertFalse(m["nativeProof"])
                sample=c.get(path+"film.mp4",headers={"Range":"bytes=0-31"})
                self.assertEqual(sample.status_code,206)
                self.assertEqual(sample.headers["content-type"],"video/mp4")
                self.assertEqual(len(sample.content),32)
                self.assertEqual(c.get(path+"film.mp4",headers={"origin":"https://outside.invalid"}).status_code,403)
                self.assertEqual(c.get(path+"poster.jpg").status_code,404)
                doc["archiveSha256"]="0"*64
                G.record(doc)
                self.assertEqual(c.get(path+"film.mp4").status_code,404)


if __name__=="__main__": unittest.main()
