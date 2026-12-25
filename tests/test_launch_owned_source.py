"""Safeguard cleanup: only a verified primary movie can release its own source."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch

from backend import github_trial as G


class PublishedSourceCleanupTest(unittest.TestCase):
    def test_requires_same_public_run_and_present_matching_verified_movie(self):
        root=G.ROOT/"workbench"/"tmp"
        root.mkdir(exist_ok=True,parents=True)
        with TemporaryDirectory(dir=root,prefix="qa-source-cleanup-") as scratch:
            data=Path(scratch)
            did="diag-"+"a"*18;rid="b"*16
            digest="c"*64;video=b"only a local identity fixture, not a released film"
            wire=sha256(video).hexdigest()
            folder=data/"reels"/rid;folder.mkdir(parents=True)
            (folder/"film.mp4").write_bytes(video)
            package=dict(source=did,archiveSha256=digest,provenance="native-github-single-session",
                         sha256=wire,cut=dict(nativeDecodedChecks=["recorded check"]))
            (folder/"review.json").write_text(json.dumps(package),encoding="utf-8")
            report=dict(id=did,stage="delivery",status="candidate",sourceClass="public-github",
                        filmPass=True,nativeCandidate=rid,filmSha256=wire,archiveSha256=digest,
                        archiveName="owned-source-test.zip")
            owner=Mock()
            owner.cleanup.return_value=True
            with patch.object(G,"DATA",data):
                self.assertFalse(G._remove_successful_download(report,None))
                for differences in ({"status":"staged"},{"filmPass":False},{"sourceClass":"synthetic-local-fixture"},
                                    {"status":"author_candidate"},{"id":"diag-"+"e"*18},{"archiveSha256":"d"*64},
                                    {"filmSha256":"b"*64},{"nativeCandidate":"f"*16}):
                    self.assertFalse(G._remove_successful_download(report|differences,owner))
                owner.cleanup.assert_not_called()
                self.assertTrue(G._remove_successful_download(report,owner))
                owner.cleanup.assert_called_once_with(archived=True,digest=digest,archive_name="owned-source-test.zip")
                self.assertEqual((folder/"film.mp4").read_bytes(),video)
