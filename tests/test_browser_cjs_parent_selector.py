import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


@unittest.skipUnless(NODE and (ROOT/"node_modules/typescript/lib/typescript.js").is_file(),
                     "pinned local parser unavailable")
class ParentSelectorTests(unittest.TestCase):
    def analyze(self, source):
        env = {k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE")}
        env.update({k:str(ROOT/"workbench/tmp") for k in ("TEMP", "TMP", "TMPDIR")})
        return subprocess.run([NODE, str(ROOT/"tools/browser_cjs_ast.cjs")], input=source.encode(),
                              capture_output=True,cwd=ROOT,env=env,timeout=8)

    def selector(self, prod="../cjs/x/entry.production.js", dev="../cjs/x/entry.development.js"):
        return ("'use strict'; if (process.env.NODE_ENV === 'production') {"
                f"module.exports = require('{prod}');"
                f"}} else {{ module.exports = require('{dev}'); }}")

    def test_one_parent_paired_selector_is_static_only(self):
        x=self.analyze(self.selector())
        self.assertEqual(x.returncode,0,x.stderr)
        output=json.loads(x.stdout)
        self.assertEqual(output["productionRedirect"],"../cjs/x/entry.production.js")
        self.assertEqual(output["requires"],["../cjs/x/entry.production.js"])

    def test_grouped_direct_requires_keep_lexical_evaluation_order(self):
        src = "'use strict'; var First=require('./a.js'), Other=require('./b.js'); exports.f=function(){return First.read(Other.value);};"
        result=self.analyze(src)
        self.assertEqual(result.returncode,0,result.stderr)
        info=json.loads(result.stdout)
        self.assertEqual(info["requires"],["./a.js","./b.js"])
        self.assertEqual(info["namedExports"],["f"])

    def test_group_is_narrow_and_cannot_be_rebound(self):
        tail=" exports.f=function(){return First;};"
        sources=(
           "'use strict'; var First=require('./a.js'), Other=setup();",
           "'use strict'; var First=require('./a.js'), First=require('./b.js');",
           r"'use strict'; var First=require('./a.js'), Other=requ\u0069re('./b.js');",
           "'use strict'; init(); var First=require('./a.js'), Other=require('./b.js');",
           "'use strict'; var First=require('./a.js'), Other=require('./b.js'); ({x:First}=value);",
           "'use strict'; var First=require('./a.js'), Other=require('./b.js'); function g(First){return First;}",
        )
        for source in sources:
            with self.subTest(source=source):
                self.assertNotEqual(self.analyze(source+tail).returncode,0)

    def test_other_parent_behaviors_are_not_admitted(self):
        for source in (self.selector(prod="../../x.production.js"),
                       self.selector(dev="../cjs/x/different.development.js"),
                       self.selector(dev="./cjs/x/entry.development.js"),
                       self.selector().replace("require",r"requ\u0069re"),
                       self.selector().replace("module.exports =", "sideEffect(); module.exports =")):
            with self.subTest(source=source):
                self.assertNotEqual(self.analyze(source).returncode,0)
