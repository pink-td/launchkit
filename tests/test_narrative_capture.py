"""Checks for the continuous native browser capture. Edge smoke is explicit."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import uuid
import zipfile

BASE = Path(__file__).resolve().parents[1]
CLI = BASE / "tools" / "narrative_capture.py"
GATE = BASE / "tools" / "offline_trial.py"
S = importlib.util.spec_from_file_location("narrative_capture", CLI)
capture = importlib.util.module_from_spec(S)
S.loader.exec_module(capture)
REV = "abcdef0123456789abcdef0123456789abcdef01"
REPO = "fixture/narrative"

HTML = """<!doctype html><meta charset="utf-8">
<style>body{font:25px Arial;margin:80px;}button{font:inherit;margin-right:14px}
main {width:700px;margin:0;line-height:1.8;} #total{margin-top:12px} </style>
<main>
<button type="button" id="go">Calculate total</button>
<button type="button" id="more" hidden>Apply multiplier</button>
<div id="total">0 units</div>
</main>
<script>
let current=0;
go.onclick=()=>{current=21*4;total.textContent=current+' units';more.hidden=false;};
more.onclick=()=>{if(current) total.textContent=(current*2)+' units';};
</script>
"""


class StructureTests(unittest.TestCase):
    def test_links_only_contiguous_native_result_states(self):
        a=[.5,.3,.065,.024]
        b=[.5,.3,.075,.024]
        self.assertEqual(capture.linked(set(), None, a, "84 units", None),
                         "pinned_verified_seed")
        self.assertIsNotNone(capture.linked({"84 units"}, a, b, "168 units", "84 units"))
        self.assertIsNone(capture.linked({"84 units"}, a, b, "84 units", "84 units"))
        self.assertIsNone(capture.linked({"unrelated"}, a, b, "168 units", "84 units"))
        self.assertIsNone(capture.linked({"84 units"}, a, [.86,.89,.1,.06], "168 units", "84 units"))

    def test_untrusted_action_receipt_cannot_select_a_program(self):
        self.assertEqual(capture.checked_specs([{"op":"click","index":0,"label":"Calculate","probe":""}])[0]["op"], "click")
        for illegal in ("navigate", "script", "command", "submit", "password"):
            with self.assertRaises(capture.Stop):
                capture.checked_specs([{"op":illegal,"index":0,"label":"Fake","probe":""}])

    def test_source_receipt_is_relative_and_no_direct_release(self):
        self.assertFalse(capture.blank("fixture")["filmPass"])
        self.assertFalse(capture.gate.inside(BASE.parent, BASE))
        self.assertIn("connect-src 'none'", capture.gate.CSP)


@unittest.skipUnless(os.environ.get("LK_NARRATIVE_BROWSER_TEST") == "1", "explicit opt-in local Windows Edge")
class EdgeTests(unittest.TestCase):
    def start(self, html):
        run_id = "narrative-fixture-" + uuid.uuid4().hex[:12]
        base = BASE / "workbench" / "holdouts"
        incoming = base / "input"
        self.assertTrue(capture.gate.inside(incoming, BASE))
        incoming.mkdir(parents=True, exist_ok=True)
        source = incoming / (run_id + ".zip")
        with zipfile.ZipFile(source, "x") as z:
            z.writestr("narrative-" + REV + "/index.html", html)
        gate = subprocess.run(
            [sys.executable, "-ISB", str(GATE), "--repo", REPO, "--revision", REV, "--archive",
             str(source), "--archive-sha256", capture.hash_path(source), "--run-id", run_id],
            cwd=BASE, timeout=110, check=False, capture_output=True, text=True,
        )
        root = base / run_id
        receipt = json.loads((root / "trial.json").read_text("utf-8"))
        self.assertEqual(gate.returncode, 0, json.dumps(receipt))
        self.assertFalse(receipt["filmPass"])
        return run_id, root, source

    def run_narrative(self, run_id, root, source):
        p = subprocess.run(
            [sys.executable, "-ISB", str(CLI), "--diagnosis-id", run_id, "--archive", str(source)],
            cwd=BASE, timeout=130, check=False, capture_output=True, text=True,
        )
        dest = root / "narrative"
        self.assertTrue((dest / "narrative.json").is_file(), p.stdout + p.stderr)
        r = json.loads((dest / "narrative.json").read_text("utf-8"))
        print(dest.parent.name, p.stdout.strip(), flush=True)
        return p, dest, r

    def test_same_session_compound_result_and_exact_frame_mapping(self):
        p, dest, r = self.run_narrative(*self.start(HTML))
        self.assertEqual(p.returncode, 0, json.dumps(r))
        self.assertTrue(r["sameSession"])
        self.assertFalse(r["filmPass"])
        self.assertEqual(r["status"], "verified")
        self.assertTrue(all(r["validation"].values()))
        self.assertEqual([s["visibleResult"] for s in r["steps"]], ["84 units", "168 units"])
        self.assertEqual(len(json.loads((dest / "takes.json").read_text("utf-8"))), 1)
        self.assertLess(r["steps"][0]["resultSec"], r["steps"][1]["beginSec"])
        self.assertEqual(r["clip"]["sha256"], capture.hash_path(dest / r["clip"]["file"]))
        self.assertGreaterEqual(r["clip"]["totalNativeIntermediateFrames"], 2)
        with zipfile.ZipFile(dest / r["clip"]["file"]) as z:
            self.assertEqual(len(z.namelist()), len(r["clip"]["seconds"]))
            i = r["resultFrame"]["index"]
            self.assertEqual(z.read(str(i) + ".jpg"), (dest / r["resultFrame"]["file"]).read_bytes())
        for s in r["steps"]:
            self.assertEqual(r["clip"]["seconds"][s["resultFrameIndex"]], s["resultSec"])
            self.assertGreater(s["resultROI"][2], 0)
            self.assertTrue(s["proof"]["negativeHoverFocusDidNotProduceResult"])

    def test_negative_focus_rejects_second_and_keeps_partial_recording(self):
        html = HTML.replace("more.onclick", "more.onfocus")
        p, dest, r = self.run_narrative(*self.start(html))
        self.assertEqual(p.returncode, 1)
        self.assertEqual(r["status"], "partial", json.dumps(r))
        self.assertEqual(r["failureStage"], "result")
        self.assertEqual([s["visibleResult"] for s in r["steps"]], ["84 units"])
        self.assertFalse(r["validation"]["approvedForFinalEncoder"])
        self.assertTrue((dest / "take00.clip").is_file())

    def test_unsafe_second_surface_not_in_continuous_recording(self):
        html = HTML.replace("if(current) total.textContent=(current*2)+' units';",
            "if(current){const input=document.createElement('input');input.type='password';total.after(input);}")
        p, _, r = self.run_narrative(*self.start(html))
        self.assertEqual(p.returncode, 1)
        self.assertEqual(r["status"], "partial", json.dumps(r))
        self.assertEqual([s["visibleResult"] for s in r["steps"]], ["84 units"])
        self.assertIn("authentication_or_sensitive_surface", [s.get("reason") for s in r["experiments"]])

    def test_archive_identity_mismatch_never_opens_browser(self):
        run_id, root, original = self.start(HTML)
        changed = original.with_name(run_id+"-different.zip")
        with zipfile.ZipFile(changed, "x") as z:
            z.writestr("narrative-" + REV + "/index.html", HTML + "<!-- unrelated bytes -->")
        p, dest, r = self.run_narrative(run_id, root, changed)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(r["reason"], "source_trial_identity_mismatch")
        self.assertNotIn("browser", r)
        self.assertFalse((dest / "take00.clip").exists())
