import asyncio
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

import intent
import product_value as value
from writers import select_frontend


class Product(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        archive = folder / "source.zip"
        (folder / "info.json").write_text('{"repo":"demo/sample"}')
        with ZipFile(archive, "w") as z:
            for module in ("", "app/", "app/preview/", "apple/"):
                z.writestr("rev/" + module + "package.json", '{"scripts":{"build":"bundle"}}')
        def claim(path):
            return dict(claim="preview document", example="read title", status="source_only",
                        pending="verify", evidence=[dict(path=path, kind="result", line=13, quote="title")])
        raw = dict(sourceIndex=dict(repository="hash", claims=[
            claim(x + "src/view.ts") for x in ("app/preview/", "apple/", "")]))
        self.report = value.with_entries(raw, archive)
        self.claims = self.report["sourceIndex"]["claims"]
        self.assertNotIn("entries", raw["sourceIndex"]["claims"][0])

    def test_deepest_owner_and_trace(self):
        self.assertEqual([c["entries"] for c in self.claims], [["app/preview"], ["apple"], ["."]])
        item = intent.pitch_sources(self.report)["sourceIndex"]["claims"][0]
        self.assertNotIn("example", item)
        from positioning import assignment
        self.assertNotIn("read title", assignment(self.report, ""))
        self.assertEqual(item["implementation"][0]["line"], 13)
        self.assertEqual(item["implementation"][0]["quote"], "title")

    def test_multiple_quotes_and_unrelated_results(self):
        option = dict(anchors=["read title", "preview"], change="read title in preview",
                      demonstration="interaction")
        value.verify(option, self.claims[:1])
        value.verify(dict(option, demonstration="invocation"), [dict(self.claims[0], entries=[])])
        self.assertEqual(option["anchors"], ["preview"])
        with self.assertRaises(ValueError):
            value.verify(dict(option, change="sample makes everything easier"),
                         [dict(self.claims[0], claim="sample: preview document")])
        for change in (dict(change="work fast"), dict(change="read title"), dict(demonstration="source review")):
            with self.assertRaises(ValueError):
                value.verify(dict(option, **change), self.claims[:1])
        with self.assertRaises(ValueError):
            value.verify(option, self.claims[:2])
        with self.assertRaises(ValueError):
            value.verify(option, [self.claims[0], dict(self.claims[0], claim="filter", example="sort")])

    def test_no_cross_entry_optional_or_stale_module(self):
        position = dict(options=[dict(sources=[0])], recommendation=0)
        story = dict(requests=[dict(sourceId=0, priority="must"), dict(sourceId=1, priority="optional")])
        check = lambda: value.check_orders(story, self.report["sourceIndex"], position)
        with self.assertRaises(ValueError):
            check()
        story["requests"].pop()
        check()
        inventory = dict(frontends=[dict(module="apple"), dict(module="app/preview")])
        def choose():
            return asyncio.run(select_frontend(None, story, dict(module="apple"), inventory))
        self.assertEqual(choose(), "app/preview")
        inventory["frontends"].pop()
        with self.assertRaises(ValueError):
            choose()
        story["requests"][0]["sourceId"] = 1
        with self.assertRaises(ValueError):
            check()

    def test_trial_directory(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for path in (str(root / "trial"), "relative"):
            result = subprocess.run([sys.executable, "-S", "-c", "import service;print(service.REG)"],
                cwd=Path(__file__).parent, env=dict(os.environ, LK_TRIAL_ROOT=path),
                text=True, capture_output=True)
            if path == "relative":
                self.assertIn("project storage must be absolute", result.stderr)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(Path(result.stdout.strip()), root / "trial" / "registry.db")


    def test_shot_audit_rejects_bad_scenes_and_generic_position(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, Mock
        position = dict(options=[dict(sources=[0])], recommendation=0)
        order = dict(sourceId=0, action="open preview")
        direct = AsyncMock(return_value=dict(requests=[order]))
        check = dict(scene=0, supported=False, reason="response only")
        negative = dict(specific=True, basis="preview", checks=[check])
        for row in (dict(check, scene=False), dict(check, reason=""), dict(check, supported=1)):
            with self.assertRaises(ValueError):
                value.review_result(dict(negative, checks=[row]), 1)
        with self.assertRaises(ValueError):
            value.review_result(negative, 2)
        passed = dict(negative, checks=[dict(check, supported=True)])
        t = SimpleNamespace(note=Mock(), decide=AsyncMock(side_effect=[
            negative, passed, dict(negative, specific=False), negative, negative]))
        def run():
            return asyncio.run(value.preflight(t, self.report, position, direct))
        self.assertEqual(run()["feasibilityReview"], passed)
        self.assertIn("response only", direct.await_args.args[0])
        with self.assertRaisesRegex(ValueError, "退回营销"):
            run()
        with self.assertRaisesRegex(ValueError, "拍摄要求"):
            run()
        self.assertEqual(t.note.call_count, 5)

    def test_only_narrow_after_supported_core(self):
        def shot(priority, source=0):
            return dict(priority=priority, sourceId=source, before="list", action="move", after="sorted")
        review = dict(checks=[dict(scene=i, supported=i!=1) for i in range(3)])
        draft = dict(requests=[shot("must"), shot("replaceable"), shot("optional", 1)])
        selected = value.narrow(draft, review)
        self.assertEqual(selected["withdrawnScenes"], [1, 2])
        self.assertNotIn("镜1", selected["brief"])
        self.assertEqual(len(selected["feasibilityReview"]["checks"]), 1)
        self.assertEqual(len(draft["requests"]), 3)
        for variant in ([shot("must"), shot("must"), shot("optional")],
                        [shot("must"), shot("replaceable", 2), shot("optional")],
                        [shot("must"), shot("optional"), shot("must")]):
            self.assertIsNone(value.narrow(dict(requests=variant), review))
