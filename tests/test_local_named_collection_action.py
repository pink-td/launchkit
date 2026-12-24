from pathlib import Path
import json
import subprocess
from unittest import TestCase

from tests.test_native_action_scope import SHIM
from tools import local_named_collection_action as m


ROOT=Path(__file__).resolve().parents[1]
NODE=ROOT/".runtime"/"playwright"/"driver"/"node.exe"
URL="https://preview.invalid/"
STAMP="1234567890123"
NEW="1234567891123"
TITLE="Weekend planning"
PROBE="Pack color swatches"


def route():
    return [{"index":4,"op":"click","label":"New project","probe":"","tag":"button"},
            {"index":6,"op":"click","label":"Start from scratch","probe":"","tag":"button"},
            {"index":2,"op":"fill","label":"Task title","probe":PROBE,"tag":"input","type":"text"},
            {"index":3,"op":"click","label":"Add","probe":"","tag":"button"}]


class Native:
    def __init__(self,p):self.page=p
    def as_element(self):return self
    def dispose(self):pass
    def click(self,*,timeout):self.page.clicked=True


class Page:
    url=URL
    def __init__(self):
        self.stamp=STAMP;self.clicked=False;self.changed=False
    def evaluate(self,script,cfg):
        if cfg["phase"]=="wizard":
            return {"stamp":self.stamp,"workspaceKey":"0","wizardKey":"1","title":TITLE}
        if cfg["phase"]=="open":
            return {"stamp":self.stamp,"workspaceKey":"0","buttonKey":"0/3","labelKey":"0/3/0"}
        return {"stamp":self.stamp,"workspaceKey":"0","ownerKey":"0/5" if self.changed else "0/1",
                "headerKey":"0/5/0" if self.changed else "0/1/0"}
    def evaluate_handle(self,script,cfg):
        assert cfg["buttonKey"]=="0/3" and cfg["labelKey"]=="0/3/0"
        return Native(self)


class LocalNamedAction(TestCase):
    def test_pure_intent_accepts_only_fixed_scene_and_safe_specs(self):
        raw=route()
        got=m.intent(raw)
        self.assertIsNotNone(got)
        self.assertEqual((got["blankIndex"],got["childFillIndex"],got["probe"]),(1,2,PROBE))
        for change,index,value in (("probe",2,"Private task"),("label",1,"Start from template"),
                                    ("label",3,"Upload"),("form",0,True)):
            alternate=route();alternate[index][change]=value
            self.assertIsNone(m.intent(alternate))

    def test_same_document_and_requested_fresh_reopen_are_distinct(self):
        p=Page();plan=m.intent(route())
        wizard=m.before(p,plan,phase="wizard")
        self.assertNotIn(TITLE,repr(wizard))
        owner=m.before(p,plan,phase="detail",parent=wizard)
        raw=owner.facts()
        self.assertEqual(set(raw),{"ownerKey","titleHash","stamp","url"})
        self.assertNotIn(TITLE,json.dumps(raw))
        self.assertEqual(owner.proof_scope()["title"],TITLE)
        self.assertEqual(m.before(p,plan,phase="detail",parent=owner).facts(),raw)
        p.changed=True
        with self.assertRaises(m.Rejected):m.before(p,plan,phase="detail",parent=owner)
        with self.assertRaises(m.Rejected):m.reopen(p,owner,lambda:True)
        p.stamp=NEW
        with self.assertRaises(m.Rejected):m.reopen(p,owner,lambda:False)
        self.assertFalse(p.clicked)
        after=m.reopen(p,owner,lambda:True)
        self.assertTrue(p.clicked)
        self.assertEqual(after.facts()["titleHash"],owner.title_hash)
        self.assertEqual(after.facts()["ownerKey"],"0/5")
        self.assertNotEqual(after.stamp,owner.stamp)

    def test_dom_accepts_exact_plain_role_card_title_and_refuses_ambiguity(self):
        if not NODE.is_file():self.skipTest("local Node driver unavailable")
        js=SHIM+"\nconst f=("+m.DOM_JS+");\n"+r"""
global.location={origin:"https://preview.invalid",href:"https://preview.invalid/"};
doc.createRange=()=>({
  selectNodeContents(e){this.box=e.rect;},
  getBoundingClientRect(){return this.box;},
  getClientRects(){return [this.box];}
});
const b=build(),m=new Elem(b,"main",0,0,1380,980);
doc.querySelector=s=>b.querySelector(s);
const c=new Elem(m,"article",70,70,350,175);
const k=new Elem(c,"div",95,92,270,106,{role:"button",tabindex:"0","aria-label":"Open Weekend planning"});
k.tabIndex=0;
const t=new Elem(k,"span",130,110,150,20,{},"Weekend planning");t.childNodes=[{nodeType:3}];
const info=new Elem(k,"span",130,148,150,20,{},"Local record");info.childNodes=[{nodeType:3}];
const cfg={phase:"open",url:location.href,workspaceKey:"0",previousStamp:"1234567890123",title:"Weekend planning"};
const yes=f(cfg);
const second=new Elem(k,"span",130,174,145,12,{},"Weekend planning");second.childNodes=[{nodeType:3}];
const no=f(cfg);
out([yes,no]);
"""
        report=subprocess.run([str(NODE),"-"],input=js.encode(),capture_output=True,cwd=ROOT,timeout=8)
        self.assertEqual(report.returncode,0,report.stderr.decode("utf-8","replace"))
        good,bad=json.loads(report.stdout)
        self.assertEqual(good["buttonKey"],"0/0/0")
        self.assertEqual(good["labelKey"],"0/0/0/0")
        self.assertIsNone(bad)


    def test_today_native_title_and_visible_modal_boundary(self):
        if not NODE.is_file():self.skipTest("local Node driver unavailable")
        js=SHIM+"\nconst f=("+m.DOM_JS+");\n"+r"""
global.location={origin:"https://preview.invalid",href:"https://preview.invalid/"};
doc.createRange=()=>({
  selectNodeContents(e){this.box=e.rect;},
  getBoundingClientRect(){return this.box;},
  getClientRects(){return [this.box];}
});
Elem.prototype.getClientRects=function(){return [this.rect];};
const fmt=new Intl.DateTimeFormat("en-US",{month:"short",day:"numeric",year:"numeric"});
let prior=new Date();prior.setDate(prior.getDate()-1);
const title="Shopping "+fmt.format(new Date());
const older="Shopping "+fmt.format(prior);
const b=build(),m=new Elem(b,"main",0,0,1380,980);
doc.querySelector=s=>b.querySelector(s);
const host=new Elem(m,"section",50,60,370,250);
const field=new Elem(host,"input",70,80,180,28,{type:"text","aria-label":"List name"});
field.value=field.defaultValue=title;
const button=primary(host,240,160,"Start from scratch");
const cfg={url:location.href,phase:"wizard",blankLabel:"Start from scratch"};
const yes=f(cfg);
field.value=field.defaultValue=older;
const old=f(cfg);
field.value=field.defaultValue=title;
delete field.attrs["aria-label"];field.attrs.placeholder="List name";
const implicit=f(cfg);
field.attrs["aria-label"]="List name";
button.innerText="Add";
const detailCfg={url:location.href,phase:"detail",title,addLabel:"Add"};
const detail=f(detailCfg);
field.defaultValue=older;
const wrongDefault=f(detailCfg);
field.defaultValue=title;
const dupe=new Elem(host,"input",70,120,180,28,{type:"text","aria-label":"Title"});
dupe.value=dupe.defaultValue=title;
const ambiguous=f(detailCfg);
host.children=[];
const card=new Elem(host,"div",90,85,240,120,{role:"button",tabindex:"0","aria-label":"Open "+title});
card.tabIndex=0;
const span=new Elem(card,"span",105,99,190,28,{},title);span.childNodes=[{nodeType:3}];
const modal=new Elem(b,"div",640,510,350,250,{role:"dialog","aria-modal":"true",hidden:""});
const open={url:location.href,phase:"open",title,workspaceKey:"0"};
const hidden=f(open);
delete modal.attrs.hidden;
const visible=f(open);
out([yes,old,implicit,detail,wrongDefault,ambiguous,hidden,visible]);
"""
        result=subprocess.run([str(NODE),"-"],input=js.encode(),capture_output=True,cwd=ROOT,timeout=8)
        self.assertEqual(result.returncode,0,result.stderr.decode("utf-8","replace"))
        today,old,implicit,detail,wrong,ambiguous,hidden,visible=json.loads(result.stdout)
        self.assertIsNotNone(today)
        self.assertTrue(m._title_ok(today["title"]))
        self.assertEqual(detail["headerKey"],"0/0/0")
        self.assertEqual(hidden["buttonKey"],"0/0/0")
        self.assertEqual([old,implicit,wrong,ambiguous,visible],[None]*5)


if __name__=="__main__":
    import unittest
    unittest.main()
