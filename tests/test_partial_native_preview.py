"""Synthetic public-shaped receipts, not application activity or production data."""
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from zipfile import ZipFile, ZIP_STORED

from backend import partial_native_preview as P
from PIL import Image, ImageDraw
from tools.preview_contract import health


def _write(path,obj):
    path.write_text(json.dumps(obj),encoding="utf-8")


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _image(value, ctrl=False):
    with io.BytesIO() as b:
        image = Image.new("RGB",P.NATIVE_SIZE,"#263340")
        d = ImageDraw.Draw(image)
        d.rectangle((304,225,1294,780),fill="#172435")
        for i,n in enumerate(value):
            y = 325+i*100
            x = 490
            d.rectangle((x,y,x+n*18,y+51),fill=("#8bcaef","#fbe3a4","#a4edbd")[i])
            d.text((1120,y+6),str(n),fill="#f4f7f9")
        if ctrl:
            d.rectangle((20,20,60,40),fill="#ffe8a1")
        image.save(b,format="JPEG",quality=92)
        return b.getvalue()


class PartialNative(unittest.TestCase):
    did = "diag-1cb50055e102ec348b"
    rev = "a"*40
    repo = "fixture-local/stills"
    where = "docs/preview.html"
    sha_runner = "d"*64

    def _inputs(self,base,variant):
        archive = base/"snapshot.zip"
        with ZipFile(archive,"w") as z:
            z.writestr("stills-"+self.rev+"/docs/preview.html","Fixture strings")
        archive_digest = P.E.sha(archive)
        wanted = [9,24,16]
        result = [9,16,24]
        if variant=="theme-only":
            result = wanted
        before,after = _image(wanted),_image(result,True)
        control,replay = _image(wanted,True),_image(result)
        if variant=="wrong-replay":
            replay = _image([8,14,23])
        f = base/"take00.clip"
        with ZipFile(f,"w",compression=ZIP_STORED) as z:
            z.writestr("0.jpg",before)
            z.writestr("1.jpg",after)
        artifacts = {}
        for role,data in (("control",control),("replay",replay)):
            fn = "take00-"+role+".jpg"
            (base/fn).write_bytes(data)
            artifacts[role] = {"file":fn,"sha256":_digest(data)}
        area = [.50,.50,.52,.55]
        surface = dict(kind="native-table-sort",beforeSig="a"*64,afterSig="b"*64)
        if variant=="unstructured":
            surface["kind"]="focus-is-not-business"
        row = dict(id=0,file=f.name,times=[0,1],hash=P.E.sha(f),effect=area,
                   point=[.1,.1],control=[.1,.1,.1,.1],op="click",kind="button",
                   label="Sort",value="",pixels=1047,proved=True,after="Sorted rows",
                   change="Sorted rows",before="",steps=[], capture="sampled_result",
                   nativeSurface=surface,nativeTargetROI=area)
        evidence = dict(file=f.name,sha256=row["hash"],capture="sampled_result",
                        intermediateFrames=0, matched=["Sorted rows"], negativeAndReplay=artifacts,
                        region=area,targetROI=area,pixels=1047,surface=surface)
        preview = health(self.where,response_url="https://preview.invalid/"+self.where,status=200,
                         current_url="https://preview.invalid/"+self.where,served=True,viewport_ready=True,
                         document_checked=True)
        trial = dict(schema="launchkit.offline_trial/v1",repo=self.repo,revision=self.rev,runId=self.did,
                     runnerSha256=self.sha_runner,archiveSha256=archive_digest,status="verified",
                     reason="repeatable_visible_result",failureStage=None,offline=True,filmPass=False,
                     browser=dict(sandboxRequested=True,offlineRouting=True),evidence=[evidence],runs=[
                         {"entry":self.where,"previewHealth":preview,"attempts":[dict(
                          stage="verified",reason="repeatable_visible_result",take=0)]}])
        _write(base/"trial.json",trial)
        _write(base/"takes.json",[row])
        if variant=="witness-tamper":
            with (base/"take00-control.jpg").open("ab") as p:
                p.write(b"tampered")
        receipt = dict(schema="studio/public-github-diagnosis/v1",sourceClass="public-github",
                       id=self.did,repo=self.repo,revision=self.rev,archiveSha256=archive_digest,
                       archiveName=archive_digest+".zip",officialSource=
                       f"https://codeload.github.com/{self.repo}/zip/{self.rev}",status="partial",
                       stage="capture",singleActionVerified=True,filmPass=False,
                       runnerSha256=self.sha_runner,receiptSha256=P.E.sha(base/"trial.json"),
                       previewHealth={**preview,"archiveSha256":archive_digest})
        if variant=="bad-trial-digest":
            receipt["receiptSha256"]="e"*64
        if variant=="bad-preview":
            receipt["previewHealth"]["backendVerified"]=True
        if variant=="not-public":
            receipt["sourceClass"]="synthetic-local-fixture"
        (base/"diagnoses").mkdir()
        _write(base/"diagnoses"/(self.did+".json"),receipt)
        return archive

    def _check(self, variant, *, encode):
        workbench = P.E.secure(P.ed.ROOT,"workbench")
        with tempfile.TemporaryDirectory(dir=workbench,prefix="partial-native-test-") as d:
            base = Path(d)
            archive = self._inputs(base,variant)
            with mock.patch.multiple(P,DATA=base,
                    allowed_job=lambda p,i:p==base and i==self.did,
                    allowed_archive=lambda p:p==archive,
                    job_dir=lambda did:base,
                    archive_path=lambda name:archive):
                if encode:
                    result=P.render(self.did)
                    self.assertFalse(result["filmPass"])
                    self.assertFalse(result["motionVerified"])
                    self.assertFalse(result["fullWorkflowVerified"])
                    self.assertFalse(result["commerciallyApproved"])
                    self.assertTrue(result["nativeActionExcerptVerified"])
                    self.assertEqual(result["kind"],"native-action-stills")
                    self.assertEqual(result["audio"],"none")
                    self.assertEqual(result["duration"],10.0)
                    self.assertEqual(len(result["checks"]),2)
                    self.assertLess(result["proof"]["sourceContrast"]["negativeVsBefore"],1)
                    self.assertEqual(result["filmSha256"],P.E.sha(P.media_path(self.did,"film.mp4")))
                else:
                    with mock.patch.object(P.ed,"_encode",side_effect=AssertionError("invalid evidence reached encoder")):
                        with self.assertRaises(P.PartialBlocked):
                            P.render(self.did)
                    self.assertFalse((base/"partial-native-preview").exists())

    def test_dated_excerpt_only_uses_proved_empty_history_and_separated_synthetic_cells(self):
        from tools import native_dated_record_proof as D
        key="id:history"
        region=[.45,.41,.31,.02]
        surface=dict(kind=D.KIND,scope=D.SCOPE,key=key,datedFormKey="id:read-form",date="2026-01-19",
                     value="72.5",unit="kg",syntheticInputs=True,associationOnly=True,literalText=False,
                     dateROI=[.34,.41,.08,.02],valueROI=[.57,.41,.05,.02],
                     rowROI=[.50,.41,.85,.04],resultROI=region)
        surface["beforeSig"]=D._sig({"key":key,"rows":[]})
        surface["afterSig"]=D._sig({"key":key,"rows":[surface]})
        proof=dict(surface=surface,targetROI=region,independentReplays=2,hoverUnchanged=True)
        row=dict(op="dated_record",value="dated:a")
        area=P._coords(region)
        cells=P._dated_excerpt_cells(row,proof,area)
        self.assertEqual(len(cells),2)
        # Sensitive-neighbour placeholder is outside both real cells and
        # must never appear in the rendered still, despite being inside area.
        source=Image.new("RGB",P.NATIVE_SIZE,(255,0,255))
        for c in cells:
            source.paste((10,200,20),c)
        screen,_=P._dated_frame(source,cells,1)
        thumb=screen.resize((192,108))
        self.assertFalse(any(thumb.getpixel((x,y))==(255,0,255) for x in range(192) for y in range(108)))
        for change in ({"syntheticInputs":False},{"syntheticInputs":"yes"},{"beforeSig":"a"*64},
                       {"afterSig":"b"*64},{"valueROI":surface["dateROI"]},{"dateROI":[.1,.4,.06,.02]},
                       {"associationOnly":False},{"datedFormKey":"unknown form"},{"value":"73.0"}):
            with self.subTest(change=change),self.assertRaises(P.PartialBlocked):
                P._dated_excerpt_cells(row,{**proof,"surface":{**surface,**change}},area)
        for altered in ({**proof,"independentReplays":1},{**proof,"hoverUnchanged":False}):
            with self.assertRaises(P.PartialBlocked):
                P._dated_excerpt_cells(row,altered,area)

    def test_verified_samples_encode_declared_stills_not_motion(self):
        for tool in ("ffmpeg","ffprobe"):
            if not Path(P.E.tool(tool)).is_file():
                self.skipTest("copy-local codec runtime not restored")
        self._check("good",encode=True)

    def test_state_and_provenance_negatives_are_fail_closed(self):
        for variant in ("theme-only","wrong-replay","unstructured","witness-tamper",
                        "bad-trial-digest","bad-preview","not-public"):
            with self.subTest(variant=variant):
                self._check(variant,encode=False)


if __name__=="__main__":
    unittest.main()
