"""Own synthetic images and optional small local MP4s. No user recordings."""
from __future__ import annotations

import importlib.util
import io
import zipfile
import os
from pathlib import Path
import shutil
import subprocess
import sys
import types
import unittest
from unittest.mock import patch
import uuid

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/"tools"/"recording_match.py"
sys.path.insert(0,str(ROOT/".runtime"))
from PIL import Image,ImageDraw
import numpy as np

S=importlib.util.spec_from_file_location("recording_match",SRC)
rec=importlib.util.module_from_spec(S)
S.loader.exec_module(rec)
ROI=[.667,.471,.36,.29]
CTRL=[.34,.35,.1,.08]


def demo(position,mode="same"):
    image=Image.new("RGB",(1600,1000),"#f6f9fb")
    d=ImageDraw.Draw(image)
    d.rectangle((38,26,1562,109),fill="#1c2638")
    d.rectangle((45,135,450,920),outline="#7b9cac",width=3)
    d.rectangle((480,135,1520,920),outline="#64748b",width=3)
    for n in range(22):
        y=151+n*33
        d.rectangle((75,y,165+(20*n)%170,y+13),fill="#667996")
        d.rectangle((190+(4*n)%50,y,328+(6*n)%100,y+13),fill="#26334a")
    for n in range(9):
        x=526+n*106
        d.rectangle((x,160,x+80,187),fill="#5464a9")
        d.rectangle((x,760,x+45+(n*7)%32,788),fill="#33384c")
    d.rectangle((788,328,1350,615),outline="#719356",width=5)
    d.rectangle((position,410,position+159,526),fill="#0046bd")
    if mode=="occluded":
        d.rectangle((778,318,1362,632),fill="#444")
    if mode=="unrelated":
        d.rectangle((0,0,1600,1000),fill="#aaa")
        d.ellipse((788,328,1350,615),fill="#111")
    if mode=="other-context":
        d.rectangle((0,0,750,960),fill="#3f1411")
    return image


def jpg(im):
    f=io.BytesIO()
    im.save(f,"JPEG",quality=94)
    return f.getvalue()


def frames(*source):
    return np.stack([np.asarray(im.convert("L").resize((rec.SAMPLE_W,rec.SAMPLE_H),Image.Resampling.BOX))
                    for im in source])


def choices():
    pre=demo(840)
    first=demo(920)
    second=demo(1000)
    post=demo(1080)
    return pre,first,second,post


def compare(sequence):
    pre,_,_,post=choices()
    return rec.compare_frames(frames(*sequence),jpg(pre),jpg(post),ROI,CTRL,len(sequence)/rec.HZ)


class PairingTests(unittest.TestCase):
    def test_local_ordered_same_ui_has_manual_match_with_timestamps(self):
        pre,m1,m2,post=choices()
        r=compare([pre]*3+[m1,m2]+[post]*4)
        self.assertEqual(r["status"],"matched",r)
        self.assertLess(r["startSec"],r["resultSec"])
        self.assertLess(r["resultSec"],r["endSec"])
        self.assertEqual(len(r["evidence"]["motionSamples"]),2)
        self.assertTrue(r["evidence"]["replayOrEditingNotExcluded"])

    def test_hard_cut_stays_human_candidate(self):
        pre,_,_,post=choices()
        r=compare([pre]*3+[post]*3)
        self.assertEqual(r["reason"],"both_anchors_found_but_transition_unverified")
        self.assertEqual(r["status"],"unmatched")
        self.assertFalse(r["reviewCandidate"]["automaticUse"])

    def test_crossfade_not_accepted(self):
        pre,_,_,post=choices()
        r=compare([pre]*3+[Image.blend(pre,post,.30),Image.blend(pre,post,.67)]+[post]*3)
        self.assertEqual(r["status"],"unmatched")
        self.assertEqual(r["reason"],"both_anchors_found_but_transition_unverified")

    def test_reverse_order_is_rejected(self):
        pre,m1,m2,post=choices()
        r=compare([post]*3+[m2,m1]+[pre]*3)
        self.assertEqual(r["reason"],"after_state_precedes_before")

    def test_frozen_replay_and_one_frame_cannot_prove_both(self):
        pre,_,_,post=choices()
        for seq in ([pre]*6,[pre]*4+[post],[post]*6):
            r=compare(seq)
            self.assertEqual(r["reason"],"both_verified_native_states_not_held")

    def test_occlusion_and_unrelated_do_not_pass(self):
        pre,m1,m2,post=choices()
        for seq in ([pre]*3+[m1,m2]+[demo(1080,"occluded")]*4,[demo(840,"unrelated")]*7,
                    [pre]*3+[demo(930,"other-context")]+[post]*4):
            r=compare(seq)
            self.assertEqual(r["status"],"unmatched")

    def test_repeated_occurrences_not_uniquely_matched(self):
        pre,m1,m2,post=choices()
        unit=[pre]*3+[m1,m2]+[post]*4
        self.assertEqual(compare(unit+unit)["reason"],"multiple_indistinguishable_occurrences")

    def test_job_flags_immutable_under_match_or_no_reference(self):
        pre,m1,m2,post=choices()
        did="diag-"+"1"*18
        key="b"*16
        sha="a"*64
        ref={"step":1,"before":jpg(pre),"after":jpg(post),"resultROI":ROI,"control":CTRL,
             "beforeFrameIndex":0,"resultFrameIndex":8,"beforeSha256":sha,"resultSha256":sha,
             "nativeClipSha256":sha,"narrativeSha256":sha,"narrativeDir":"narrative","archiveSha256":sha}
        meta={"role":"action","sha256":sha,"probe":{"width":800,"height":500},"duration":2.25}
        backend=types.ModuleType("backend")
        ff=types.ModuleType("backend.evidence_reel")
        ff.tool=lambda n:"fake"
        with patch.dict(sys.modules, {"backend":backend,"backend.evidence_reel":ff}), \
                patch.object(rec,"_recording",return_value=(Path("unopened-fixture.mp4"),meta)), \
                patch.object(rec,"stamp",return_value=sha), \
                patch.object(rec,"decode_video",return_value=frames(*([pre]*3+[m1,m2]+[post]*4))):
            with patch.object(rec,"_job_reference",side_effect=rec.Reject("same_task_verified_native_reference_missing")):
                r=rec.match_job(did,key)
                self.assertEqual(r["status"],"no_reference")
                self.assertFalse(r["mayConsiderForSupplement"])
            with patch.object(rec,"_job_reference",return_value=[ref]):
                r=rec.match_job(did,key)
                self.assertEqual(r["status"],"matched",r)
                self.assertEqual(r["matchedStep"],1)
                self.assertEqual(r["source"],"user-provided-recording")
                self.assertTrue(r["mayConsiderForSupplement"])
                self.assertTrue(r["manualReviewRequired"])
                for k in ("filmPass","automaticProof","verifiedBusinessResult","sourceAuthenticityProved","commercialApproved"):
                    self.assertFalse(r[k],k)


    def test_capture_directory_accepts_only_default_or_bound_attempt(self):
        self.assertEqual(rec._capture_dir({}),"narrative")
        self.assertEqual(rec._capture_dir({"narrativeDir":"narrative-attempt-012345abcdef"}),
                         "narrative-attempt-012345abcdef")
        for choice in ("",None,"narrative/../narrative","../narrative","narrative-attempt-012345ABCDEf",
                       "narrative-attempt-000000000000/other","C:\\elsewhere","narrative-attempt-123"):
            with self.subTest(choice=choice):
                with self.assertRaisesRegex(rec.Reject,"same_task_native_capture_name_invalid"):
                    rec._capture_dir({"narrativeDir":choice})

    def test_job_reference_uses_selected_attempt_and_never_falls_back(self):
        did="diag-"+"c"*18
        choice="narrative-attempt-012345abcdef"
        other="narrative"
        digest="a"*64
        proto="b"*64
        media="c"*64
        base=Path("/fixed")
        root=base/"holdouts"/did
        trial=root/"trial.json"
        job=base/"diagnoses"/(did+".json")
        pre,_,_,post=choices()
        zbuf=io.BytesIO()
        zopen=zipfile.ZipFile
        with zopen(zbuf,"w") as z:
            z.writestr("0.jpg",jpg(pre));z.writestr("1.jpg",jpg(pre));z.writestr("2.jpg",jpg(post))
        bases={"repo":"mock/capture","revision":"d"*40,"archiveSha256":digest}
        def narrative(path_name):
            return dict(bases,schema="launchkit.narrative_capture/v1",id=did,status="partial",sameSession=True,
                        trialSha256=digest,trialRunnerSha256=proto,captureName=path_name,
                        clip={"file":"take00.clip","sha256":media,"seconds":[0.,.35,.82]},
                        steps=[{"id":0,"beginSec":0.,"resultSec":.82,"beginFrameIndex":0,"resultFrameIndex":2,
                                "resultROI":ROI,"control":CTRL,
                                "proof":{"independentReplays":2,"negativeHoverFocusDidNotProduceResult":True,
                                         "controlFrame":{"file":"control-step00.jpg","sha256":digest},
                                         "replayFrame":{"file":"replay-step00.jpg","sha256":digest}}}])
        docs={trial:dict(bases,status="verified",filmPass=False,runId=did,runnerSha256=proto),
              job:dict(bases,id=did,narrativeDir=choice,narrativeSha256=digest,receiptSha256=digest),
              root/choice/"narrative.json":narrative(choice),root/other/"narrative.json":narrative(other)}
        names=[root/name/leaf for name in (choice,other)
               for leaf in ("take00.clip","control-step00.jpg","replay-step00.jpg")]
        accesses=[]
        def join(p,*parts):
            value=p.joinpath(*parts)
            accesses.append(value)
            return value
        ff=types.ModuleType("backend.evidence_reel")
        ff.secure=join
        ff.read=lambda p,n:docs[p]
        ff.sha=lambda p:media if p.name.endswith(".clip") else digest
        core=types.ModuleType("backend.core")
        core.DATA=base
        backend=types.ModuleType("backend")
        with patch.dict(sys.modules,{"backend":backend,"backend.core":core,"backend.evidence_reel":ff}), \
                patch.object(Path,"is_file",lambda p:p in docs or p in names), \
                patch.object(Path,"stat",lambda p:types.SimpleNamespace(st_size=40000)), \
                patch.object(rec.zipfile,"ZipFile",lambda path:zopen(io.BytesIO(zbuf.getvalue()))):
            rows=rec._job_reference(did)
            self.assertEqual(rows[0]["narrativeDir"],choice)
            self.assertEqual(rows[0]["resultSha256"],__import__("hashlib").sha256(jpg(post)).hexdigest())
            self.assertFalse(any(root/other in p.parents for p in accesses))
            selected=root/choice/"narrative.json"
            docs[job]["narrativeSha256"]="e"*64
            with self.assertRaisesRegex(rec.Reject,"same_task_native_reference_identity_mismatch"):
                rec._job_reference(did)
            docs[job]["narrativeSha256"]=digest
            docs.pop(selected)
            accesses.clear()
            with self.assertRaisesRegex(rec.Reject,"same_task_verified_native_reference_missing"):
                rec._job_reference(did)
            self.assertFalse(any(root/other in p.parents for p in accesses))
            docs[job]["narrativeDir"]="../elsewhere"
            accesses.clear()
            with self.assertRaisesRegex(rec.Reject,"same_task_native_capture_name_invalid"):
                rec._job_reference(did)
            self.assertFalse(any(p.name=="elsewhere" for p in accesses))


@unittest.skipUnless(os.environ.get("LK_RECORDING_FFMPEG_TEST")=="1","explicitly opted in to tiny local synthetic MP4")
class VideoSmoke(unittest.TestCase):
    def test_small_real_mp4_decode_and_match(self):
        matches=list((ROOT/".runtime"/"imageio_ffmpeg"/"binaries").glob("*.exe"))
        self.assertEqual(len(matches),1)
        ff=matches[0]
        pre,m1,m2,post=choices()
        incoming=[im.resize((640,400),Image.Resampling.BOX) for im in [pre]*3+[m1,m2]+[post]*4]
        outdir=ROOT/"workbench"/"tmp"/("recording-match-fixture-"+uuid.uuid4().hex[:12])
        self.assertTrue(outdir.parent.is_dir())
        self.assertEqual(outdir.parent.resolve(),outdir.parent)
        self.assertTrue(outdir.resolve().is_relative_to(ROOT/"workbench"/"tmp"))
        self.assertGreater(shutil.disk_usage(ROOT).free,350*1024**2)
        outdir.mkdir(exist_ok=False)
        path=outdir/"synthetic.mp4"
        try:
            raw=b"".join(im.tobytes() for im in incoming)
            p=subprocess.run([str(ff),"-hide_banner","-nostdin","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24",
                              "-s","640x400","-framerate","4","-i","pipe:0","-c:v","libx264","-threads","1",
                              "-crf","14","-pix_fmt","yuv420p","-movflags","+faststart",str(path)],
                             input=raw,capture_output=True,timeout=20,check=False)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertLess(path.stat().st_size,1024*1024)
            actual=rec.decode_video(path,ff,640,400,9/4)
            r=rec.compare_frames(actual,jpg(pre),jpg(post),ROI,CTRL,9/4)
            self.assertEqual(r["status"],"matched",r)
            with self.assertRaises(rec.Reject) as caught:
                rec.decode_video(path,ff,640,360,9/4)
            self.assertEqual(caught.exception.reason,"recording_is_not_the_same_unobstructed_viewport_scale")
        finally:
            if path.exists():
                path.unlink()
            outdir.rmdir()
