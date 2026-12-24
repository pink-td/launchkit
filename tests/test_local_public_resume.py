import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import desktop_repository_runner as bridge
from tools import local_public_resume as R
from tools import run_public_repository as cli
from tests.test_desktop_repository_runner import Child


DID="diag-"+"a"*18
NEW="diag-"+"b"*18
REV="c"*40
SHA="d"*64
RUN="e"*64
OLD="3"*64
D="4"*64
REPO="example-owner/panel"


def receipt(**changes):
    return {"id":DID,"schema":"studio/public-github-diagnosis/v1","repo":REPO,"revision":REV,
        "status":"partial","stage":"result","reason":"no_second_linked_replay_verified_result",
        "singleActionVerified":True,"filmPass":False,"sourceClass":"public-github",
        "officialSource":f"https://codeload.github.com/{REPO}/zip/{REV}",
        "archiveSha256":SHA,"runnerSha256":RUN,**changes}


class FixedContinuation(unittest.TestCase):
    def test_keeps_modes_distinct_and_never_reinterprets_branch(self):
        cases=[
            (receipt(requestedBranch="review/branch"), "reuse-evidence-capture"),
            (receipt(stage="screening"),"reuse-evidence-finish"),
            (receipt(runnerSha256=OLD),"same-snapshot-new-check"),
            (receipt(stage="download",archiveSha256=None,reason="snapshot_download_timed_out"),"same-source-download"),
        ]
        for packet,mode in cases:
            with self.subTest(mode=mode):
                p=R.classify(packet,DID,RUN,digest=D)
                self.assertEqual(p.mode,mode)
                self.assertEqual(p.source.revision,REV)
                self.assertIsNone(p.source.branch)

    def test_rejects_unsafe_deterministic_unpinned_and_non_public(self):
        for packet in (
            receipt(revision=None),receipt(sourceClass="synthetic-local-fixture"),
            receipt(revision="d"*20),receipt(captureRetries=2),
            receipt(officialSource="https://outside.invalid"),
            receipt(status="candidate"),receipt(reason="narrative_rejected_unsafe_route_attempt"),
            receipt(stage="download",archiveSha256=None,reason="archive_exceeds_12_mib_budget"),
            receipt(status="working"),receipt(recoveryMode="operator-selected-entry"),
        ):
            with self.subTest(reason=packet.get("reason"),stage=packet.get("stage")),self.assertRaises(R.Rejected):
                R.classify(packet,DID,RUN,digest=D)

    def test_waiting_receipt_can_only_continue_once_checkpoint_is_old(self):
        packet=receipt(status="working",singleActionVerified=False,reason="",stage="startup")
        from datetime import datetime,timedelta,timezone
        now=datetime.now(timezone.utc)
        with self.assertRaisesRegex(R.Rejected,"local_resume_checkpoint_not_yet_clear"):
            R.classify(dict(packet,updated=now.isoformat()),DID,RUN,digest=D)
        p=R.classify(dict(packet,updated=(now-timedelta(minutes=14)).isoformat()),DID,RUN,digest=D)
        self.assertEqual(p.mode,"same-snapshot-after-interruption")
        self.assertEqual(p.source.revision,REV)

    def test_read_rechecks_receipt_bytes_without_mutating_source(self):
        with TemporaryDirectory(dir=Path(__file__).parent,prefix=".resume-check-") as tmp:
            root=Path(tmp).resolve()
            (root/"tools").mkdir()
            (root/"tools/offline_trial.py").write_bytes(b"safe test runner")
            folder=root/"workbench/diagnoses"
            folder.mkdir(parents=True)
            path=folder/(DID+".json")
            packet=receipt(runnerSha256=OLD)
            payload=json.dumps(packet).encode()
            path.write_bytes(payload)
            plan,doc=R.open_plan(DID,root=root)
            self.assertEqual(plan.mode,"same-snapshot-new-check")
            self.assertEqual(doc,packet)
            self.assertEqual(payload,path.read_bytes())
            path.write_bytes(payload+b" ")
            with self.assertRaisesRegex(R.Rejected,"local_resume_receipt_changed"):
                R.open_plan(DID,root=root,expected_digest=plan.digest)

    def test_real_shape_of_cache_hash_and_online_workbench_rejection(self):
        import hashlib
        from contextlib import nullcontext
        from backend import github_trial
        plan=R.classify(receipt(),DID,RUN,digest=D)
        with patch.object(cli,"_environment",return_value=Path(".")), \
             patch.object(cli,"_lock",return_value=nullcontext()), \
             patch.object(cli,"assert_workbench_idle",return_value=True), \
             patch.object(R,"open_plan",return_value=(plan,receipt())), \
             patch.object(github_trial,"resume") as invoke:
            with self.assertRaisesRegex(cli.CLIError,"local_resume_use_running_workbench"):
                cli.resume_saved(DID,D,lambda _:None)
            invoke.assert_not_called()
        with TemporaryDirectory(dir=Path(__file__).parent,prefix=".resume-cache-") as tmp:
            from tools import job_storage
            packet=b"public fixed snapshot fixture"
            digest=hashlib.sha256(packet).hexdigest()
            p=R.classify(receipt(archiveSha256=digest,runnerSha256=OLD),DID,RUN,digest=D)
            path=Path(tmp).resolve()/(digest+".zip")
            with patch.object(job_storage,"archive_path",return_value=path):
                with self.assertRaisesRegex(R.Rejected,"local_resume_cached_snapshot_mismatch"):
                    R.verify_available_evidence(p,receipt(archiveSha256=digest))
                path.write_bytes(packet)
                R.verify_available_evidence(p,receipt(archiveSha256=digest))
                path.write_bytes(packet+b"wrong")
                with self.assertRaisesRegex(R.Rejected,"local_resume_cached_snapshot_mismatch"):
                    R.verify_available_evidence(p,receipt(archiveSha256=digest))

    def test_gui_child_validates_retry_result_lineage_and_original_sha(self):
        plan=R.classify(receipt(runnerSha256=OLD),DID,RUN,digest=D)
        row={"id":NEW,"repo":REPO,"revision":REV,"status":"failed","stage":"result","kind":"no-film",
             "reason":"no_repeatable_visible_business_result","receipt":f"workbench/diagnoses/{NEW}.json",
             "archiveSha256":SHA,"filmPass":False,"createdListeningService":False,"commercialApproved":False,
             "firstPass":False,"resumedFrom":DID,"continuationMode":plan.mode}
        for patchset in ({},{"firstPass":True},{"resumedFrom":NEW},{"archiveSha256":OLD}):
            child=Child(json.dumps({**row,**patchset}).encode(),b"",2)
            with patch.object(bridge,"_plain_local",return_value=True), \
                 patch.object(bridge,"process_temp",return_value=bridge.ROOT/"workbench"/"tmp"), \
                 patch.object(bridge.subprocess,"Popen",return_value=child) as shell:
                if patchset:
                    with self.assertRaisesRegex(bridge.RunnerRejected,"local_resume_result_identity_mismatch"):bridge.resume_run(plan,lambda _:None)
                else:
                    result=bridge.resume_run(plan,lambda _:None)
                    self.assertEqual(result["resumedFrom"],DID)
                    self.assertFalse(result["firstPass"])
                    self.assertEqual(shell.call_args.args[0][-4:],["--resume",DID,"--expect-receipt-sha",D])
                    self.assertIs(shell.call_args.kwargs["shell"],False)


if __name__=="__main__":
    unittest.main()
