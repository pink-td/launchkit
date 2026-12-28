import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import score
from source import load, save, sha


class Rights(TestCase):
    def test_external_requires_evidence_and_scope(self):
        with TemporaryDirectory() as d, patch.dict(os.environ, LK_MUSIC=d):
            root = Path(d)
            wav = root/"test.wav"
            wav.write_bytes(b"fixture")
            spec = dict(license="DECLARED", commercial=True, sha256=sha(wav))
            save(root/"test.json", spec)
            self.assertNotIn("test", score.catalog())
            evidence = root/"terms.txt"
            evidence.write_text("test fixture for scoped consent", encoding="utf8")
            spec.update(scope="commercial-video-sync", source="fixture", confirmed=True,
                        evidence=evidence.name, evidenceHash=sha(evidence))
            save(root/"test.json", spec)
            rights = score.provenance({"licensed":"test"}, score.catalog())
            self.assertTrue(score.current_rights(rights))
            save(root/"test.json", dict(spec,confirmed=False))
            self.assertFalse(score.current_rights(rights))
            save(root/"test.json", spec)
            evidence.write_text("changed", encoding="utf8")
            self.assertFalse(score.current_rights(rights))

    def test_samples_reject_changes(self):
        root = Path(score.__file__).with_name("samples")
        manifest = load(root/"sources.json")
        self.assertEqual(len(score.checked_bank(root)["files"]),len(manifest["files"]))
        with patch.object(score,"sha",return_value="wrong"):
            with self.assertRaises(ValueError):
                score.checked_bank(root)
        with patch.object(score,"load",return_value=dict(manifest, license="")):
            with self.assertRaises(ValueError):
                score.checked_bank(root)
