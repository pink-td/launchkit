import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from backend.fallback_assets import discover


REPO = "owner/whiteboard"
REV = "1" * 40
ROOT = "whiteboard-" + REV
PATH = "docs/screenshots/canvas.png"
CC_BY = b"SPDX-FileCopyrightText: 2026 Whiteboard Team\nSPDX-License-Identifier: CC-BY-4.0\n"
CC_ZERO = CC_BY.replace(b"CC-BY-4.0", b"CC0-1.0")


def picture(size=(640, 360), *, pnginfo=None):
    out = io.BytesIO()
    Image.new("RGB", size, (17, 33, 66)).save(out, format="PNG", pnginfo=pnginfo)
    return out.getvalue()


def manifest(path=PATH, license="CC-BY-4.0", credit="2026 Whiteboard Team"):
    return json.dumps({"schema": "launchkit-documentary-assets/v1", "assets": [
        {"path": path, "license": license, "credit": credit}
    ]}).encode()


def reuse(*rules):
    result = "version = 1\n"
    for scope, license_id, holder in rules:
        result += ("[[annotations]]\n"
                   f"path = {json.dumps(scope)}\n"
                   'precedence = "aggregate"\n'
                   f"SPDX-License-Identifier = {json.dumps(license_id)}\n"
                   f"SPDX-FileCopyrightText = {json.dumps(holder)}\n")
    return result.encode()


class FallbackAssetTests(unittest.TestCase):
    def run_archive(self, files, expected=None):
        # Keep the synthetic fixture strictly inside this checkout.
        with tempfile.TemporaryDirectory(prefix=".documentary-test-", dir=Path(__file__).parent) as folder:
            path = Path(folder) / "fixture.zip"
            with ZipFile(path, "w") as archive:
                for name, blob in files.items():
                    archive.writestr(ROOT + "/" + name, blob)
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
            return discover(path, repo=REPO, revision=REV, archive_sha256=expected or actual)

    def test_published_screenshot_table_is_an_exact_sanitized_pair(self):
        from tests import test_screenshot_table as S
        from backend.editorial_render import _draft, EditorialBlocked
        def jpg(ink,orientation=1):
            with io.BytesIO() as f:
                e=Image.Exif()
                e[274]=orientation
                e[270]="Opaque synthetic field"
                Image.new("RGB",(1440,900),ink).save(f,format="JPEG",exif=e)
                return f.getvalue()
        first,second=jpg((17,33,66)),jpg((34,51,84))
        home,work="docs/images/home.jpg","docs/images/project.jpg"
        table=(S.TABLE.replace("project.webp","project.jpg")
                        .replace("a"*64,hashlib.sha256(first).hexdigest())
                        .replace("b"*64,hashlib.sha256(second).hexdigest()))
        inputs={home:first,work:second,S.PATH:table.encode(),"README.md":S.ROOT.encode(),
                "CONTENT-LICENSE.md":S.LICENSE.encode()}
        got=self.run_archive(inputs)
        self.assertEqual([a.path for a in got.assets],[home,work])
        for a,raw in zip(got.assets,(first,second)):
            self.assertNotIn(b"Opaque synthetic field",a.data)
            self.assertEqual(a.original_sha256,hashlib.sha256(raw).hexdigest())
            self.assertNotEqual(a.original_sha256,a.sha256)
        _,draft=_draft(got)
        self.assertEqual(draft[0][0]["originalSha256"],hashlib.sha256(first).hexdigest())
        self.assertEqual(draft[0][0]["normalizedRasterSha256"],got.assets[0].sha256)
        got.receipt["assets"][0].pop("originalSha256")
        with self.assertRaisesRegex(EditorialBlocked,"editorial_asset_projection_identity_invalid"):
            _draft(got)
        for negative in ({work:jpg((22,40,77))},{home+".license":CC_ZERO},
                         {"docs/images/LICENSE.md":b"unresolved","README.md":S.ROOT.encode()}):
            with self.subTest(negative=tuple(negative)):
                self.assertFalse(self.run_archive({**inputs,**negative}).assets)
        # Matching raw declaration still may not publish a rotated input.
        rotated=jpg((34,51,84),orientation=6)
        replaced=table.replace(hashlib.sha256(second).hexdigest(),hashlib.sha256(rotated).hexdigest())
        refused=self.run_archive({**inputs,work:rotated,S.PATH:replaced.encode()})
        self.assertFalse(refused.assets)
        self.assertIn("documentary_exif_orientation_not_upright",refused.receipt["rejections"])

    def test_literal_manifest_provenance(self):
        raster = picture()
        d = self.run_archive({PATH: raster, "LAUNCHKIT-ASSETS.json": manifest()})
        self.assertEqual(d.receipt["status"], "materials_found")
        self.assertIs(d.receipt["nativeProof"], False)
        self.assertIs(d.receipt["publicationReviewRequired"], True)
        self.assertEqual(d.assets[0].data, raster)
        self.assertEqual(d.assets[0].sha256, hashlib.sha256(raster).hexdigest())
        self.assertEqual(d.assets[0].credit, "2026 Whiteboard Team")
        self.assertEqual(d.receipt["assets"][0]["licenseSource"], "LAUNCHKIT-ASSETS.json")
        self.assertEqual(d.receipt["assets"][0]["licenseURL"], "https://creativecommons.org/licenses/by/4.0/")
        json.dumps(d.receipt)

    def test_explicit_sidecar_beats_unscoped_claims(self):
        d = self.run_archive({PATH: picture(), PATH + ".license": CC_ZERO, "LICENSE": b"MIT"})
        self.assertEqual(d.assets[0].license, "CC0-1.0")
        self.assertEqual(d.assets[0].license_source, PATH + ".license")
        d = self.run_archive({PATH: picture(), "LICENSE": b"CC0-1.0", "README.md": b"![screenshot](https://host.invalid/pic.png)"})
        self.assertFalse(d.assets)

    def test_conflicting_rights_and_noncommercial_refused(self):
        d = self.run_archive({PATH: picture(), PATH + ".license": CC_ZERO, "LAUNCHKIT-ASSETS.json": manifest()})
        self.assertEqual(d.receipt["rejections"], {"conflicting_asset_rights": 1})
        d = self.run_archive({PATH: picture(), "LAUNCHKIT-ASSETS.json": manifest(license="CC-BY-NC-4.0")})
        self.assertEqual(d.receipt["rejections"], {"unsupported_asset_rights": 1})

    def test_digest_unsafe_path_and_ambiguous_archive(self):
        d = self.run_archive({PATH: picture(), PATH + ".license": CC_BY}, expected="a" * 64)
        self.assertEqual(d.receipt["reason"], "archive_digest_mismatch")
        d = self.run_archive({PATH: picture(), "docs/../extra.png": picture()})
        self.assertEqual(d.receipt["reason"], "archive_path")
        d = self.run_archive({PATH: picture(), PATH.upper(): picture(), PATH + ".license": CC_BY})
        self.assertEqual(d.receipt["reason"], "ambiguous_archive_path")

    def test_unsafe_raster_and_documentary_names(self):
        unsafe = "docs/screenshots/customer-profile.png"
        d = self.run_archive({unsafe: picture(), unsafe + ".license": CC_BY, PATH: b"<svg/>", PATH + ".license": CC_BY})
        self.assertEqual(d.receipt["rejections"], {"not_documentary_image": 1, "unreadable_image_or_license": 1})
        meta = PngInfo()
        meta.add_text("Author", "private.invalid")
        for raw in (picture(pnginfo=meta), picture(size=(64, 32)), picture() + b"private"):
            with self.subTest(raw=raw[:20]):
                d = self.run_archive({PATH: raw, PATH + ".license": CC_BY})
                self.assertFalse(d.assets)

    def test_duplicate_bytes_and_external_or_personal_credit(self):
        src = picture()
        second = "docs/screenshots/view.png"
        d = self.run_archive({PATH: src, PATH + ".license": CC_BY, second: src, second + ".license": CC_BY})
        self.assertEqual(len(d.assets), 1)
        self.assertEqual(d.receipt["rejections"], {"duplicate_image": 1})
        d = self.run_archive({PATH: src, "LAUNCHKIT-ASSETS.json": manifest(credit="name@example.invalid")})
        self.assertFalse(d.assets)
        d = self.run_archive({PATH: src, "LAUNCHKIT-ASSETS.json": manifest(path="https://host.invalid/image.png")})
        self.assertFalse(d.assets)

    def test_filename_extension_must_match_magic(self):
        d = self.run_archive({"docs/screenshots/canvas.jpg": picture(), "docs/screenshots/canvas.jpg.license": CC_BY})
        self.assertFalse(d.assets)

    def test_reuse_exact_and_narrow_recursive_scope(self):
        nested = "docs/screenshots/workflow/finish.png"
        effectively_unlicensed = "docs/demo/take.png"
        d = self.run_archive({
            PATH: picture(), nested: picture(size=(800, 480)),
            effectively_unlicensed: picture(), "docs/screenshots/profile.png": picture(),
            "REUSE.toml": reuse((["docs/screenshots/**", PATH], "CC-BY-4.0", "2026 Whiteboard Team")),
        })
        self.assertEqual({x.path for x in d.assets}, {PATH, nested})
        self.assertTrue(all(x.license_source == "REUSE.toml" for x in d.assets))
        self.assertEqual(d.receipt["potentialRasterWithoutScopedDeclaration"], 1)
        self.assertNotIn(effectively_unlicensed, json.dumps(d.receipt))

    def test_reuse_broad_never_grants_and_conflict_fails_closed(self):
        for broad in ("*", "**", "docs/**", "docs/screenshots/*.png"):
            with self.subTest(pattern=broad):
                d = self.run_archive({PATH: picture(), "REUSE.toml": reuse((broad, "CC0-1.0", "Whiteboard Team"))})
                self.assertFalse(d.assets)
                self.assertEqual(d.receipt["potentialRasterWithoutScopedDeclaration"], 1)
        d = self.run_archive({PATH: picture(), "REUSE.toml": reuse(
            (PATH, "CC-BY-4.0", "2026 Whiteboard Team"),
            ("**", "CC-BY-NC-4.0", "Third Party"))})
        self.assertFalse(d.assets)
        self.assertEqual(d.receipt["rejections"], {"conflicting_asset_rights": 1})

    def test_reuse_and_sidecar_or_manifest_conflicts(self):
        config = reuse((PATH, "CC0-1.0", "2026 Whiteboard Team"))
        for other_source in ({PATH + ".license": CC_BY}, {"LAUNCHKIT-ASSETS.json": manifest()}):
            with self.subTest(source=other_source.keys()):
                d = self.run_archive({PATH: picture(), "REUSE.toml": config, **other_source})
                self.assertFalse(d.assets)
                self.assertEqual(d.receipt["rejections"], {"conflicting_asset_rights": 1})
        d = self.run_archive({PATH: picture(), "REUSE.toml": config, PATH + ".license": CC_ZERO})
        self.assertEqual(len(d.assets), 1)
        self.assertEqual(d.receipt["potentialRasterWithoutScopedDeclaration"], 0)

    def test_malformed_or_unlicensed_reuse_declaration(self):
        for content in (b"version=1\nannotations=[1]", b"version=2\n", b"version=1\n[[bad"):
            with self.subTest(content=content):
                self.assertFalse(self.run_archive({PATH: picture(), "REUSE.toml": content}).assets)
        d = self.run_archive({PATH: picture(), "REUSE.toml": reuse(
            (PATH, "MIT", "Whiteboard Team"))})
        self.assertFalse(d.assets)
        self.assertEqual(d.receipt["rejections"], {"unsupported_asset_rights": 1})


if __name__ == "__main__":
    unittest.main()
