"""Offline unit tests for exact author browser release selection and packaging."""
from hashlib import sha256
from io import BytesIO
import unittest
from zipfile import ZipFile

from tools import pinned_browser_release as P


REPO = "sample-lab/local-table"
REV = "1" * 40
HTML = b"<!doctype html><html><title>Local Table</title><script type=module>void 0;</script></html>"
BASE = "/repos/" + REPO
NAME = "local-table-v1.2.0.html"


def digest(blob):
    return "sha256:" + sha256(blob).hexdigest()


def asset(name=NAME, identity=2, **options):
    return {**dict(id=identity, name=name, state="uploaded", size=len(HTML), digest=digest(HTML)), **options}


def metadata(assets, revision=REV, **options):
    release={**dict(id=3, immutable=True, draft=False, prerelease=False, tag_name="v1.2.0",
                    assets=assets, target_commitish=REV), **options}
    objects={
        BASE+"/releases?per_page=30&page=1":[release],
        BASE+"/git/ref/tags/v1.2.0":{"ref":"refs/tags/v1.2.0","object":{"type":"commit","sha":revision}},
    }
    return objects.__getitem__


class PinnedBrowserReleaseTest(unittest.TestCase):
    def test_standalone_bytes_are_preserved_in_exact_revision(self):
        first, details=P.normalize_html(HTML,REPO,REV,digest(HTML),NAME)
        second,_=P.normalize_html(HTML,REPO,REV,digest(HTML),NAME)
        self.assertEqual(first,second)
        with ZipFile(BytesIO(first)) as z:
            self.assertEqual(z.namelist(),["local-table-"+REV+"/index.html"])
            self.assertEqual(z.read(z.namelist()[0]),HTML)
        self.assertEqual(details["sourceEntry"],NAME)
        self.assertEqual(details["sourceDigest"],digest(HTML))
        self.assertEqual(details["derivedSha256"],sha256(first).hexdigest())
        self.assertFalse(details["reproducedSourceBuild"])

    def test_metadata_selects_one_bounded_standalone(self):
        c=P.candidate(REPO,REV,metadata([asset("README.html",10),asset("SHA256SUMS.txt",11),asset()]))
        self.assertEqual((c["assetId"],c["name"],c["sourceFormat"],c["revision"]),(2,NAME,"single-html",REV))

    def test_mutable_prerelease_and_mismatched_tag_are_not_eligible(self):
        for source in (metadata([asset()],immutable=False),metadata([asset()],prerelease=True),
                       metadata([asset()],revision="2"*40)):
            with self.assertRaisesRegex(P.Refuse,"release_exact_immutable_tag_not_found"):
                P.candidate(REPO,REV,source)

    def test_missing_digest_and_oversize_are_rejected_before_download(self):
        bad=metadata([asset(digest=None),asset("workbench.html",14,size=P.MAX_HTML+1)])
        with self.assertRaisesRegex(P.Refuse,"release_browser_asset_not_found"):
            P.candidate(REPO,REV,bad)

    def test_zip_and_html_together_are_ambiguous(self):
        with self.assertRaisesRegex(P.Refuse,"release_browser_asset_ambiguous"):
            P.candidate(REPO,REV,metadata([asset(),asset("local-table-browser.zip",12)]))

    def test_document_without_embedded_app_or_with_external_entry_is_rejected(self):
        prefix=b"<!doctype html><title>Local</title>"
        for bad in (
            prefix+b"<p>Release notes</p>",
            prefix+b"<script src=missing.js></script>",
            prefix+b"<script>void 0;</script><base href=https://example.invalid/>",
            prefix+b"<script>void 0;</script><meta http-equiv=refresh content='0;url=/elsewhere'>",
            prefix+b"<script type=speculationrules>{}</script><script>void 0;</script>",
            prefix+b"<script>void 0;</script>"+bytes([0]),
        ):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(P.Refuse,"release_html_not_standalone"):
                    P.normalize_html(bad,REPO,REV,digest(bad),NAME)

    def test_html_digest_mismatch_is_not_packaged(self):
        with self.assertRaisesRegex(P.Refuse,"release_asset_digest_mismatch"):
            P.normalize_html(HTML+b" ",REPO,REV,digest(HTML),NAME)
