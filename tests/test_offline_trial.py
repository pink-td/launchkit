"""Offline gate unit tests. Optional real Edge: set LK_OFFLINE_BROWSER_TEST=1."""
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import unittest
import uuid
import zipfile

BASE = Path(__file__).resolve().parents[1]
CLI = BASE / "tools" / "offline_trial.py"
REV = "abcdef0123456789abcdef0123456789abcdef01"
REPO = "fixture/sample"
ROOT_NAME = "sample-" + REV
SPEC = importlib.util.spec_from_file_location("offline_trial", CLI)
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


def packed(data, root=ROOT_NAME):
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w") as z:
        for name, body in data.items():
            z.writestr(root + "/" + name, body)
    f.seek(0)
    return f


def control(tag="button", typ="button", label="Calculate total", hint="", **kw):
    return dict(i=0, tag=tag, type=typ, label=label, hint=hint, form=False, opts=[], value="", min="", max="",
                id="", box=[40, 40, 100, 45]) | kw


class GateTests(unittest.TestCase):
    def test_archive_root_and_paths(self):
        s = gate.Snapshot(packed({"index.html": "ok", "Secret.json": "guarded", "../../host.js": "forbidden"}), REPO, REV)
        with s.z:
            self.assertEqual(s.entries(), ["index.html"])
            self.assertIsNone(s.asset("index.html", "../../host.js"))
            self.assertIsNone(s.asset("index.html", "Secret.json"))
        with self.assertRaises(gate.Rejection) as e:
            gate.Snapshot(packed({"index.html": "ok"}, root="sample-main"), REPO, REV)
        self.assertEqual(e.exception.reason, "archive_root_not_revision_bound")

    def test_reject_alternate_case_and_symlink(self):
        with self.assertRaises(gate.Rejection):
            gate.Snapshot(packed({"index.html": "one", "Index.HTML": "ambiguity"}), REPO, REV)
        f = io.BytesIO()
        with zipfile.ZipFile(f, "w") as z:
            z.writestr(ROOT_NAME + "/index.html", "ok")
            item = zipfile.ZipInfo(ROOT_NAME + "/asset.js")
            item.create_system = 3
            item.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(item, "../../neighbor")
        f.seek(0)
        s = gate.Snapshot(f, REPO, REV)
        with s.z:
            self.assertIsNone(s.asset("index.html", "asset.js"))

    def test_build_precheck(self):
        for src, expected in (("app.js", None), ("/src/view.tsx", "unbuilt_or_missing_script"),
                              ("https://example.invalid/app.js", "external_script_required")):
            s = gate.Snapshot(packed({"public/index.html": "<script type=module src='" + src + "'></script>",
                                      "public/app.js": "let x=1;"}), REPO, REV)
            with s.z:
                self.assertEqual(s.references("public/index.html"), expected)

    def test_control_plans_fail_closed(self):
        for r in (control(label="Apply payment"), control(label="登录"),
                  control(tag="input", typ="text", label="Test", hint="username"),
                  control(tag="button", typ="submit", form=True)):
            self.assertFalse(gate.plans([r]))
        self.assertEqual(gate.plans([control()])[0][0]["op"], "click")
        self.assertEqual(gate.plans([control(tag="input", typ="number", label="Amount", min="7", max="9")])[0][0]["value"], "8")
        self.assertEqual(gate.plans([control(tag="button", typ="submit", form=False)])[0][0]["op"], "click")

    def test_separate_receipt_and_local_path_guard(self):
        self.assertFalse(gate.inside(BASE.parent / "LAUNCHKIT-Studio", BASE))
        ns = type("Args", (), {"repo": REPO, "revision": REV, "run_id": "fixture"})()
        receipt = gate.base_report(ns)
        self.assertFalse(receipt["filmPass"])
        self.assertIsNone(receipt["archiveSha256"])
        gate.finish(receipt, "result", "no_repeatable_visible_business_result")
        self.assertEqual(receipt["failureStage"], "result")


@unittest.skipUnless(os.environ.get("LK_OFFLINE_BROWSER_TEST") == "1", "explicit opt-in for local Edge smoke")
class EdgeTests(unittest.TestCase):
    def run_site(self, data):
        run_id = "offline-fixture-" + uuid.uuid4().hex[:12]
        base = BASE / "workbench" / "holdouts"
        incoming = base / "input"
        self.assertTrue(gate.inside(incoming, BASE))
        incoming.mkdir(parents=True, exist_ok=True)
        z = incoming / (run_id + ".zip")
        with z.open("xb") as f:
            f.write(packed(data).read())
        proc = subprocess.run(
            [sys.executable, "-ISB", str(CLI), "--repo", REPO, "--revision", REV,
             "--archive", str(z), "--run-id", run_id],
            cwd=BASE, timeout=110, capture_output=True, text=True, check=False,
        )
        dest = base / run_id
        receipt = dest / "trial.json"
        self.assertTrue(receipt.is_file(), proc.stdout + proc.stderr)
        print(dest.name, proc.stdout.strip(), flush=True)
        return proc, dest, json.loads(receipt.read_text("utf-8"))

    def test_real_calculation_vs_focus_and_no_action(self):
        html = """<!doctype html><meta charset=utf-8>
          <style>body { font: 25px Arial; margin: 80px; } output { display:block; margin-top:35px; }</style>
          <button type=button id=go>Calculate total</button><output id=total>0 units</output>
          <script>go.onclick=()=>total.textContent=(21*4)+' units';</script>"""
        p, dest, r = self.run_site({"index.html": html})
        self.assertEqual(p.returncode, 0, json.dumps(r))
        self.assertEqual(r["status"], "verified")
        self.assertFalse(r["filmPass"])
        takes = json.loads((dest / "takes.json").read_text("utf-8"))
        self.assertEqual(r["evidence"][0]["matched"], ["84 units"])
        self.assertEqual(takes[0]["times"][0], 0)
        self.assertEqual(takes[0]["times"][-1], 1)
        with (dest / takes[0]["file"]).open("rb") as f:
            self.assertEqual(takes[0]["hash"], gate.digest(f))
        with zipfile.ZipFile(dest / takes[0]["file"]) as z:
            self.assertEqual(len(z.namelist()), len(takes[0]["times"]))

    def test_no_result_focus_only(self):
        html = """<!doctype html><meta charset=utf-8>
          <style>body { font:25px Arial; margin:80px; } p { display:none; }
          button:focus + p { display:block; }</style>
          <button type=button>Calculate total</button><p>84 sample units</p>"""
        p, dest, r = self.run_site({"index.html": html})
        self.assertEqual(p.returncode, 1)
        self.assertEqual(r["failureStage"], "result", json.dumps(r))
        self.assertFalse(r["evidence"])
        self.assertFalse((dest / "takes.json").exists())

    def test_no_action_raw_echo_only(self):
        html = """<!doctype html><meta charset=utf-8>
          <style>body { font:25px Arial; margin:80px; }</style>
          <label>Example input <input id=sample></label><p id=echo></p>
          <script>sample.oninput=()=>echo.textContent='Entered: '+sample.value;</script>"""
        p, dest, r = self.run_site({"index.html": html})
        self.assertEqual(p.returncode, 1)
        self.assertEqual(r["failureStage"], "result", json.dumps(r))
        self.assertFalse((dest / "takes.json").exists())

    def test_no_build_from_external_script(self):
        p, _, r = self.run_site({"index.html": '<script src="https://example.invalid/app.js"></script>'})
        self.assertEqual(p.returncode, 1)
        self.assertEqual(r["failureStage"], "build", json.dumps(r))
        self.assertNotIn("browser", r)

    def test_login_stops_before_any_artifacts(self):
        p, dest, r = self.run_site({"index.html": "<form><label>Password <input type=password></label></form>"})
        self.assertEqual(p.returncode, 1)
        self.assertEqual(r["failureStage"], "action", json.dumps(r))
        self.assertEqual(r["runs"][-1]["reason"], "authentication_or_sensitive_surface")
        self.assertFalse(list(dest.glob("*.jpg")))
