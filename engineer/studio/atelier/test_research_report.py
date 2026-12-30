import asyncio
from io import BytesIO
import json
import sqlite3
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from zipfile import ZipFile

from working_set import readable, work
import evidence_notes as notes
from research_report import Research
from writers import filming_spec, Crew, register_story


class Conflict(IsolatedAsyncioTestCase):
    def setUp(self):
        z=ZipFile(BytesIO(),"w")
        self.addCleanup(z.close)
        for name,text in {
            "README.md":"Allows unlimited entries",
            "src/store.js":"export function store(items) {\n  return items.slice(0, 5)\n}",
            "tests/store.test.js":"expect(store(six)).toHaveLength(5)"
        }.items():
            z.writestr("r/"+name,text)
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.t=SimpleNamespace(z=z,files=readable(z.infolist()),emit=lambda *a:None,
            lock={"research":asyncio.Lock()},url="local",llm=self.llm,scene_db=db,
            ledger=SimpleNamespace(head=lambda key:"rev-"+key))
        self.t.ask=lambda *a,**kw:work(self.t,*a,**kw)
        self.gate=Research()
        self.turn=0
        self.t.board={}
        self.t.repo="local"
        self.t.brief="capacity"
        self.t.read=lambda name:z.read(self.t.files[name]).decode()
        self.t.register=lambda *a,**kw:Crew.register(self.t,*a,**kw)
        self.t.decide=lambda *a,**kw:Crew.decide(self.t,*a,**kw)
        register_story(self.t)
        self.refs={}

    async def llm(self,role,msg,*args,**kwargs):
        if not args:
            menu=json.loads(msg[1]["content"].split("可选文件 ")[1])
            choice=next(i for i,p in menu if p=="src/store.js")
            return dict(content=json.dumps(dict(select=[[choice,"store"]])))
        self.turn+=1
        for ref,body in self.gate.ws.refs.items():
            header,_=notes.split(body)
            if header["tool"] in ("read","read_lines"):
                self.refs[header["request"]["name"]]=ref
        if self.turn==2:
            self.assertIn("扩查独立",msg[0]["content"])
            return dict(tool_calls=[dict(function=dict(name="read_lines",arguments=json.dumps(
                dict(name="tests/store.test.js",line=1))))])
        ref=self.refs["src/store.js"]
        rows=[["input",ref,"store(items)"],["process",ref,"items.slice"],["result",ref,"return items.slice(0, 5)"],
              ["against",self.refs["README.md"],"unlimited entries"]]
        if self.turn>=3:
            rows.append(["check",self.refs["tests/store.test.js"],"toHaveLength(5)"])
        return dict(content=json.dumps(dict(audience="authors",promise="store",problems=["retention"],
             coverage="read store, unknown persistence",limits="runtime unknown",
             stopReason="further source cannot prove on-screen behavior",
             journeys=[dict(question="How many?",claim="store at most five",conflict=True,
                            comparison="README promises unlimited",example="six in, five out",
                            pending="try six live",evidence=rows)])))

    async def test_expand_and_handoff(self):
        from unittest.mock import patch
        def prepare(gate,ws):
            self.gate=gate
            original(gate,ws)
        original=Research.prepare
        with patch.object(Research,"prepare",prepare):
            report=await self.t.board["understanding"][2]("capacity")
        self.assertEqual(self.turn,3)
        self.assertEqual(report["verification"],"source_only")
        self.assertEqual(report["counterevidence"][0]["against"][0]["path"],"README.md")
        self.t.snapshot={"story":{"requests":[]},"design":{"capture":[]},
                         "scout":{"routes":[]},"understanding":report}.get
        source=filming_spec(self.t)["source"]
        self.assertEqual(source["repository"],"rev-repository")
        claim=source["claims"][0]
        self.assertEqual(claim["status"],"contested")
        self.assertEqual(claim["evidence"][2]["line"],2)
        for row in claim["evidence"]:
            entry=self.t.files[row["path"]]
            self.assertEqual(row["version"],[entry.CRC,entry.file_size])
            self.assertTrue(self.t.z.read(entry).decode()[row["offset"]:].startswith(row["quote"]))
        ws=self.gate.ws
        notes.cite(ws,"five",self.refs["README.md"],"against","unlimited entries")
        item=report["journeys"][0]
        item["evidence"][3][0]="doc"
        item["conflict"]=False
        with self.assertRaisesRegex(ValueError,"漏交"):
            self.gate(report)
        item["evidence"][0][2]="invented"
        with self.assertRaisesRegex(ValueError,"引文"):
            self.gate(report)
        self.t.files["src/store.js"]=self.t.files["README.md"]
        with self.assertRaisesRegex(ValueError,"当前版"):
            self.gate(report)

    async def test_budget_exhaustion(self):
        with self.assertRaisesRegex(ValueError,"未交付"):
            await work(self.t,"research","capacity",turns=2,research=self.gate)
