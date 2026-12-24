from __future__ import annotations

import unittest

from backend.screenshot_table import claims


PATH = "docs/images/README.md"
ROOT = """# Whiteboard Studio

Application source is MIT. Original tutorial prose, diagrams, and
repository screenshots are licensed under [CC BY 4.0](CONTENT-LICENSE.md).
External figures and trademarks retain their own rights.
"""
LICENSE = """# Content licence

Original tutorial text and graphics are licensed under
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).

Suggested attribution:
> Whiteboard Studio by Whiteboard Team, 2026, licensed under CC BY 4.0.

This notice does not relicense third-party papers, code, screenshots, or trademarks.
"""
TABLE = """# Repository screenshot record

The captures use dark mode and the default empty project. No patient data,
private research material, credentials, browser chrome, or unresolved
third-party media appear. The screenshots are project documentation covered
by the repository's CC BY 4.0 content licence.

| File | View | SHA-256 |
| --- | --- | --- |
| OPENhome.jpgCLOSE | Workshop homepage, 1440 by 900 pixels | OPENaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaCLOSE |
| OPENproject.webpCLOSE | Editing and project workspace, 1440 by 900 pixels | OPENbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbCLOSE |
| OPENmobile.pngCLOSE | Workshop homepage at 390 by 844 pixels | OPENccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccCLOSE |
| OPENstudy/sample.jpgCLOSE | Clinical review evidence, 1440 by 900 pixels | OPENddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddCLOSE |

A script verifies the SHA-256 capture records.
""".replace("OPEN", chr(96)).replace("CLOSE", chr(96))


class ScreenshotTableContracts(unittest.TestCase):
    def as_claims(self, table=TABLE, root=ROOT, license_doc=LICENSE, path=PATH):
        return claims(table, root, license_doc, path)

    def test_selects_only_two_explicitly_licensed_desktop_claims(self):
        home, workspace = self.as_claims()
        self.assertEqual((home.path, home.sha256, home.view_kind),
                         ("docs/images/home.jpg", "a" * 64, "homepage"))
        self.assertEqual((workspace.path, workspace.sha256, workspace.view_kind),
                         ("docs/images/project.webp", "b" * 64, "workspace"))
        self.assertEqual(home.license, "CC-BY-4.0")
        self.assertEqual(home.source, PATH)
        self.assertEqual(home.credit, "Whiteboard Studio by Whiteboard Team, 2026, licensed under CC BY 4.0.")

    def test_duplicate_path_or_digest_and_ambiguous_desktop(self):
        for source in (TABLE.replace("project.webp", "HOME.JPG"), TABLE.replace("b" * 64, "a" * 64),
                       TABLE.replace("mobile.png", "extra.png").replace("390 by 844", "1300 by 850")):
            self.assertEqual(self.as_claims(table=source), [])

    def test_all_conflicts_fail_closed(self):
        for root in (ROOT.replace("CC BY 4.0", "CC BY-NC 4.0"),
                     ROOT + "\nRepository screenshots are not licensed for republication.\n",
                     ROOT + "\nThe screenshot home.jpg needs separate permission.\n"):
            self.assertEqual(self.as_claims(root=root), [])
        self.assertEqual(self.as_claims(table=TABLE + "\nThe screenshot project.webp is non-commercial only."), [])
        self.assertEqual(self.as_claims(table=TABLE.replace("content licence.", "content licence for text only.")), [])
        self.assertEqual(self.as_claims(license_doc=LICENSE.replace("creativecommons.org", "example.invalid")), [])
        self.assertEqual(self.as_claims(license_doc=LICENSE + "\nSuggested attribution:\n> Other Studio by Someone Else, 2026, licensed under CC BY 4.0.\n"), [])

    def test_ext_and_unsafe_paths_rejected_nested_rows_not_candidates(self):
        for value in ("../home.jpg", "https://example.invalid/home.jpg", "nested/home.jpg", "COM1.jpg"):
            self.assertEqual(self.as_claims(table=TABLE.replace("home.jpg", value)), [])
        self.assertEqual(self.as_claims(path="docs/arbitrary/README.md"), [])

    def test_privacy_must_scope_same_captures(self):
        for needle in ("credentials, ", "unresolved\nthird-party media", "default empty project"):
            self.assertEqual(self.as_claims(table=TABLE.replace(needle, "generic information")), [])
        scattered = TABLE.replace("No patient data,", "\n\nNo patient data,")
        self.assertEqual(self.as_claims(table=scattered), [])
        self.assertEqual(self.as_claims(table=TABLE.replace("Editing and project workspace",
                                                            "Conference branding and project workspace")), [])

    def test_license_in_comments_and_code_cannot_admit(self):
        fence = chr(96) * 3
        for wrapper in (lambda s: "<!--\n" + s + "\n-->", lambda s: fence + "\n" + s + "\n" + fence):
            self.assertEqual(self.as_claims(root=wrapper(ROOT)), [])
            self.assertEqual(self.as_claims(table=wrapper(TABLE)), [])
        self.assertEqual(self.as_claims(license_doc=LICENSE.replace("Whiteboard Team", "me@example.invalid")), [])


if __name__ == "__main__":
    unittest.main()
