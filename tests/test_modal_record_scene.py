from pathlib import Path
import json
import subprocess
import unittest

from tests.test_native_action_scope import SHIM
from tools.modal_record_scene import OPENERS_JS, OVERLAY_JS, RESOLVE_JS


ROOT=Path(__file__).resolve().parents[1]
NODE=ROOT/".runtime"/"playwright"/"driver"/"node.exe"
EXTRA=r"""
global.getComputedStyle=e=>({visibility:"visible",display:"block",opacity:1,pointerEvents:"auto",
   position:e.attrs.position||"static",backgroundColor:e.attrs.background||"transparent",backdropFilter:"none"});
function scenario(duplicate=true){
 const b=build(), main=new Elem(b,"main",0,0,1380,980);
 const a=new Elem(main,"section",25,15,400,170,{"aria-label":"Current projects"});
 const z=new Elem(main,"section",480,15,400,170,{"aria-label":"Archived projects"});
 const opener=new Elem(a,"button",40,42,140,28,{},"New project");
 const alternate=new Elem(z,"button",500,42,140,28,{},"New project");
 return {b,main,opener,alternate,nodes:duplicate?[opener,alternate]:[opener]};
}
function addDialog(s,{isNative=false,drawn=true,attributes={},extra=null}={}){
 const cover=new Elem(s.b,"div",0,0,1400,1000,
              {position:"fixed",background:drawn?"rgba(0, 0, 0, 0.45)":"transparent"});
 const host=new Elem(cover,isNative?"dialog":"div",430,302,440,340,isNative?{open:true}:attributes);
 new Elem(host,"h2",460,322,185,34,{},"New project");
 const field=new Elem(host,"input",470,392,300,32,{type:"text","aria-label":"Project title"});field.value="";
 const commit=new Elem(host,"button",670,560,100,32,{},"Create project");commit.disabled=true;
 const cancel=new Elem(host,"button",520,560,100,32,{},"Cancel");
 if(extra)extra(host);
 return {cover,host,field,commit,cancel,nodes:[...s.nodes,field,commit,cancel]};
}
"""


class ModalRecordSceneTests(unittest.TestCase):
    def evaluate(self, body):
        if not NODE.is_file():self.skipTest("local Node driver unavailable")
        code=(SHIM+EXTRA+"\nconst op=("+OPENERS_JS+");\nconst overlay=("+OVERLAY_JS+
              ");\nconst resolve=("+RESOLVE_JS+");\n"+body)
        proc=subprocess.run([str(NODE),"-"],input=code.encode(),capture_output=True,
                            check=True,cwd=ROOT,timeout=8)
        self.assertFalse(proc.stderr)
        return json.loads(proc.stdout)

    def test_equivalent_named_groups_ping_and_unsafe_duplicate_no_opener(self):
        good,bad=self.evaluate("""
const a=scenario(),orig=op(a.nodes);
a.alternate.parentElement.attrs["aria-label"]="Current projects";
out([orig,op(a.nodes)]);
""")
        self.assertEqual(len(good),1)
        self.assertEqual(good[0]["groupSize"],2)
        self.assertEqual(good[0]["kind"],"project")
        self.assertEqual(bad,[])

    def test_native_modal_identity_survives_fill_without_value_and_baseline_blocks_old_modal(self):
        initial,after,old,handles=self.evaluate("""
const s=scenario(), plan=op(s.nodes)[0], d=addDialog(s,{isNative:true});
const first=overlay(d.nodes,plan);
d.field.value="anonymous title only locally";d.commit.disabled=false;
const later=overlay(d.nodes,plan);
out([first,later,op(d.nodes),[resolve({key:first.fieldKey,stamp:first.stamp,tag:"input"})===d.field,
                            resolve({key:first.fieldKey,stamp:first.stamp+1,tag:"input"})===null]]);
""")
        self.assertEqual(initial["witness"],"native-dialog")
        self.assertEqual(initial["fieldIndex"],2)
        self.assertEqual(initial["fieldBox"],[470,392,300,32])
        self.assertIs(initial["commitEnabled"],False)
        self.assertIs(initial["fieldEmpty"],True)
        self.assertIs(after["fieldEmpty"],False)
        self.assertIs(after["commitEnabled"],True)
        for key in ("fieldKey","commitKey","cancelKey","modalKey","stamp"):
            self.assertEqual(initial[key],after[key])
        self.assertNotIn("anonymous",json.dumps(after))
        self.assertEqual(old,[])
        self.assertEqual(handles,[True,True])


    def test_only_named_closed_aux_choices_remain_passive(self):
        first,bad,changed=self.evaluate("""
const s=scenario(), plan=op(s.nodes)[0], dialog=addDialog(s);
const root=new Elem(dialog.host,"div",460,430,300,120);
new Elem(root,"label",464,439,95,22,{},"Priority");
const controls=new Elem(root,"div",469,469,250,29);
const l=new Elem(controls,"button",472,470,60,26,{"data-priority":"low",class:"selected"},"Low");
const h=new Elem(controls,"button",558,470,70,26,{"data-priority":"high"},"High");
const first=overlay([...dialog.nodes,l,h],plan);
h.attrs["data-href"]="https://invalid.example/";
const bad=overlay([...dialog.nodes,l,h],plan);
delete h.attrs["data-href"];delete l.attrs.class;h.attrs.class="selected";
const changed=overlay([...dialog.nodes,l,h],plan);
out([first,bad,changed]);
""")
        self.assertEqual(first["witness"],"fixed-backdrop")
        self.assertTrue(first["ignoredChoiceDefaults"].endswith(":low"))
        self.assertTrue(changed["ignoredChoiceDefaults"].endswith(":high"))
        self.assertIsNone(bad)

    def test_fixed_modal_with_explicit_local_text_title(self):
        good, unnamed, duplicate, conflicting, interactive, outside=self.evaluate("""
const s=scenario(), p=op(s.nodes)[0], d=addDialog(s,{attributes:{"aria-labelledby":"title"}});
const h=d.host.children[0];h.tagName="DIV";h.attrs.id="title";
const good=overlay(d.nodes,p);
delete d.host.attrs["aria-labelledby"];
const unnamed=overlay(d.nodes,p);
d.host.attrs["aria-labelledby"]="title";
const duplicateTitle=new Elem(s.b,"div",25,800,175,30,{id:"title"},"New project");
const duplicate=overlay(d.nodes,p);delete duplicateTitle.attrs.id;
d.host.attrs["aria-label"]="Edit project";const conflicting=overlay(d.nodes,p);
delete d.host.attrs["aria-label"];
h.attrs.contenteditable="true";const interactive=overlay(d.nodes,p);delete h.attrs.contenteditable;
delete h.attrs.id; duplicateTitle.attrs.id="title";
const outside=overlay(d.nodes,p);
out([good,unnamed,duplicate,conflicting,interactive,outside]);
""")
        self.assertEqual(good["witness"],"fixed-backdrop")
        self.assertTrue(good["titleKey"])
        self.assertTrue(all(x is None for x in (unnamed,duplicate,conflicting,interactive,outside)))

    def test_roleless_requires_actual_painted_blocker_and_no_unsafe_field(self):
        good,unpainted,uncovered,blocked,unstamped=self.evaluate("""
const a=scenario(), p=op(a.nodes)[0], d=addDialog(a);
const good=overlay(d.nodes,p);d.cover.attrs.background="transparent";
const unpainted=overlay(d.nodes,p);d.cover.rect.width=980;d.cover.rect.right=1390;d.cover.rect.x=410;
const uncovered=overlay(d.nodes,p);
const b=scenario(), q=op(b.nodes)[0], f=addDialog(b,{extra:(h)=>new Elem(h,"input",474,460,100,25,{type:"file","aria-label":"Attachment"})});
const blocked=overlay(f.nodes,q);out([good,unpainted,uncovered,blocked,overlay(d.nodes,{...p,stamp:p.stamp+1})]);
""")
        self.assertEqual(good["witness"],"fixed-backdrop")
        self.assertIsNone(unpainted)
        self.assertIsNone(uncovered)
        self.assertIsNone(blocked)
        self.assertIsNone(unstamped)


if __name__=="__main__":
    unittest.main()
