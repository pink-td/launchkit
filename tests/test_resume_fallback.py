"""Proven renderer retries: preserve the exact snapshot and finalize only the failed stage."""
from pathlib import Path
import subprocess
import unittest
from unittest.mock import Mock, patch
from backend import github_trial as G

DID = "diag-"+"a"*18
REV = "d"*40
SHA = "b"*64
SRC = dict(schema="studio/public-github-diagnosis/v1",id=DID,sourceClass="public-github",
           repo="example/desk",revision=REV,archiveSha256=SHA,filmPass=False,
           stage="edit",status="failed",reason="prior_encoder_failure",singleActionVerified=True,
           officialSource="https://codeload.github.com/example/desk/zip/"+REV)
OLD = {"partialAction":{"status":"unavailable"},"editorial":{"status":"no-material"}}


class ResumeFallback(unittest.TestCase):
    def retry(self, *, failure=None, archive_hash=SHA, film_status=None):
        doc = {**SRC, "automaticRecovery": OLD}
        archive = Path("known-immutable.zip")
        snapshots = []
        notices = []
        fallback_input = []
        def runner(source, snapshot, *, report, author):
            fallback_input.append((dict(source), snapshot, author))
            report({"editorial":{"status":"no-material"}})
        def finish(job, exact, progress):
            self.assertIs(job, doc)
            self.assertEqual(exact, archive)
            self.assertFalse(job["firstPass"])
            self.assertNotIn("automaticRecovery",job)
            self.assertEqual(job["attemptHistory"][-1]["fallbackStatus"],
                             {"partialAction":"unavailable","editorial":"no-material"})
            if failure:raise failure
            progress("delivery",film_status,"existing_worker_result")
        with patch.object(G,"reports_root",return_value=Path(".")), patch.object(G,"secure",return_value=Path("receipt.json")), \
             patch.object(G,"read",return_value=doc), patch.object(G,"job_dir"), patch.object(G,"is_separate",return_value=False), \
             patch.object(G,"archive_path",return_value=archive), patch.object(G,"sha",return_value=archive_hash), \
             patch.object(G,"record",side_effect=lambda d:snapshots.append(dict(d))), \
             patch.object(G,"finish_campaign",side_effect=finish), patch("backend.automatic_recovery.run",side_effect=runner):
            if archive_hash!=SHA:
                with self.assertRaisesRegex(G.GateError,"cached_snapshot_identity_mismatch"):
                    G.resume(DID,notices.append)
                self.assertEqual((fallback_input,snapshots,notices),([],[],[]))
                self.assertEqual(doc["automaticRecovery"],OLD)
                return
            result=G.resume(DID,notices.append)
        return result,fallback_input,snapshots,notices

    def test_repeated_edit_failure_reopens_only_fixed_snapshot_fallback(self):
        result,traces,records,notices=self.retry(failure=G.GateError("edit","native_render_worker_timeout"))
        self.assertEqual((result["stage"], result["status"], result["reason"]),
                         ("edit","failed","native_render_worker_timeout"))
        self.assertEqual(result["automaticRecovery"]["editorial"]["status"],"no-material")
        attempted, archive, author = traces[0]
        self.assertEqual((attempted["archiveSha256"], str(archive), author),
                         (SHA,"known-immutable.zip",None))
        self.assertFalse(result["filmPass"])
        self.assertEqual(records[-1],notices[-1])

    def test_bad_archive_neither_retries_nor_publishes(self):
        self.retry(archive_hash="2"*64)

    def test_workable_candidate_never_uses_old_or_new_fallback(self):
        result,traces,_,_=self.retry(film_status="candidate")
        self.assertEqual(result["status"],"candidate")
        self.assertEqual(traces,[])
        self.assertNotIn("automaticRecovery",result)

    def test_renderer_and_camera_start_and_timeout_keep_distinct_stages(self):
        archive=Path("exact.zip")
        for verified in (False,True):
            for failure,kind in ((subprocess.TimeoutExpired("local-worker",1),"timeout"),
                                 (OSError("local process failed"),"not_started")):
                with self.subTest(verified=verified,kind=kind):
                    trial_path=Mock()
                    trial_path.is_file.return_value=verified
                    trial_path.exists.return_value=True
                    events=Mock()
                    with patch.object(G,"job_dir"), patch.object(G,"secure",return_value=trial_path), \
                         patch.object(G,"sha",return_value=SHA), patch.object(G,"read",return_value={"status":"verified"}), \
                         patch.object(G.subprocess,"run",side_effect=failure):
                        with self.assertRaises(G.GateError) as err:
                            G.finish_campaign(dict(id=DID),archive,events)
                    self.assertEqual(err.exception.stage,"edit" if verified else "capture")
                    self.assertEqual(err.exception.reason,("native_render_worker_" if verified else "narrative_camera_")+kind)

    def test_complete_single_result_is_not_reported_as_missing_second_after_edit_failure(self):
        doc={**SRC,"capturedSteps":1,"workflowMode":"one-complete-result"}
        G.recovery(doc)
        self.assertNotIn("第二",doc["recovery"]["missing"])


if __name__=="__main__":
    unittest.main()
