import json
from types import SimpleNamespace
from unittest import TestCase
from working_set import Workspace
from explorer import page_delta


class Incremental(TestCase):
    def test_dialog_only_and_changed_control(self):
        before = dict(nodes=[["BUTTON","save",10,5,20,10],["P","old",20,20,50,30]],
                      text="unchanged"*400,controls="button"*400,commands=[],error=[])
        modal = ["DIALOG","done",120,80,250,100]
        after = dict(before,nodes=before["nodes"]+[modal],text=before["text"]+"done")
        delta = page_delta(before,after)
        self.assertEqual(delta["added"],[modal])
        self.assertLess(len(json.dumps(delta)),400)
        later = dict(after,nodes=[["BUTTON","cancel",10,5,20,10],modal])
        delta = page_delta(after,later)
        self.assertEqual(len(delta["changed"]),1)
        self.assertEqual(delta["removed"],[before["nodes"][1]])

    def test_long_build_error_and_expand(self):
        w=Workspace(SimpleNamespace())
        r=w.remember("shell","npm run build\n"+"info building\n"*900+"error TS1042 failed import\n"+"info compiling\n"*750+"last")
        packed=w.pack()
        self.assertIn("TS1042",packed)
        self.assertIn(r,packed)
        self.assertLess(len(packed),2200)
        self.assertIn("last",w.expand(r,len(w.refs[r])-50))
        self.assertIn("info building",w.expand(r,5))

    def test_partial_visibility_is_not_a_complete_read(self):
        t=SimpleNamespace(files={},read=lambda name,start: "x"*3500)
        w=Workspace(t)
        w.remember("read",w.read("file",0))
        w.pack(50)
        self.assertIn("xxx",w.read("file",0))

    def test_same_name_other_revision(self):
        from io import BytesIO
        from zipfile import ZipFile
        from working_set import readable
        with ZipFile(BytesIO(),"w") as src, ZipFile(BytesIO(),"w") as new:
            src.writestr("one/page.js","a"*4000)
            new.writestr("two/page.js","b"*4000)
            t=SimpleNamespace(z=src,files=readable(src.infolist()))
            w=Workspace(t)
            w.remember("read",w.read("page.js"))
            w.pack()
            t.z=new
            t.files=readable(new.infolist())
            self.assertEqual(json.loads(w.read("page.js"))["text"],"b"*3500)
