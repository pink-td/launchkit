"""Tiny receipt-only fixtures; real pixel decoding is covered by local acceptance runs."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from tools.evidence_check import PHASES, Unverified, audit


DID = "diag-" + "1" * 18
RID = "2" * 16
OTHER = "3" * 16
REV = "4" * 40


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def jpeg_stub(payload):
    # The fixture supplies only a byte-format sentinel. No backend/browser is run.
    return b"\xff\xd8" + payload * 95 + b"\xff\xd9"


class EvidenceReview(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(prefix="studio-evidence-check-")
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.data = self.root / "workbench"
        self.job = self.data / "holdouts" / DID
        self.nar = self.job / "narrative"
        self.reel = self.data / "reels" / RID
        self.calls = []
        for p in (self.nar, self.reel, self.data / "diagnoses", self.data / "holdouts" / "input"):
            p.mkdir(parents=True)
        archive = b"fixture archive"
        self.artifact = self.data / "holdouts" / "input" / (digest(archive) + ".zip")
        self.artifact.write_bytes(archive)
        core = {"repo": "examples/track", "revision": REV, "archiveSha256": digest(archive)}
        self.task = {**core, "id": DID, "schema": "studio/public-github-diagnosis/v1",
                     "firstPass": False, "runnerSha256": "5" * 64, "stage": "delivery",
                     "reason": "candidate_saved", "nativeCandidate": RID,
                     "secretFixtureFieldMustNotLeak": r" not-a-public-path C:\local\private "}
        self.trial = {**core, "runId": DID, "schema": "launchkit.offline_trial/v1", "offline": True,
                      "status": "verified", "filmPass": False, "runnerSha256": self.task["runnerSha256"]}
        self.clip = self.nar / "take00.clip"
        jpegs = [jpeg_stub(bytes([v])) for v in range(6)]
        with zipfile.ZipFile(self.clip, "w") as z:
            for n, jpeg in enumerate(jpegs):
                z.writestr(f"{n}.jpg", jpeg)
        group = {"kind": "native-live-text", "key": "actual-result", "beforeSig": "ready", "afterSig": "new"}
        roi = [.40, .35, .30, .1]
        phase = {"id": 0, "beginSec": 0., "endSec": 1.2, "resultSec": 1.2, "actionSec": .24,
                 "firstResultSec": .9, "beginFrameIndex": 0, "endFrameIndex": 5, "resultFrameIndex": 5,
                 "actions": [{"op": "click", "atSec": .24}], "resultROI": roi,
                 "surface": group, "rawCDPFrames": 3, "pixels": 42}
        phase["proof"] = {"independentReplays": 2, "negativeHoverFocusDidNotProduceResult": True,
                          "separateLiveReplayMatchedContinuousTake": True,
                          "controlFrame": self.shot("control-step00.jpg", jpeg_stub(b"c")),
                          "replayFrame": self.shot("replay-step00.jpg", jpeg_stub(b"r"))}
        secs = [0., .24, .38, .66, .9, 1.2]
        clip = {"file": self.clip.name, "sha256": digest(self.clip.read_bytes()), "seconds": secs,
                "times": [s / secs[-1] for s in secs], "totalNativeIntermediateFrames": 3,
                "frameSources": ["screenshot", "cdp", "screenshot", "cdp", "cdp", "screenshot"]}
        self.narrative = {**core, "id": DID, "schema": "launchkit.narrative_capture/v1", "sameSession": True,
                          "status": "verified", "trialRunnerSha256": self.trial["runnerSha256"],
                          "validation": {"approvedForFinalEncoder": True}, "clip": clip, "steps": [phase],
                          "resultFrame": {**self.shot("native-result.jpg", jpegs[-1]), "index": 5}}
        film = b"\x00\x00\x00\x10ftyp" + b"fixture"
        self.movie = self.reel / "film.mp4"
        self.movie.write_bytes(film)
        self.checks = [dict(frame=f, sourceIndex=5, sourceROI=roi, screenROI=[30, 70, 125, 28],
                            sourceFile=self.clip.name, sourceSha256=clip["sha256"],
                            decodedPatchSha256="6" * 64) for f in (30, 45)]
        self.review = {**core, "id": RID, "source": DID, "schema": "studio/native-campaign/v1",
                       "provenance": "native-github-single-session", "technicalCandidate": True,
                       "duration": 15.0, "bytes": len(film), "sha256": digest(film),
                       "sourceClipSha256": clip["sha256"], "cut": {"nativeDecodedChecks": self.checks},
                       "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1920,
                                    "height": 1080, "avg_frame_rate": "30/1"}]}
        self.seal()

    def shot(self, name, data):
        (self.nar / name).write_bytes(data)
        return {"file": name, "sha256": digest(data)}

    @staticmethod
    def save(p, obj):
        data = json.dumps(obj).encode()
        p.write_bytes(data)
        return digest(data)

    def seal(self):
        self.task["receiptSha256"] = self.review["trialSha256"] = self.narrative["trialSha256"] = self.save(
            self.job / "trial.json", self.trial)
        self.task["narrativeSha256"] = self.review["narrativeSha256"] = self.save(
            self.nar / "narrative.json", self.narrative)
        self.task["filmSha256"] = self.review["sha256"]
        self.save(self.reel / "review.json", self.review)
        self.save(self.data / "diagnoses" / (DID + ".json"), self.task)

    def decode(self, film, checks, workspace):
        self.assertEqual(film, self.movie)
        self.assertEqual(checks, self.checks)
        self.assertEqual(workspace, self.root)
        self.calls.append(True)

    def verify(self, **kw):
        return audit(DID, workspace=self.root, decoder=kw.pop("decoder", self.decode), **kw)

    def test_bound_five_phase_report_is_read_only(self):
        before = {p: p.read_bytes() for p in self.data.rglob("*") if p.is_file()}
        report = self.verify(expected_revision=REV)
        self.assertEqual(report["status"], "complete")
        self.assertFalse(report["commercialApproval"])
        self.assertFalse(report["source"]["originalFirstPass"])
        self.assertEqual([report["phases"][k]["status"] for k in PHASES], ["verified"] * 5)
        self.assertEqual(report["phases"]["finalPicture"]["decodedRegions"], 2)
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn("not-a-public-path", json.dumps(report))
        self.assertEqual(before, {p: p.read_bytes() for p in self.data.rglob("*") if p.is_file()})

    def test_incorrect_revision_or_modified_archive_stops_before_decoder(self):
        self.assertEqual(self.verify(expected_revision="7" * 40)["source"]["reason"], "commit_differs_from_expected")
        self.artifact.write_bytes(b"tampered")
        self.assertIn("checksum", self.verify()["source"]["reason"])
        self.assertFalse(self.calls)

    def task_owned_cleanup(self):
        name = "owned-"+DID+"-"+"a"*24+".zip"
        self.task.update(status="candidate", filmPass=True, sourceClass="public-github",
            sourceCleanup="removed-owned-source-after-delivery", archiveBytes=self.artifact.stat().st_size,
            archiveName=name, officialSource="https://codeload.github.com/examples/track/zip/"+REV)
        self.task["snapshotAcquisition"]=dict(snapshotIsTaskOwned=True,terminal="verified_complete_snapshot",
            archiveBytes=self.task["archiveBytes"],partialBytesReused=False)
        self.artifact.unlink()
        self.seal()
        return self.artifact.parent / name

    def test_owned_source_cleanup_keeps_full_recording_and_film_checks(self):
        p=self.task_owned_cleanup()
        report=self.verify(expected_revision=REV)
        self.assertEqual(report["status"], "artifacts_verified_archive_cleaned")
        self.assertEqual(report["source"]["status"], "recorded_archive_cleaned")
        self.assertFalse(report["source"]["archiveRehashed"])
        self.assertFalse(p.exists())
        self.assertEqual([report["phases"][k]["status"] for k in PHASES], ["verified"] * 5)
        self.assertEqual(len(self.calls), 1)

    def test_cleanup_does_not_admit_wrong_checkout_or_missing_witness(self):
        p=self.task_owned_cleanup()
        p.write_bytes(b"unexpected archive")
        refused=self.verify()
        self.assertEqual(refused["source"]["status"],"unverified")
        self.assertFalse(self.calls)
        p.unlink()
        original=self.task["officialSource"]
        self.task["officialSource"]="https://example.invalid/zip/"+REV
        self.seal()
        self.assertEqual(self.verify()["source"]["status"],"unverified")
        self.assertFalse(self.calls)
        self.task["officialSource"]=original
        self.seal()
        (self.nar / "control-step00.jpg").unlink()
        r=self.verify()
        self.assertEqual(r["status"],"incomplete")
        self.assertEqual(r["phases"]["negativeControl"]["status"],"unverified")

    def test_missing_negative_keeps_others_but_never_completes(self):
        (self.nar / "control-step00.jpg").unlink()
        r = self.verify()
        self.assertEqual(r["status"], "incomplete")
        self.assertEqual(r["phases"]["negativeControl"]["status"], "unverified")
        self.assertEqual(r["phases"]["independentReplay"]["status"], "verified")
        self.assertEqual(r["phases"]["finalPicture"]["status"], "verified")

    def test_same_film_bytes_in_other_task_are_rejected(self):
        folder = self.reel.parent / OTHER
        folder.mkdir()
        (folder / "film.mp4").write_bytes(self.movie.read_bytes())
        self.save(folder / "review.json", {**self.review, "id": OTHER, "source": "diag-" + "8" * 18})
        proof = self.verify(film=OTHER)
        self.assertEqual(proof["phases"]["finalPicture"]["reason"], "film_does_not_belong_to_this_task_and_recording")
        self.assertFalse(self.calls)

    def test_native_motion_and_independent_replays_cannot_be_inferred(self):
        step = self.narrative["steps"][0]
        step["proof"]["independentReplays"] = 1
        self.seal()
        self.assertEqual(self.verify()["phases"]["independentReplay"]["status"], "unverified")
        step["actions"][0]["op"] = "focus"
        self.seal()
        self.assertEqual(self.verify()["phases"]["action"]["reason"], "no_bound_native_operation")
        self.assertEqual(len(self.calls), 1)

    def test_two_different_encoded_result_frames_and_live_pixel_check_required(self):
        self.checks[1]["frame"] = self.checks[0]["frame"]
        self.seal()
        self.assertEqual(self.verify()["phases"]["finalPicture"]["reason"], "each_result_needs_two_distinct_encoded_frames")
        self.checks[1]["frame"] = 53
        self.seal()

        def mismatch(*_):
            raise Unverified("decoded_picture_differs_from_saved_pixel_checksum")

        r = self.verify(decoder=mismatch)
        self.assertEqual(r["status"], "incomplete")
        self.assertIn("checksum", r["phases"]["finalPicture"]["reason"])

    def test_encoder_gate_rejects_identical_original_frames_before_the_final_movie(self):
        from backend.product_campaign import Blocked, require_verified_original_take
        require_verified_original_take(self.nar, self.narrative)
        with zipfile.ZipFile(self.clip) as z:
            members={n:z.read(n) for n in z.namelist()}
        members["5.jpg"]=members["0.jpg"]
        with zipfile.ZipFile(self.clip, "w") as z:
            for name, jpeg in members.items():
                z.writestr(name, jpeg)
        self.narrative["clip"]["sha256"]=digest(self.clip.read_bytes())
        self.narrative["resultFrame"].update(self.shot("native-result.jpg",members["0.jpg"]))
        self.review["sourceClipSha256"]=self.narrative["clip"]["sha256"]
        self.seal()
        with self.assertRaises(Blocked) as bad:
            require_verified_original_take(self.nar,self.narrative)
        self.assertEqual((bad.exception.stage,bad.exception.reason),("capture","before_and_after_frames_identical"))
        self.assertEqual(self.verify()["phases"]["action"]["reason"],"before_and_after_frames_identical")
        self.assertFalse(self.calls)

    def test_pause_leadin_must_show_the_original_clock_moving_before_click(self):
        from backend.product_campaign import Blocked, require_verified_original_take
        phase=self.narrative["steps"][0]
        phase["actionSec"]=.50
        phase["actions"]=[{"op":"timer_transport","probe":"timer:pause","atSec":.50}]
        phase["surface"].update(kind="native-timer",scope="native-clock-transport-v1",
                                phase="timer:pause",direction=-1,baselineSeconds=1497,observedSeconds=1497)
        with zipfile.ZipFile(self.clip) as z:
            pre=digest(z.read("2.jpg"))
        lead=dict(beforeSeconds=1498,immediatelyBeforeClickSeconds=1497,
                  immediatelyBeforeClickIndex=2,immediatelyBeforeClickSec=.38,
                  immediatelyBeforeClickSha256=pre)
        phase["nativeClockPauseLeadin"]=lead
        require_verified_original_take(self.nar,self.narrative)
        for key,value in [("immediatelyBeforeClickIndex",3),("beforeSeconds",1496),
                          ("immediatelyBeforeClickSha256","1"*64)]:
            original=lead[key]
            lead[key]=value
            with self.subTest(key=key),self.assertRaises(Blocked) as err:
                require_verified_original_take(self.nar,self.narrative)
            self.assertTrue(err.exception.reason.startswith("timer_leadin_"))
            lead[key]=original

    def test_source_filename_escape_cannot_replace_witness(self):
        bad = copy.deepcopy(self.narrative["steps"][0]["proof"]["controlFrame"])
        bad["file"] = "../../private.jpg"
        self.narrative["steps"][0]["proof"]["controlFrame"] = bad
        self.seal()
        self.assertEqual(self.verify()["phases"]["negativeControl"]["status"], "unverified")


if __name__ == "__main__":
    unittest.main()
