import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from backend.source_recovery_brief import build


REPO = "owner/board"
REV = "1" * 40
DID = "diag-" + "2" * 18


def job(**change):
    return {"schema": "studio/public-github-diagnosis/v1", "id": DID, "repo": REPO, "revision": REV,
            "sourceClass": "public-github", "officialSource": f"https://codeload.github.com/{REPO}/zip/{REV}",
            "status": "failed", "stage": "startup", "reason": "isolated_preview_not_ready", "filmPass": False,
            **change}


class SourceBriefTests(unittest.TestCase):
    def setup_archive(self, members, root=None):
        temp = TemporaryDirectory(dir=Path(__file__).parent, prefix=".studio-metadata-test-")
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "archive.zip"
        with ZipFile(path, "w") as archive:
            for member, content in members.items():
                archive.writestr((root or "board-" + REV) + "/" + member, content)
        archive_digest = hashlib.sha256(path.read_bytes()).hexdigest()
        return path, {"archiveSha256": archive_digest, "archiveName": path.name, "archiveBytes": path.stat().st_size}

    def test_verified_archive_exposes_metadata_only(self):
        path, tags = self.setup_archive({
            "README.md": b"notes private marker NOT TO BE SHOWN",
            "docs/getting-started.md": b"initial help",
            "frontend/package.json": b"{\"apiKey\": \"do not surface\"}",
            "frontend/index.html": b"<html><script>unsafe text no rendering</script></html>",
            "LICENSE.md": b"license text not projected",
            ".env": b"secret",
            "docs/customer_data.md": b"private",
        })
        d = build(job(**tags), path)
        self.assertEqual(d["archiveCoverage"], "verified-archive")
        self.assertEqual(d["archiveSha256"], tags["archiveSha256"])
        self.assertEqual(d["sourceUrl"], f"https://github.com/{REPO}/tree/{REV}")
        pairs = [(s["kind"], s["member"]) for s in d["sources"]]
        self.assertEqual(pairs, [("documentation", "README.md"), ("documentation", "docs/getting-started.md"),
                                 ("build-declaration", "frontend/package.json"), ("page-candidate", "frontend/index.html"),
                                 ("license", "LICENSE.md")])
        for row in d["sources"]:
            self.assertEqual(len(row["sha256"]), 64)
            self.assertEqual(row["url"], f"https://github.com/{REPO}/blob/{REV}/{row['member']}")
        raw = json.dumps(d)
        for marker in ("private marker", "apiKey", "script", "secret", "customer"):
            self.assertNotIn(marker, raw)
        self.assertIs(d["previewOpened"], False)
        self.assertFalse(any(d[k] for k in ("nativeResultVerified", "filmPass", "releaseApproved")))

    def test_replace_size_and_ambiguous_roots_are_refused(self):
        path, tags = self.setup_archive({"README.md": b"safe"})
        good = job(**tags)
        for decorated in ({**good, "archiveSha256": "0" * 64}, {**good, "archiveBytes": len(path.read_bytes()) + 7},
                          {**good, "archiveName": "other.zip"}):
            result = build(decorated, path)
            self.assertEqual(result["archiveCoverage"], "archive-unverified")
            self.assertIsNone(result["archiveSha256"])
            self.assertEqual(result["sources"], [])
        for rows, root in (({"README.md": b"a", "Readme.md": b"b"}, None),
                           ({"README.md": b"a", "../index.html": b"b"}, None),
                           ({"README.md": b"a"}, "board-" + "2" * 40)):
            alternate, evidence = self.setup_archive(rows, root)
            result = build(job(**evidence), alternate)
            self.assertEqual(result["archiveCoverage"], "archive-unverified")
            self.assertFalse(result["sources"])

    def test_fixed_missing_archive_preserves_actual_failure_only(self):
        for reason in ("archive_exceeds_12_mib_budget", "snapshot_download_timed_out"):
            info = job(stage="download", reason=reason, sourceBranch="release/next", archiveSha256=None)
            d = build(info)
            self.assertEqual(d["archiveCoverage"], "pinned-source-only")
            self.assertEqual(d["reason"], reason)
            self.assertEqual(d["sourceBranch"], "release/next")
            self.assertIsNone(d["archiveSha256"])
            self.assertEqual(d["sources"], [])
            self.assertIs(d["previewOpened"], False)
        self.assertIsNone(build(job(stage="download", officialSource="http://example.invalid/")))

    def test_preview_open_only_for_same_hash_receipt_existing_page(self):
        path, tags = self.setup_archive({"README.md": b"safe", "index.html": b"<html />"})
        opened = {"schema": "studio/observed-preview/v1", "archiveSha256": tags["archiveSha256"],
                  "backendVerified": False, "entries": [{"entry": "index.html", "visibleNodes": 10, "eligiblePlans": 0}]}
        d = job(**tags, stage="result", receiptSha256="3" * 64, observedPreviews=opened)
        self.assertIs(build(d, path)["previewOpened"], True)
        for change in ({"archiveSha256": "4" * 64}, {"backendVerified": True},
                       {"entries": [{"entry": "replaced.html"}]}):
            self.assertIs(build({**d, "observedPreviews": {**opened, **change}}, path)["previewOpened"], False)
        self.assertIs(build({**d, "receiptSha256": None}, path)["previewOpened"], False)
        self.assertIs(build(d)["previewOpened"], False)

    def test_dont_substitute_for_any_existing_media(self):
        for change in ({"filmPass": True}, {"status": "candidate"}, {"nativeCandidate": "public_id"},
                       {"automaticRecovery": {"editorial": {"status": "material"}}},
                       {"automaticRecovery": {"partialAction": {"status": "candidate"}}},
                       {"authorRelease": {"version": "fixed"}},
                       {"sourceClass": "synthetic-local-fixture"}):
            self.assertIsNone(build(job(**change)))


if __name__ == "__main__":
    unittest.main()
