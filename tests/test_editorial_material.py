"""Scoped synthetic screenshot stills, never video, source execution or network."""
import dataclasses
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile

from PIL import Image, ImageDraw
from backend import editorial_material as M, editorial_render as E
from backend.fallback_assets import discover


class EditorialMaterial(unittest.TestCase):
    did="diag-"+"7"*18
    rev="e"*40
    repo="examples/source"
    path="docs/screenshots/example.png"

    def fixture(self,root,*,size=(720,420),author="Fixture Author"):
        img=Image.new("RGB",size,"#e0efeb")
        pen=ImageDraw.Draw(img)
        w,h=size
        pen.rectangle((8,8,w-9,h-9),fill="#374e73")
        pen.ellipse((w//6,h//6,4*w//6,4*h//6),fill="#d89677")
        pen.rectangle((w//2,2*h//5,w-16,h-20),fill="#6ccb9e")
        with io.BytesIO() as data:
            img.save(data,format="PNG")
            raw=data.getvalue()
        z=Path(root)/"source.zip"
        base="source-"+self.rev+"/"
        with ZipFile(z,"w") as zz:
            zz.writestr(base+self.path,raw)
            zz.writestr(base+"LAUNCHKIT-ASSETS.json",json.dumps({
                "schema":"launchkit-documentary-assets/v1",
                "assets":[{"path":self.path,"license":"CC-BY-4.0","credit":author}]}))
        d=discover(z,repo=self.repo,revision=self.rev,archive_sha256=E.E.sha(z))
        self.assertEqual(len(d.assets),1,d.receipt)
        return d,raw

    def test_single_explicit_source_publishes_a_labelled_derived_jpeg(self):
        with tempfile.TemporaryDirectory(dir=E.ROOT/"workbench",prefix="material-test-") as d:
            with mock.patch.object(M,"DATA",Path(d)):
                source,raw=self.fixture(d)
                with self.assertRaisesRegex(E.EditorialBlocked,"editorial_needs_two_distinct_licensed_views"):
                    E._draft(source)
                doc=M.publish(source,did=self.did)
                entry=M.media_path(self.did,"poster.jpg")
                self.assertEqual(doc["schema"],"launchkit.editorial-material/v1")
                self.assertEqual(doc["status"],"licensed_still")
                self.assertFalse(doc["nativeProof"])
                self.assertFalse(doc["filmPass"])
                self.assertFalse(doc["releaseApproved"])
                self.assertFalse(doc["commerciallyApproved"])
                self.assertTrue(doc["publicationReviewRequired"])
                self.assertIn("No live interaction verified",doc["disclosure"])
                self.assertIn("Fixture Author",doc["onImageCredit"])
                self.assertIn("/blob/"+self.rev+"/",doc["asset"]["originalURL"])
                self.assertIn("LAUNCHKIT-ASSETS.json",doc["asset"]["rightsEvidenceURL"])
                self.assertEqual(doc["asset"]["license"],"CC-BY-4.0")
                self.assertEqual(doc["asset"]["sha256"],hashlib.sha256(raw).hexdigest())
                self.assertEqual(doc["posterSha256"],E.E.sha(entry))
                self.assertNotEqual(doc["posterSha256"],doc["asset"]["sha256"])
                with Image.open(entry) as im:
                    self.assertEqual((im.size,im.format),(E.CANVAS,"JPEG"))
                    self.assertNotIn("exif",im.info)
                    self.assertNotIn("icc_profile",im.info)
                source_check=next(c for c in doc["checks"] if c["role"]=="original-image")
                x,y,X,Y=source_check["pixelROI"]
                self.assertAlmostEqual((X-x)/(Y-y),720/420,places=2)
                self.assertEqual(set(c["role"] for c in doc["checks"]),{"original-image","disclosure","attribution"})
                self.assertEqual(M.publish(source,did=self.did)["posterSha256"],doc["posterSha256"])
                self.assertEqual(set(p.name for p in entry.parent.iterdir()),{"poster.jpg","review.json"})

    def test_uncropped_portrait_and_forged_inputs_fail_closed(self):
        with tempfile.TemporaryDirectory(dir=E.ROOT/"workbench",prefix="material-test-") as d:
            with mock.patch.object(M,"DATA",Path(d)):
                source,_=self.fixture(d,size=(420,720),author="Alain Example")
                forged=dataclasses.replace(source,assets=(dataclasses.replace(source.assets[0],
                                             data=source.assets[0].data+b"altered"),))
                with self.assertRaisesRegex(M.MaterialBlocked,"editorial_asset_metadata_invalid"):
                    M.publish(forged,did=self.did)
                with self.assertRaisesRegex(M.MaterialBlocked,"invalid_editorial_material_task"):
                    M.publish(source,did="../"+self.did)
                doc=M.publish(source,did=self.did)
                c=next(c for c in doc["checks"] if c["role"]=="original-image")
                x,y,X,Y=c["pixelROI"]
                self.assertAlmostEqual((X-x)/(Y-y),420/720,places=2)
                with self.assertRaisesRegex(M.MaterialBlocked,"editorial_material_media_not_found"):
                    M.media_path(self.did,"source.png")
                f=M.media_path(self.did,"poster.jpg")
                with f.open("ab") as fd:
                    fd.write(b"poster tamper")
                with self.assertRaisesRegex(M.MaterialBlocked,"editorial_material_receipt_or_poster_mismatch"):
                    M.media_path(self.did,"poster.jpg")

    def test_decoded_disclosure_is_not_just_metadata(self):
        with tempfile.TemporaryDirectory(dir=E.ROOT/"workbench",prefix="material-test-") as d:
            with mock.patch.object(M,"DATA",Path(d)):
                source,_=self.fixture(d)
                _,items=E._draft(source,min_assets=1)
                row,data=items[0]
                im,roi=E._frame(self.repo,1,1,row,data)
                M._stamp_text(im,row)
                forged=im.copy()
                pen=ImageDraw.Draw(forged)
                pen.rectangle(M.LABEL_ROI,fill="#101820")
                bad=Path(d)/"label-missing.jpg"
                forged.save(bad,format="JPEG",quality=93)
                with self.assertRaisesRegex(M.MaterialBlocked,"editorial_material_decoded_label_or_image_mismatch"):
                    M._verify(bad,im,roi,720/420)
