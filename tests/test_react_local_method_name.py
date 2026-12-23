import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
SOURCE = """import './dependency.js';
export function factory() {
  let carrier;
  function start() { return carrier; }
  function fetch(value) { return value + 1; }
  carrier = {start, fetch, get id() { return 4; }};
  return carrier;
}"""


@unittest.skipUnless(NODE and (ROOT/"node_modules/typescript/lib/typescript.js").is_file(),
                     "pinned parser unavailable")
class LocalMethodNameTests(unittest.TestCase):
    def parse(self, source, *, enabled=True, mode="links"):
        env = {k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","SYSTEMDRIVE")}
        env.update({k:str(ROOT/"workbench/tmp") for k in ("TEMP","TMP","TMPDIR")})
        request = {"source":source,"mode":mode,"localFetchBinding":enabled}
        return subprocess.run([NODE,str(ROOT/"tools/react_export_slice.cjs")],capture_output=True,
                              input=json.dumps(request).encode(),cwd=ROOT,env=env,timeout=8)

    def test_proven_local_spelling_preserves_original_link_edge(self):
        result=self.parse(SOURCE)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual([e["value"] for e in json.loads(result.stdout)],["./dependency.js"])
        self.assertEqual(self.parse(SOURCE,enabled=False).stderr.strip(),b"host_or_remote_runtime_dependency")
        self.assertEqual(self.parse(SOURCE,mode="star-index").stderr.strip(),b"export_slice_invalid_request")

    def test_rejects_other_uses_and_other_forbidden_nodes(self):
        altered=[
            SOURCE.replace('return value + 1;', 'return window["fetch"](value);'),
            SOURCE.replace('return value + 1;', 'return globalThis.fetch(value);'),
            SOURCE.replace('return value + 1;', 'return fetch(value);'),
            SOURCE.replace('return value + 1;', 'return new WebSocket(value);'),
            SOURCE.replace('function start()', 'function start(fetch)'),
            SOURCE.replace('  return carrier;', '  fetch = elsewhere; return carrier;'),
            SOURCE.replace('function fetch', r'function fet\u0063h'),
            SOURCE.replace('  return carrier;', '  sideEffect(carrier); return carrier;'),
        ]
        for snippet in altered:
            with self.subTest(snippet=snippet):
                self.assertEqual(self.parse(snippet).stderr.strip(),b"host_or_remote_runtime_dependency")
