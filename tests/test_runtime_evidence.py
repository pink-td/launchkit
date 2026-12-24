import io
import unittest
from hashlib import sha256
from pathlib import Path
from stat import S_IFLNK
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from backend.runtime_evidence import inspect_snapshot

REV = "a" * 40
ROOT = f"app-{REV}"


def snapshot(entries, *, root=ROOT):
    zip_bytes = io.BytesIO()
    with ZipFile(zip_bytes, mode="w") as archive:
        for path, body in entries:
            if isinstance(path, ZipInfo):
                archive.writestr(path, body)
            else:
                archive.writestr(f"{root}/{path}", body)
    return zip_bytes.getvalue()


def inspect(data, *, digest=None, repo="demo/app"):
    with patch.object(Path, "open", return_value=io.BytesIO(data)):
        return inspect_snapshot("workbench/archive.zip", revision=REV,
                                archive_sha256=digest or sha256(data).hexdigest(), repo=repo)


class RuntimeEvidenceTests(unittest.TestCase):
    def test_real_browser_distribution_still_needs_dedicated_preflight(self):
        result = inspect(snapshot([("dist/index.html", "<title>Ready?</title>"),
                                   (".github/workflows/build.yml", "pull-request"), ("go.mod", "module m")]))
        self.assertEqual(result["candidate"], "existing_static_preflight")
        self.assertEqual(result["reason"], "committed_output_unverified")
        self.assertEqual(result["stages"]["build"], "not_attempted")
        self.assertFalse(result["previewReady"])
        self.assertFalse(result["executionAuthorized"])

    def test_container_declaration_has_priority_over_manifest_not_permission(self):
        result = inspect(snapshot([("Dockerfile", "FROM python:3.11"), ("uv.lock", "pins"),
                                   ("package.json", '{"scripts":{"start":"sensitive dummy text"}}'),
                                   ("index.html", "<title>not a health check</title>")]))
        self.assertEqual(result["candidate"], "repository_declaration")
        self.assertEqual(result["stage"], "capability")
        self.assertEqual(result["stages"]["capability"], "unavailable")
        self.assertFalse(result["executionAuthorized"])
        self.assertNotIn("sensitive", str(result))
        self.assertNotIn("python:3", str(result))

    def test_pin_is_a_hint_not_origin_evidence(self):
        digest = "b" * 64
        result = inspect(snapshot([("compose.yml", f"services:\n  studio:\n    image: example.test/site@sha256:{digest}")]))
        self.assertEqual(result["candidate"], "pinned_runnable_artifact_hint")
        self.assertEqual(result["facts"][-1]["artifactDigest"], f"sha256:{digest}")
        self.assertNotIn("example.test", str(result))
        self.assertEqual(result["stages"]["health"], "not_attempted")

    def test_tag_and_multiline_scalar_not_artifact_hint(self):
        for body in ("services:\n  studio:\n    image: example.test/site:latest",
                     "services:\n x-script: |\n    image: example.test/site@sha256:" + "c" * 64):
            with self.subTest(body=body):
                result = inspect(snapshot([("compose.yaml", body)]))
                self.assertEqual(result["candidate"], "repository_declaration")
                self.assertEqual(len(result["facts"]), 1)

    def test_generic_detection_not_frame_enumeration_or_execution(self):
        for manifest, lock in (("go.mod", "go.sum"), ("pyproject.toml", "uv.lock"), ("package.json", "yarn.lock")):
            result = inspect(snapshot([(manifest, "manifest"), (lock, "lock")]))
            self.assertEqual(result["candidate"], "generic_discovery")
            self.assertEqual(result["stage"], "capability")
            self.assertTrue(result["requiresVerifiedIsolation"])

    def test_nested_non_product_filenames_and_link_not_used(self):
        symlink = ZipInfo(f"{ROOT}/Cargo.toml")
        symlink.create_system = 3
        symlink.external_attr = (S_IFLNK | 0o777) << 16
        result = inspect(snapshot([("scripts/workflows/build.yml", "nothing"), ("tests/Dockerfile", "FROM x"),
                                   ("examples/dist/index.html", "demo"), (symlink, "/host/config"),
                                   ("readme.md", "image: example.test/site@sha256:" + "a" * 64)]))
        self.assertIsNone(result["candidate"])
        self.assertEqual(result["facts"], [])
        self.assertEqual(result["reason"], "no_supported_runtime_metadata")

    def test_archives_cannot_masquerade_as_other_revisions(self):
        self.assertEqual(inspect(snapshot([("Dockerfile", "FROM x")]), digest="b" * 64)["reason"],
                         "snapshot_sha256_mismatch")
        self.assertEqual(inspect(snapshot([("Dockerfile", "FROM x")], root=f"unrelated-{REV}"))["reason"],
                         "snapshot_metadata_unavailable")
        self.assertEqual(inspect(snapshot([("Dockerfile", "FROM x")], root=f"app-{'b' * 40}"))["reason"],
                         "snapshot_metadata_unavailable")
        self.assertEqual(inspect(b"not-a-zip")["reason"], "snapshot_metadata_unavailable")

    def test_duplicate_windows_path_is_not_ambiguous_metadata(self):
        result = inspect(snapshot([("Dockerfile", "FROM x"), ("DOCKERFILE", "FROM y")]))
        self.assertEqual(result["stages"]["metadata"], "unavailable")
        self.assertEqual(result["facts"], [])


if __name__ == "__main__":
    unittest.main()
