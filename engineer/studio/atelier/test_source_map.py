from io import BytesIO
import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from zipfile import ZipFile

import evidence_notes as notes
from working_set import Workspace, readable, overview, inspect_entries
from source_map import browse, module_map


class SourceMap(IsolatedAsyncioTestCase):
    def setUp(self):
        z=ZipFile(BytesIO(),"w")
        self.addCleanup(z.close)
        for i in range(110):
            z.writestr(f"r/a{i}.js",f"export function draw{i}() {{}}")
        self.deep="b/inner/src/deep/run.ts"
        for name,text in {
            "b/inner/package.json":'{"exports":{".":{"default":"./src/deep/run.ts"}}}',
            self.deep:"// entry\r\nexport function change() {}\r\n"+"a"*3550,
            "c/pyproject.toml":'[project.scripts]\nrun="pkg:start"',
            "c/src/pkg/__init__.py":"def start():\n    return finish()",
            "c/tests/test_view.py":"def broken(:\n    start()",
            "examples/demo.js":"api.change()",
            "d/package.json":"{bad",
            "large.js":"x"*1000001,
            "secrets.json":"private"
        }.items():
            z.writestr("r/"+name,text)
        self.t=SimpleNamespace(z=z,files=readable(z.infolist()),emit=lambda *a:None,
            llm=AsyncMock(return_value=dict(content='{"select":[[0,"change"]]}')))
        self.ws=Workspace(self.t)

    async def test_manifest_before_shallow_decoys(self):
        m=module_map(self.t)
        self.assertEqual([self.deep,"c/src/pkg/__init__.py"],m["menu"][:2])
        self.assertEqual([self.deep],await inspect_entries(self.t,self.ws,"test"))
        self.assertEqual(m["tests"],["c/tests/test_view.py"])
        self.assertEqual(m["examples"],["examples/demo.js"])
        self.assertEqual(browse(self.t,"interfaces","change")["rows"],[("change",self.deep,2)])
        self.assertEqual(browse(self.t,"calls","change")["rows"],[("change","examples/demo.js",1)])
        self.assertEqual(browse(self.t,"calls","finish")["total"],1)
        self.assertEqual(browse(self.t,"definitions",offset=16)["next"],32)

    def test_absent_bundle_is_only_a_hint(self):
        z=self.t.z
        for i in range(80):
            z.writestr(f"r/examples/sample{i}.js","use()")
        z.writestr("r/package.json",'{"main":"./dist/module-name.umd.min.js"}')
        z.writestr("r/src/deep/Module-Name.ts","export function use() {}")
        self.t.files=readable(z.infolist())
        m=module_map(self.t)
        target="src/deep/Module-Name.ts"
        self.assertIn(target,m["menu"][:8])
        self.assertIn(target,m["candidates"])
        self.assertNotIn(("package.json",target),m["entries"])

    def test_coverage(self):
        info=overview(self.t)
        self.assertEqual(info["omitted"],1)
        self.assertEqual(info["sections"]["large"],1)
        self.assertEqual(info["sections"]["unparsed"],2)
        self.assertEqual(browse(self.t,"calls","start")["total"],1)
        self.assertEqual(json.loads(self.ws.search("broken"))["hits"][0][:2],["c/tests/test_view.py",1])
        del self.t._source_map
        with patch("source_map.MAX_BYTES",20):
            self.assertIn(self.deep,module_map(self.t)["partial"])

    def test_lines(self):
        result=self.ws.lines(self.deep,2)
        data=json.loads(result)
        self.assertEqual(data["start"],10)
        self.assertTrue(data["text"].startswith("export function change"))
        rest=json.loads(self.ws.read(self.deep,data["next"]))["text"]
        self.assertEqual(data["text"]+rest,self.t.z.read(self.t.files[self.deep]).decode()[10:])
        self.assertEqual(notes.version(self.ws,"read_lines",dict(name=self.deep))["file"][1],data["version"][0])
        for name,n in [(self.deep,0),(self.deep,4),("secrets.json",1)]:
            with self.assertRaises(ValueError):
                self.ws.lines(name,n)
