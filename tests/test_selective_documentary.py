"""Local-vs-complete evidence boundaries for oversized public source recovery."""
from __future__ import annotations

import hashlib
import io
import unittest
from types import SimpleNamespace
from PIL import Image

from backend import automatic_recovery as A, selective_documentary as D
from backend.editorial_render import _draft
from tests import test_screenshot_table as S

REPO="example/whiteboard"
REV="a"*40
DID="diag-"+"b"*18
TREE="c"*40


def _original(rgb):
    b=io.BytesIO()
    e=Image.Exif()
    e[270]="Synthetic metadata only"
    e[274]=1
    Image.new("RGB",(1440,900),rgb).save(b,format="JPEG",exif=e)
    return b.getvalue()


def bound():
    home,work=_original((25,40,73)),_original((80,107,160))
    table=(S.TABLE.replace("project.webp","project.jpg")
                  .replace("a"*64,hashlib.sha256(home).hexdigest())
                  .replace("b"*64,hashlib.sha256(work).hexdigest()))
    files={"README.md":S.ROOT.encode(),"CONTENT-LICENSE.md":S.LICENSE.encode(),
           S.PATH:table.encode(),"docs/images/home.jpg":home,"docs/images/project.jpg":work}
    witnesses=[dict(path=k,gitBlob=hashlib.sha1(f"blob {len(v)}\0".encode()+v).hexdigest(),
                    sha256=hashlib.sha256(v).hexdigest(),bytes=len(v)) for k,v in files.items()]
    return SimpleNamespace(tree=TREE,files=files,witnesses=witnesses)


def parent(**extra):
    return {**dict(schema="studio/public-github-diagnosis/v1",repo=REPO,revision=REV,id=DID,
        sourceClass="public-github",officialSource=f"https://codeload.github.com/{REPO}/zip/{REV}",
        status="failed",stage="download",reason="archive_exceeds_12_mib_budget",filmPass=False,
        snapshotAcquisition={"terminal":"archive_exceeds_12_mib_budget"}),**extra}


class SelectiveDocumentary(unittest.TestCase):
    def test_verified_pair_stays_alternative_not_full_source(self):
        package=D.selected_discovery(REPO,REV,bound())
        doc,stills=_draft(package)
        self.assertIsNone(doc["archiveSha256"])
        self.assertFalse(doc["sourceArchiveAcquired"])
        self.assertEqual(doc["sourceCoverage"],D.COVERAGE)
        self.assertEqual(len(doc["materialWitnesses"]),5)
        self.assertEqual(len(stills),2)
        self.assertEqual(doc["officialTree"],TREE)
        self.assertTrue(all(row["rasterProjection"].endswith("before-decode") for row,_ in stills))
        self.assertTrue(all(row["sha256"]!=row["originalSha256"] for row,_ in stills))
        self.assertTrue(all(b"Synthetic metadata only" not in data for _,data in stills))

    def test_tamper_same_path_and_bad_scope_disconnect(self):
        bad=bound()
        bad.files["docs/images/home.jpg"]+=b"tamper"
        with self.assertRaisesRegex(ValueError,"tracked_material_file_identity_mismatch"):
            D.selected_discovery(REPO,REV,bad)
        receipt=D.selected_discovery(REPO,REV,bound()).receipt
        recovered={**receipt,"nativeResultVerified":False}
        manifest={**receipt,"did":DID}
        self.assertTrue(D.matches(parent(),recovered,manifest))
        for delta in ({"materialBundleSha256":"d"*64},{"officialTree":"d"*40},{"archiveSha256":"a"*64},
                      {"sourceArchiveAcquired":True},{"revision":"1"*40}):
            self.assertFalse(D.matches(parent(),recovered,{**manifest,**delta}))
        self.assertFalse(D.matches(parent(reason="github_rate_or_permission_limit"),recovered,manifest))

    def test_only_genuine_oversize_can_check_official_files(self):
        from unittest.mock import Mock
        for d in (parent(stage="build"),parent(reason="public_repository_not_found_or_private"),
                  parent(snapshotAcquisition={}),parent(sourceClass="synthetic-local-fixture"),
                  parent(archiveSha256="a"*64),parent(officialSource="https://outside.invalid/")):
            notify=Mock()
            self.assertIsNone(A.run_selected(d,report=notify))
            notify.assert_not_called()


if __name__=="__main__":
    unittest.main()
