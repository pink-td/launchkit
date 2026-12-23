import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from tests.test_react_export_framed_worker import frame,responses

ROOT=Path(__file__).resolve().parents[1]
NODE=shutil.which("node")


@unittest.skipUnless(NODE and (ROOT/"node_modules/typescript/lib/typescript.js").is_file(),"pinned parser unavailable")
class CommentSpans(unittest.TestCase):
    def test_trivia_only(self):
        def item(s,needle="require"):
            i=s.index(needle)
            return {"mode":"esm-comment-spans","source":s,"spans":[[i,i+len(needle)]]}
        cases=[
            item("// src/exports.ts\nexport const x=1;",'exports'),
            item("export const x=1; /* require('x') */"),
            item("export const x={a: 1 /* require */};"),
            item("export const x = require('x');"),
            item("export const x = '// require';"),
            item("export const x = /\\/\\/ require/;"),
            item("export const x = `// require ${1}`;"),
            item("// require\nconst x=1;"),
            item("// require\nexport const x = ;"),
            item("export const x=1; /* require */ const y=2;",'require */ const'),
        ]
        env={k:v for k,v in os.environ.items() if k.upper() in ("WINDIR","SYSTEMROOT","SYSTEMDRIVE")}
        env.update({k:str(ROOT/"workbench/tmp") for k in ("TEMP","TMP","TMPDIR")})
        def run(items):
            return subprocess.run([NODE,str(ROOT/"tools/react_export_slice.cjs"),"--framed-worker"],
                                  input=b"".join(map(frame,items)),capture_output=True,cwd=ROOT,env=env,timeout=10)
        proc=run(cases)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual([(status,json.loads(wire)) for status,wire in responses(proc.stdout)],
                         [(0,{"allCommentOnly":i<3,"spanCount":1}) for i in range(len(cases))])
        bad=run([dict(cases[0],spans=[])])
        self.assertNotEqual(bad.returncode,0)
        self.assertEqual(bad.stdout,b'')
