from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from zipfile import ZipFile
import json
import asyncio
from hub import Ledger
import evidence_notes as notes
import working_set as ws


class ContextNotes(IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.t=SimpleNamespace()
        self.reopen()
        self.t.ledger.put("repository","source")
        self.t.ledger.put("request","brief")
        self.t.ledger.put("take","before")
        self.archive("disabled")
        self.w=self.workspace()

    def reopen(self):
        self.t.ledger=Ledger(self.path)
        self.t.scene_db=self.t.ledger.db
        self.addCleanup(self.t.scene_db.close)

    def archive(self,flag):
        z=ZipFile(BytesIO(),"w")
        self.addCleanup(z.close)
        z.writestr("root/features.js","const enabled = true")
        z.writestr("root/limits.js","x"*2900+flag)
        self.t.files=ws.readable(z.infolist())
        self.t.z=z

    def workspace(self,task="audit"):
        w=ws.Workspace(self.t)
        w.bind("builder",task)
        return w

    def read(self,name):
        return notes.exchange(self.w,"read",dict(name=name,start=0),self.w.read(name),name)

    def test_reopen_preserves_disagreement_and_scoped_recheck(self):
        a=self.read("features.js")
        notes.cite(self.w,"feature",a,"for","true")
        self.assertEqual(notes.decisions(self.w)["feature"]["status"],"supported")
        b=self.read("limits.js")
        notes.cite(self.w,"feature",b,"against","disabled")
        c=notes.exchange(self.w,"browser",dict(steps=[]),"visible saved message")
        notes.cite(self.w,"screen",c,"for","saved")
        for i in range(20):
            self.w.remember("log",str(i)+"_"*8200)
        self.assertIn("无行号",self.w.pack(1600))
        self.assertIn("disabled",self.w.pack(1600))
        with self.assertRaisesRegex(ValueError,"拆分"):
            self.w.pack(90)
        self.t.scene_db.close()
        self.reopen()
        self.w=self.workspace()
        claims=json.loads(self.w.pack())["claims"]
        self.assertEqual(claims["feature"]["status"],"contested")
        self.assertIn("disabled",json.loads(self.w.expand(b))["part"])
        self.archive("allowed")
        self.assertFalse(json.loads(self.w.expand(b))["current"])
        claims=notes.decisions(self.w)
        self.assertEqual(claims["feature"]["status"],"recheck")
        self.assertEqual(claims["screen"]["status"],"supported")
        notes.cite(self.w,"feature",self.read("limits.js"),"for","allowed")
        self.t.ledger.put("take","after")
        claims=notes.decisions(self.w)
        self.assertEqual(claims["feature"]["status"],"supported")
        self.assertEqual(claims["screen"]["status"],"recheck")
        self.assertFalse(notes.decisions(self.workspace("other")))

    def test_request_after_task_switch_preserves_constraints_and_counterevidence(self):
        import costs
        self.t.brief="first-time users"
        ref=self.read("limits.js")
        notes.cite(self.w,"feature",ref,"against","disabled")
        self.w.bind("builder","another job")
        self.w.remember("log","unrelated data")
        with self.assertRaisesRegex(KeyError,"unavailable"):
            self.w.fetch(ref)
        self.w.bind("builder","audit")
        task=ws.assignment(self.t,"audit after decision")
        self.assertIn(self.t.brief,task)
        self.assertEqual(ws.assignment(self.t,task),task)
        text=task+"\n工具资料，按需 expand(ref,start) 恢复原文\nindex\n"+self.w.pack()
        self.assertNotIn("unrelated data",text)
        self.assertIn("disabled",text)
        self.assertEqual(costs.window_counts(dict(messages=[dict(role="user",content=text)])),
                         (0,len(text),0,1,1,1,0))
        self.assertEqual(costs.window_counts(dict(messages=[dict(role="user",content="other")]))[2:],
                         (None,)*5)

    def test_no_forged_quote_request_or_corruption(self):
        ref=self.read("features.js")
        with self.assertRaises(ValueError):
            notes.cite(self.w,"claim",ref,"for","features.js")
        with self.assertRaises(KeyError):
            notes.cite(self.workspace("other"),"claim",ref,"for","true")
        with self.t.scene_db as db:
            db.execute("update context_fragments set body='wrong' where ref=?",(ref,))
        with self.assertRaises(ValueError):
            self.workspace().expand(ref)

    async def test_stopping_call_keeps_full_redacted_pair(self):
        async def command(args):
            return "complete response"
        async def model(*a):
            return dict(tool_calls=[dict(id="call-"+str(i),function=dict(
                name="shell",arguments=json.dumps(dict(command="a"*500+" sk-"+"z"*32)))) for i in range(3)])
        self.t.extra=dict(shell=({},command))
        self.t.emit=lambda *a:None
        self.t.url="local"
        self.t.lock={"builder":asyncio.Lock()}
        self.t.llm=model
        result=await ws.work(self.t,"builder","audit",turns=2)
        self.assertIn("重复",result)
        saved=self.workspace()
        self.assertEqual(len(saved.history),3)
        header,reply=notes.split(saved.fetch(saved.history[0]))
        self.assertEqual(header["call"],"call-2")
        self.assertEqual(header["request"]["command"],"a"*500+" [redacted]")
        self.assertEqual(reply,"complete response")

    def test_large_request_never_looks_like_a_complete_tool_result(self):
        args = dict(command="x"*2600)
        ref = notes.exchange(self.w,"shell",args,"error: missing input"+"."*3400,"job")
        short = json.loads(self.w.pack(160))["recent"][0]
        self.assertEqual(short,[ref,notes.pointer(dict(tool="shell")),dict(next=0,partial=True)])
        header, result = notes.split(self.workspace().fetch(ref))
        self.assertEqual(header["request"],args)
        self.assertEqual(header["call"],"job")
        self.assertIn("missing input",result)
        full = json.loads(self.w.pack())["recent"][0][1]
        self.assertIn("missing input",notes.split(full)[1])
        self.assertEqual(notes.split(full)[0],header)
        self.read("features.js")
        self.assertIn("expand",json.loads(self.w.pack(300))["earlier"][0][1])
        with self.assertRaisesRegex(KeyError,"unavailable"):
            self.workspace("unrelated").fetch(ref)
