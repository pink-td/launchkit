
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
SIGNATURES = ROOT / "tools/browser_export_visibility.cjs"
NODE = shutil.which("node")


@unittest.skipUnless(NODE and (ROOT / "node_modules/typescript/lib/typescript.js").is_file(), "pinned local AST unavailable")
class ExportVisibilityTests(unittest.TestCase):
    def call(self, text, names):
        env = dict(os.environ)
        for key in ("NODE_PATH", "NODE_OPTIONS"):
            env.pop(key, None)
        for key in ("TEMP", "TMP", "TMPDIR"):
            env[key] = str(ROOT / "workbench/tmp")
        return subprocess.run([NODE, str(SIGNATURES)], input=json.dumps({"text": text, "names": names}),
                              text=True, encoding="utf-8", capture_output=True, cwd=ROOT, env=env, timeout=10)

    def test_projection_preserves_observable_roots_and_alias_closure(self):
        src = """import './observed.js';
export { outside } from './outside.js';
function helper() { return 1; }
function entry() { return helper(); }
function leaf() { return 2; }
function unused() { return leaf(); }
function initializer() { return 3; }
const initialized = initializer();
export { entry as wanted, unused as unwanted };
"""
        proc = self.call(src, ["wanted"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["removedFunctions"], ["leaf", "unused"])
        self.assertEqual(out["removedExports"], ["unwanted"])
        self.assertIn("function helper()", out["source"])
        self.assertIn("function initializer()", out["source"])
        self.assertIn("const initialized = initializer();", out["source"])
        self.assertIn("entry as wanted", out["source"])
        self.assertTrue(out["source"].startswith("import './observed.js';\nexport { outside } from './outside.js';\n"))

    def test_preserves_incoming_namespace_import_but_refuses_outgoing_namespace(self):
        import_text = "import * as React from 'react';\n"
        src = import_text + "export function wanted(){ return React.createElement('div'); } export function spare(){}"
        proc = self.call(src, ["wanted"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertTrue(out["source"].startswith(import_text))
        self.assertIn("return React.createElement('div')", out["source"])
        self.assertEqual(out["removedFunctions"], ["spare"])
        self.assertEqual(self.call(src, ["*"]).stderr.strip(), "export_visibility_invalid_request")
        ns = "export * as foreign from './outside.js'; " + src
        self.assertEqual(self.call(ns, ["wanted"]).stderr.strip(), "export_visibility_unsupported_reexport")
        attrs = "import * as data from './data.json' with { type: 'json' }; " + src
        self.assertEqual(self.call(attrs, ["wanted"]).stderr.strip(), "export_visibility_unsupported_import")

    def test_refuses_ambiguous_demand(self):
        src = "export * from './wild.mjs'; export function wanted(){} export function other(){}"
        self.assertEqual(self.call(src, ["wanted"]).stderr.strip(), "export_visibility_unsupported_reexport")
        self.assertEqual(self.call(src, ["*"]).stderr.strip(), "export_visibility_invalid_request")
