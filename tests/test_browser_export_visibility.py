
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
    def call(self, text, names, *, with_factory=False, mode_guard_only=False):
        env = dict(os.environ)
        for key in ("NODE_PATH", "NODE_OPTIONS"):
            env.pop(key, None)
        for key in ("TEMP", "TMP", "TMPDIR"):
            env[key] = str(ROOT / "workbench/tmp")
        request = {"text": text, "names": names}
        if with_factory:
            request["productionReactForwardRef"] = True
        if mode_guard_only:
            request["modeGuardOnly"] = True
        return subprocess.run([NODE, str(SIGNATURES)], input=json.dumps(request),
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

    def test_only_verified_unused_production_factory_can_be_removed(self):
        prefix = "import * as react from 'react';\n"
        src = prefix + """const clean = react.forwardRef((props, ref) => { return 1; });
const sideEffect = react.forwardRef(makeCallback());
let mutable = react.forwardRef(() => { return 2; });
let alias = react.forwardRef;
const viaAlias = alias(() => { return 3; });
const stillRead = react.forwardRef(() => { return 4; });
stillRead.displayName = 'retained';
const requested = react.forwardRef(() => { return 5; });
export { clean, sideEffect, mutable, viaAlias, stillRead, requested };
"""
        proc = self.call(src, ["requested"], with_factory=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["removedFactories"], ["clean"])
        self.assertEqual(out["removedFunctions"], [])
        self.assertEqual(out["removedExports"], ["clean"])
        self.assertTrue(out["source"].startswith(prefix))
        for line in src.splitlines()[2:-1]:
            self.assertIn(line, out["source"])
        self.assertEqual(self.call(src, ["requested"]).stderr.strip(), "export_visibility_no_proven_removal")

    def test_only_literal_false_property_guard_is_masked(self):
        src = """import * as react from 'react';
const idle = react.forwardRef(() => { return 1; });
if (false) { idle.label = 'retained metadata only when enabled'; }
if (false) other.x = 1; else observer();
if (false) { var hoisted = 1; }
if (false) { other.x = observer(); }
if (true) { other.x = 1; }
if (false) { other.x = 1; observer(); }
export function wanted() { return hoisted; }
"""
        proc = self.call(src, ["wanted"], with_factory=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["removedFalseGuards"], 1)
        self.assertEqual(out["removedFactories"], ["idle"])
        for line in src.splitlines()[3:]:
            self.assertIn(line, out["source"])

    def test_only_exact_bundler_mode_ternary_folds(self):
        src = """import * as react from 'react';
const idle = react.forwardRef(() => { return 1; });
if ((import.meta.env ? import.meta.env.MODE : void 0) !== "production") { idle.label = 'dead'; }
if ((import.meta.env ? import.meta.env.MODE : undefined) !== 'production') side();
if ((import.meta.env ? import.meta.env.VITE_TOKEN : void 0) !== "production") side();
if ((import.meta.env ? import.meta.env["MODE"] : undefined) !== "production") side();
if ((import.meta.env ? import.meta.env?.MODE : undefined) !== "production") side();
if ((import.meta.env ? import.meta.env.MODE : helper()) !== "production") side();
if ((import.meta.env ? import.meta.env.MODE : undefined) === "production") side();
import.meta.env.MODE = "production";
export function wanted() {}
"""
        proc = self.call(src, ["wanted"], with_factory=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["foldedBundlerModeGuards"], 2)
        self.assertEqual(out["removedFalseGuards"], 1)
        self.assertEqual(out["removedFactories"], ["idle"])
        for line in src.splitlines()[4:]:
            self.assertIn(line, out["source"])
        self.assertNotIn('idle.label',out['source'])

    def test_star_edge_allows_verified_mode_fold_but_no_liveness_removal(self):
        src = """import './retained.js';
export * from './star.js';
export function wanted() { if ((import.meta.env ? import.meta.env.MODE : undefined) !== 'production') touch(); }
export function alsoExported() { return 2; }
if (false) { alsoExported.label = 'not removed in fold-only mode'; }
"""
        proc = self.call(src, ["wanted"], with_factory=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["foldedBundlerModeGuards"], 1)
        self.assertEqual(out["removedFalseGuards"], 0)
        for key in ("removedFunctions", "removedFactories", "removedExports"):
            self.assertEqual(out[key], [])
        for i in (0, 1, 3, 4):
            self.assertIn(src.splitlines()[i], out["source"])
        self.assertNotIn("import.meta", out["source"])
        unverified = src.replace(" !== 'production'", " === 'production'")
        self.assertEqual(self.call(unverified, ["wanted"], with_factory=True).stderr.strip(),
                         "export_visibility_unsupported_reexport")

    def test_explicit_wildcard_mode_folds_but_preserves_every_declaration(self):
        src = """import './dependency.js';
function helper() { return 4; }
export function usable() { return helper(); }
export function unused() { return 5; }
if ((import.meta.env ? import.meta.env.MODE : void 0) !== "production") { helper.note = 'retained'; }
if (false) another.test = true;
"""
        proc = self.call(src, ["*"], with_factory=True, mode_guard_only=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["foldedBundlerModeGuards"], 1)
        self.assertEqual(out["removedFalseGuards"], 0)
        for key in ("removedFunctions", "removedFactories", "removedExports"):
            self.assertEqual(out[key], [])
        for n in (0,1,2,3,5):
            self.assertIn(src.splitlines()[n],out["source"])
        self.assertIn("{ helper.note = 'retained'; }",out["source"])
        self.assertEqual(self.call(src, ["*"], with_factory=True).stderr.strip(), "export_visibility_invalid_request")
        self.assertEqual(self.call(src, ["*"], mode_guard_only=True).stderr.strip(), "export_visibility_invalid_request")
        self.assertEqual(self.call(src, ["usable"], with_factory=True, mode_guard_only=True).stderr.strip(),
                         "export_visibility_invalid_request")
        miss = src.replace(' !== "production"', ' === "production"')
        self.assertEqual(self.call(miss, ["*"], with_factory=True, mode_guard_only=True).stderr.strip(),
                         "export_visibility_no_proven_removal")

    def test_mask_does_not_join_statements_via_asi(self):
        src = "observe()\nfunction spare() {}\n(next)()\nexport function wanted() {}"
        proc = self.call(src, ["wanted"])
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stderr.strip(), "export_visibility_retained_statement_boundary_changed")

    def test_refuses_ambiguous_demand(self):
        src = "export * from './wild.mjs'; export function wanted(){} export function other(){}"
        self.assertEqual(self.call(src, ["wanted"]).stderr.strip(), "export_visibility_unsupported_reexport")
        self.assertEqual(self.call(src, ["*"]).stderr.strip(), "export_visibility_invalid_request")
