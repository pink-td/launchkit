"""Opt-in Windows movie export through the normal HTTP entry using our own CSV fixture."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tests.test_native_paired_table_compare import HTML


@unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_PAIR_MOVIE")=="1","opt-in real Edge and FFmpeg")
class PairedTableMovieTest(unittest.TestCase):
    def test_home_job_makes_video_only_from_two_native_inputs(self):
        from backend import api, evidence_reel as E, github_trial as D
        from backend.core import BRANCH_ID, ROOT
        from fastapi.testclient import TestClient
        from tools.job_storage import archive_dir,job_dir
        from tools.run_public_repository import _environment,_lock,assert_workbench_idle
        suffix=secrets.token_hex(7)
        repo="launchkit-fixture/compare-"+suffix
        revision=sha256(repo.encode()).hexdigest()[:40]
        location=archive_dir(new=True).resolve()
        archive=location/("paired-csv-test-"+suffix+".zip")
        self.assertEqual(archive.resolve(),archive)
        self.assertTrue(location.is_relative_to(ROOT/"workbench"))
        temp=_environment()
        with _lock(temp):
            assert_workbench_idle(BRANCH_ID)
            with ZipFile(archive,"x") as fixture:
                fixture.writestr(repo.split("/")[-1]+"-"+revision+"/index.html",HTML)
            digest=E.sha(archive)
            try:
                selection=D.refs.Selection(repo,revision,"main","default")
                download=(archive,digest,archive.stat().st_size,"local-synthetic-table-compare")
                with patch.object(D,"pin_selection",return_value=selection),patch.object(D,"download",return_value=download):
                    with TestClient(api.app,base_url="http://127.0.0.1:44328") as cli:
                        home=cli.get("/")
                        self.assertIn('id="launch-url"',home.text)
                        session=re.search('name="session" content="([0-9a-f]+)"',home.text)[1]
                        accepted=cli.post("/api/diagnosis",json={"url":"https://github.com/"+repo},headers={"x-session":session})
                        self.assertEqual(accepted.status_code,202,accepted.text)
                        did=accepted.json()["id"]
                        until=time.monotonic()+215
                        while time.monotonic()<until:
                            progress=cli.get("/api/launch/"+did).json()
                            if progress.get("busy") is False:break
                            time.sleep(.45)
                        else:self.fail("fixture did not reach a final stage")
                        d=cli.get("/diagnosis/"+did+"/receipt.json").json()
                self.assertEqual(d["sourceClass"],"synthetic-local-fixture")
                self.assertEqual(d["status"],"fixture_candidate",{k:d.get(k) for k in ("id","stage","status","reason")})
                self.assertFalse(d["filmPass"])
                self.assertFalse(d["commercialApproved"])
                q=job_dir(did)
                trial=json.loads((q/"trial.json").read_bytes())
                narrative=json.loads((q/"narrative"/"narrative.json").read_bytes())
                p=narrative["singleOutcomeContract"]
                self.assertEqual(p["kind"],"native-paired-table-compare")
                self.assertEqual(p["viewKind"],"paired-native-csv-comparison")
                self.assertEqual(len(p["nativeFrameIndices"]),3)
                self.assertEqual([a["op"] for a in narrative["steps"][0]["actions"]],
                                 ["paired_csv_input","paired_csv_input","paired_table_compare"])
                self.assertEqual(trial["evidence"][0]["surface"]["mode"],"changed")
                self.assertEqual(trial["evidence"][0]["surface"]["independentReplays"],2)
                self.assertTrue(trial["evidence"][0]["surface"]["negativeNoCommit"])
                folder=q/"qa-screening"/d["fixtureCandidate"]
                manifest=json.loads((folder/"review.json").read_bytes())
                film=folder/"film.mp4"
                self.assertEqual(E.sha(film),manifest["sha256"])
                self.assertGreaterEqual(len(manifest["cut"]["nativeDecodedChecks"]),5)
                wire=subprocess.check_output([E.tool("ffprobe"),"-v","error","-show_entries",
                    "stream=codec_name,codec_type,width,height:format=duration","-of","json",str(film)],timeout=15)
                probe=json.loads(wire)
                self.assertEqual([(x["codec_type"],x["codec_name"],x["width"],x["height"])
                    for x in probe["streams"]],[("video","h264",1920,1080)])
                print(json.dumps({"job":did,"fixtureFilm":d["fixtureCandidate"],"duration":d["duration"],
                    "wireVerified":True,"decoded":len(manifest["cut"]["nativeDecodedChecks"]),
                    "commercialApproved":False}),flush=True)
            finally:
                # This file was created by this test with a random exclusive name.
                if archive.is_file() and archive.resolve()==archive and not archive.is_symlink() and E.sha(archive)==digest:
                    archive.unlink()
