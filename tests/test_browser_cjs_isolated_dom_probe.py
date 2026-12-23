import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]
NODE=shutil.which("node")
SRC="""'use strict';
function ssr() { return 1; }
function browser() { return 2; }
var shim = 'undefined' === typeof window ||
    'undefined' === typeof window.document ||
    'undefined' === typeof window.document.createElement ? ssr : browser;
exports.hook = shim;
"""


@unittest.skipUnless(NODE and (ROOT/"node_modules/typescript/lib/typescript.js").is_file(),"pinned parser unavailable")
class HostedDomProbeTests(unittest.TestCase):
    def run_probe(self,source,flag="--isolated-dom-feature-probe"):
        env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","SYSTEMDRIVE")}
        env.update({k:str(ROOT/"workbench/tmp") for k in ("TEMP","TMP","TMPDIR")})
        cmd=[NODE,str(ROOT/"tools/browser_cjs_ast.cjs")]+([flag] if flag else [])
        return subprocess.run(cmd,input=source.encode(),capture_output=True,cwd=ROOT,env=env,timeout=8)

    def test_opt_in_is_exact_shaped_and_never_changes_exports(self):
        x=self.run_probe(SRC)
        self.assertEqual(x.returncode,0,x.stderr)
        self.assertEqual(json.loads(x.stdout)["namedExports"],["hook"])
        self.assertEqual(self.run_probe(SRC,None).stderr.strip(),b"cjs_runtime_reference_not_supported")
        self.assertEqual(self.run_probe(SRC,"--untrusted-probe").stderr.strip(),b"invalid_module_map_process_environment")

    def test_other_capability_spelling_never_gets_exempted(self):
        for src in (SRC.replace("document.createElement","document.createElement()"),
                    SRC.replace("window.document","window?.document"),
                    SRC.replace("window.document","window['document']"),
                    SRC.replace("typeof window ||",r"typeof wind\u006fw ||"),
                    SRC.replace("exports.hook = shim;", "var alias = window; exports.hook = shim;"),
                    SRC.replace("function browser()", "function browser(window)"),
                    SRC.replace("exports.hook = shim;", "globalThis.document; exports.hook = shim;"),
                    SRC.replace("exports.hook = shim;", "fetch('sample'); exports.hook = shim;")):
            with self.subTest(src=src):
                self.assertNotEqual(self.run_probe(src).returncode,0)
