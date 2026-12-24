import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from backend.github_reference import parse
from tools import desktop_repository_runner as bridge
from tools import local_public_resume as resume
from tools import private_evidence_finish as finish
from tools import run_public_repository as cli

DID="diag-"+"4"*18
NEW="finish-"+"5"*18
FILM="6"*16
REV="7"*40
PARENT="8"*64
ARCHIVE="9"*64
REPOSITORY="sample/workspace"
REF=parse(f"https://github.com/{REPOSITORY}/commit/{REV}")
PLAN=resume.Plan(DID,REF,ARCHIVE,PARENT,"reuse-evidence-finish")
DOC={"id":DID,"status":"failed","stage":"director","reason":"unsupported_recorded_operation","filmPass":False,
     "singleActionVerified":True}


def capsule():
    base=f"workbench/private-finish/{NEW}/"
    return dict(id=DID,repo=REPOSITORY,revision=REV,archiveSha256=ARCHIVE,
              status="candidate",stage="delivery",kind="native-candidate",filmPass=True,firstPass=False,
              commercialApproved=False,createdListeningService=False,receipt=f"workbench/diagnoses/{DID}.json",
              originalDiagnosisSha256=PARENT,resumedFrom=DID,continuationMode=finish.MODE,privateRun=NEW,
              video=base+FILM+"/film.mp4",movieReceipt=base+FILM+"/review.json",privateReceipt=base+"finish.json")


class PrivateFinishTest(TestCase):
    def test_finish_uses_no_shared_lease_or_online_diagnosis(self):
        with patch.object(cli,"_environment",return_value=Path(".")), \
             patch.object(resume,"open_plan",return_value=(PLAN,DOC)), \
             patch.object(cli,"assert_workbench_idle",return_value=True), \
             patch.object(cli,"_lock") as lock,patch.object(finish,"run",return_value=capsule()) as draw:
            got=cli.resume_saved(DID,PARENT,lambda _:None)
            self.assertEqual(got["continuationMode"],finish.MODE)
            self.assertEqual(draw.call_args.args[0],PLAN)
            lock.assert_not_called()

    def test_incomplete_original_negative_does_not_start_finishing(self):
        q={"source":dict(status="verified",diagnosisSha256=PARENT,archiveSha256=ARCHIVE,
                         trialSha256="a"*64,narrativeSha256="b"*64),
           "phases":{k:dict(status="verified") for k in ("before","action","negativeControl","independentReplay")}}
        q["phases"]["before"]["sourceClipSha256"]="c"*64
        with patch.object(finish,"open_plan",return_value=(PLAN,DOC)), \
             patch("tools.evidence_check.audit",return_value=q):
            self.assertEqual(finish._seal(PLAN)[1],("a"*64,"b"*64,"c"*64))
            q["phases"]["negativeControl"]["status"]="unverified"
            with self.assertRaisesRegex(resume.Rejected,"local_finish_complete_source_required"):
                finish._seal(PLAN)

    def test_expected_result_path_differs_from_shared_workspace_or_wrong_failure(self):
        d=capsule()
        row=lambda packet:bridge._final(json.dumps(packet).encode(),0,REF,None)
        self.assertEqual(row(d)["privateRun"],NEW)
        self.assertIsNone(row({**d,"video":"workbench/reels/"+FILM+"/film.mp4","movieReceipt":"workbench/reels/"+FILM+"/review.json"}))
        self.assertIsNone(row({**d,"firstPass":True}))
        self.assertIsNone(row({**d,"privateReceipt":"workbench/private-finish/finish-"+("a"*18)+"/finish.json"}))
        self.assertIsNone(row({**d,"resumedFrom":"diag-"+"0"*18}))

    def test_original_corner_must_be_in_view(self):
        self.assertTrue(finish._inside([.5,.5,.1,.1]))
        for roi in ([.01,.4,.12,.1],[.94,.3,.2,.3],[.5,.88,.28,.28],[.3,.2,0,.01],[True,.2,.1,.21]):
            self.assertFalse(finish._inside(roi))
