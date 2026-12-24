"""Two generated mock screenshots; no product code, network, or live workbench."""
import dataclasses
import hashlib
import io
from pathlib import Path
import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock
from zipfile import ZipFile

from backend import editorial_render as R
from backend.fallback_assets import discover
from PIL import Image, ImageDraw


@dataclasses.dataclass(frozen=True)
class Asset:
    path: str
    media_type: str
    width: int
    height: int
    sha256: str
    license: str
    credit: str
    license_source: str
    data: bytes


def _image(seed):
    with io.BytesIO() as buf:
        img = Image.new("RGB", (720,420), "#eff3f8" if seed == 0 else "#333f53")
        d = ImageDraw.Draw(img)
        for i in range(5):
            x = 40 + (i*68 if seed == 0 else i*118)
            color = ("#23414e", "#f9be5b", "#8379a1", "#e9878c", "#187a67")[i]
            d.rectangle((x,80+i*9,x+90,340-i*5), fill=color)
        d.text((38,20), "Synthetic screen: "+str(seed), fill="#5b7696")
        img.save(buf,format="PNG")
        return buf.getvalue()


def _bundle(duplicate=False):
    review = {"schema":"launchkit-documentary-assets/v1","status":"materials_found",
              "repo":"demo/report","revision":"1"*40,"archiveSha256":"f"*64,
              "source":"tracked_project_raster","nativeProof":False,"publicationReviewRequired":True,
              "assets":[]}
    built = []
    for i in range(2):
        data = _image(0 if duplicate else i)
        digest = hashlib.sha256(data).hexdigest()
        path = f"docs/screenshots/view-{i}.png"
        row = dict(path=path,mediaType="image/png",width=720,height=420,sha256=digest,
                   license="CC-BY-4.0",credit="Synthetic fixture creator",
                   licenseSource=path+".license",
                   licenseURL="https://creativecommons.org/licenses/by/4.0/")
        review["assets"].append(row)
        built.append(Asset(path,row["mediaType"],720,420,digest,row["license"],row["credit"],
                           row["licenseSource"],data))
    return SimpleNamespace(receipt=review,assets=tuple(built))


class Editorial(unittest.TestCase):
    did = "diag-8be55c4a80f11d0a25"

    def test_wrong_identity_or_rights_rejected_before_writes(self):
        b = _bundle()
        b.receipt["assets"][0]["licenseURL"] = "https://example.invalid/cc-by/"
        with self.assertRaisesRegex(R.EditorialBlocked, "editorial_asset_metadata_invalid"):
            R.render(b, did=self.did)
        with self.assertRaisesRegex(R.EditorialBlocked, "invalid_editorial_task_id"):
            R.render(_bundle(), did="../x")
        with self.assertRaisesRegex(R.EditorialBlocked, "editorial_asset_metadata_invalid"):
            R.render(_bundle(duplicate=True), did=self.did)

    def test_real_silent_mp4_and_decode_with_atomic_copy_delivery(self):
        for name in ("ffmpeg","ffprobe"):
            if not Path(R.E.tool(name)).is_file():
                self.skipTest("approved copy-local codec runtime not restored")
        local = R.E.secure(R.ROOT, "workbench")
        with tempfile.TemporaryDirectory(dir=local, prefix="editorial-test-") as d:
            with mock.patch.object(R,"DATA",Path(d)):
                fixture = _bundle()
                repo, rev = fixture.receipt["repo"], fixture.receipt["revision"]
                root = "report-"+rev+"/"
                fixed = Path(d)/"fixed.zip"
                manifest = {"schema":"launchkit-documentary-assets/v1", "assets":[
                    {k:entry[k] for k in ("path","license","credit")}
                    for entry in fixture.receipt["assets"]]}
                with ZipFile(fixed,"w") as builder:
                    builder.writestr(root+"LAUNCHKIT-ASSETS.json",json.dumps(manifest))
                    for asset in fixture.assets:
                        builder.writestr(root+asset.path,asset.data)
                b = discover(fixed,repo=repo,revision=rev,
                             archive_sha256=hashlib.sha256(fixed.read_bytes()).hexdigest())
                self.assertEqual(len(b.assets),2,b.receipt)
                m = R.render(b,did=self.did)
                self.assertTrue(m["assets"][0]["originalURL"].startswith(
                    f"https://github.com/{repo}/blob/{rev}/docs/screenshots/"))
                self.assertTrue(m["assets"][0]["rightsEvidenceURL"].endswith("/LAUNCHKIT-ASSETS.json"))
                path = R.media_path(self.did,"film.mp4")
                self.assertEqual(m["checks"][0]["atSeconds"],2.5)
                self.assertEqual(m["checks"][1]["atSeconds"],7.5)
                self.assertEqual(m["duration"],10.0)
                self.assertTrue(all(c["patchMeanError"]<3 for c in m["checks"]))
                self.assertFalse(m["filmPass"])
                self.assertFalse(m["nativeProof"])
                self.assertFalse(m["releaseApproved"])
                self.assertFalse(m["commerciallyApproved"])
                self.assertTrue(m["publicationReviewRequired"])
                self.assertEqual(m["audio"],"none")
                self.assertEqual(m["filmSha256"],R.E.sha(path))
                self.assertEqual(R.render(b,did=self.did)["filmSha256"],m["filmSha256"])
                changed = _bundle()
                changed.receipt["archiveSha256"] = "d"*64
                with self.assertRaisesRegex(R.EditorialBlocked, "editorial_existing_task_identity_mismatch"):
                    R.render(changed,did=self.did)
                with path.open("ab") as f:
                    f.write(b"tamper")
                with self.assertRaisesRegex(R.EditorialBlocked, "editorial_delivery_receipt_mismatch"):
                    R.media_path(self.did,"film.mp4")


if __name__ == "__main__":
    unittest.main()
