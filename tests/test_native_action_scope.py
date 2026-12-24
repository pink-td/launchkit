from pathlib import Path
import json
import subprocess
import unittest

from tools.native_action_scope import SCOPE_JS


ROOT=Path(__file__).resolve().parents[1]
NODE=ROOT/".runtime"/"playwright"/"driver"/"node.exe"


# Tiny local DOM primitives in Node, no browser or repository files used.
SHIM=r"""
const views=process.argv[2];
const doc={documentElement:{clientWidth:1400,clientHeight:1000,children:[],matches:()=>false,parentElement:null}};
global.document=doc;
global.getComputedStyle=e=>({display:"block",visibility:"visible",opacity:1});
function simple(e,s){
 s=s.trim();
 let verdict=true;
 s=s.replace(/:not\(([^()]*)\)/g,(_,x)=>{if(simple(e,x))verdict=false;return "";});
 s=s.replace(/\[([a-z-]+)(?:=(?:"([^"]*)"|([^\]]+)))?\]/gi,(_,k,a,b)=>{
   const val=e.getAttribute(k);
   if(val===null||(a!==undefined||b!==undefined)&&val!==(a??b))verdict=false;
   return "";
 });
 return verdict&&(!s||e.tagName===s.toUpperCase());
}
class Elem{
  constructor(parent,name,x,y,w,h,attrs={},caption=""){
    this.tagName=name.toUpperCase();this.parentElement=parent;this.ownerDocument=doc;
    this.rect={x,y,width:w,height:h,right:x+w,bottom:y+h};this.attrs=attrs;
    this.type=attrs.type|| (name==="input"?"text":"");this.innerText=caption;
    this.disabled=attrs.disabled===true;this.readOnly=attrs.readOnly===true;
    this.labels=[];this.elements=[];this.form=null;this.children=[];
    if(parent)parent.children.push(this);
  }
  matches(s){return s.split(",").some(sel=>simple(this,sel));}
  closest(s){for(let n=this;n;n=n.parentElement){if(n.matches(s))return n;}return null;}
  contains(e){for(let n=e;n;n=n.parentElement){if(n===this)return true;}return false;}
  getAttribute(k){return Object.hasOwn(this.attrs,k)?String(this.attrs[k]):null;}
  hasAttribute(k){return Object.hasOwn(this.attrs,k);}
  getBoundingClientRect(){return this.rect;}
  querySelectorAll(selector){
    const found=[];
    const go=e=>{for(const c of e.children){if(c.matches(selector))found.push(c);go(c);}};
    go(this);return found;
  }
  querySelector(s){return this.querySelectorAll(s)[0]||null;}
}
function build(){
 doc.documentElement.children=[];const body=new Elem(doc.documentElement,"body",0,0,1400,1000);
 doc.body=body;
 doc.querySelectorAll=s=>body.querySelectorAll(s);
 doc.elementFromPoint=(x,y)=>{
   function deep(p){for(const c of [...p.children].reverse()){
     const q=c.rect;if(x>=q.x&&x<q.right&&y>=q.y&&y<q.bottom){const d=deep(c);if(d)return d;}
   }return p;}
   return deep(body);
 };
 return body;
}
function out(cases) { console.log(JSON.stringify(cases));}
function primary(root,x=10,y=10,label="Apply"){return new Elem(root,"button",x,y,70,28,{},label);}
function text(root,x=20,y=50,kind="text"){return new Elem(root,"input",x,y,120,26,{type:kind});}
"""


class NativeActionScopeTests(unittest.TestCase):
    def evaluate(self, body):
        if not NODE.is_file():self.skipTest("local pinned Node driver unavailable")
        program=SHIM+"\nconst scope=("+SCOPE_JS+");\n"+body
        result=subprocess.run([str(NODE),"-"],input=program.encode(),capture_output=True,
                              cwd=ROOT,timeout=8,check=True)
        self.assertFalse(result.stderr)
        return json.loads(result.stdout)

    def test_local_cluster_distinct_panels_and_header_do_not_merge(self):
        result=self.evaluate("""
const b=build(),m=new Elem(b,"main",0,0,1390,990);
const stock=new Elem(m,"section",20,15,360,170);
const buy=text(stock,35,45), amount=text(stock,35,90,"number"), accept=primary(stock,220,80,"Add item");
const outer=new Elem(m,"div",490,22,630,270);
const canvas=new Elem(outer,"section",500,35,290,224);
const filters=new Elem(outer,"section",824,35,278,224);
const width=text(canvas,515,60,"number"), height=text(canvas,515,105,"number"), apply=primary(filters,840,70);
const header=new Elem(m,"header",20,220,360,120);
const query=text(header,50,256,"search"), expand=primary(header,200,255,"Expand");
const disabled=new Elem(m,"section",20,380,340,139);
const edit=text(disabled,40,414), add=primary(disabled,195,417,"Add note");add.disabled=true;
out(scope([buy,amount,accept,width,height,apply,query,expand,edit,add]));
""")
        self.assertEqual(result[:3],["cluster:0/0"]*3)
        self.assertEqual(result[3:8],[""]*5)
        self.assertEqual(result[8:],["cluster:0/3"]*2)

    def test_explicit_form_owner_target_and_ambiguous_id(self):
        result=self.evaluate("""
const b=build(),m=new Elem(b,"main",0,0,1390,990);
const f=new Elem(m,"form",30,20,400,150),t=text(f,45,50),submit=primary(f,253,51,"Save");
t.form=f;submit.form=f;f.elements=[t,submit];
const elsewhere=text(m,650,70);elsewhere.form=f;f.elements.push(elsewhere);
const section=new Elem(m,"section",25,270,360,195);
const filter=new Elem(section,"input",40,308,130,26,{"aria-controls":"result"});
const area=new Elem(section,"output",190,337,165,70,{id:"result"},"Output");
const intentional=new Elem(section,"button",198,309,90,22,{"aria-controls":"result"},"Filter");
const bad=new Elem(section,"button",198,404,90,22,{"aria-controls":"dupe"},"Apply");
new Elem(section,"output",35,377,120,35,{id:"dupe"},"First");
new Elem(section,"output",35,419,120,33,{id:"dupe"},"Second");
const group=new Elem(m,"fieldset",480,278,360,170,{});new Elem(group,"legend",505,283,120,18,{},"Item entries");
const stock=text(group,500,321),add=primary(group,700,325,"Add");
out(scope([t,submit,elsewhere,filter,intentional,bad,stock,add]));
""")
        self.assertEqual(result[:3],["form:0/0"]*3)
        self.assertEqual(result[3:6],["target:0/2/1","target:0/2/1",""])
        self.assertEqual(result[6:],["region:0/3"]*2)

    def test_bidirectional_choice_binds_only_visibly_labeled_forward_field(self):
        result=self.evaluate("""
const b=build(),m=new Elem(b,"main",0,0,1390,990);
const card=new Elem(m,"section",25,25,790,420);
const list=new Elem(card,"div",35,35,750,180);
const l=new Elem(list,"div",50,45,295,150,{role:"listbox","aria-label":"Input unit"});
const r=new Elem(list,"div",420,45,295,150,{role:"listbox","aria-label":"Output unit"});
const a=new Elem(l,"div",60,55,80,18,{role:"option"},"A"),z=new Elem(r,"div",430,55,80,18,{role:"option"},"B");
new Elem(list,"button",365,105,35,32,{"aria-label":"Swap input and output units"});
const fields=new Elem(card,"div",50,240,700,160);
const first=new Elem(fields,"label",55,251,70,25,{},"Input"), last=new Elem(fields,"label",55,320,70,25,{},"Output");
const forward=new Elem(fields,"input",150,252,260,28,{inputmode:"decimal"});
const backward=new Elem(fields,"input",150,321,260,28,{inputmode:"decimal"});
forward.labels=[first];backward.labels=[last];
const good=scope([a,z,forward,backward]);
last.innerText="History";
const unrelated=scope([a,z,forward,backward]);
out([good,unrelated]);
""")
        self.assertEqual(result[0],["choice:0/0","choice:0/0","choice:0/0",""])
        self.assertEqual(result[1],[""]*4)

    def test_choice_two_listboxes_second_level_and_no_pii_output(self):
        result=self.evaluate("""
const b=build(),m=new Elem(b,"main",0,0,1390,990);
const card=new Elem(m,"section",15,20,800,420);
const wrapper=new Elem(card,"div",23,40,780,160,{class:"choice-panel"});
const a=new Elem(wrapper,"div",35,50,310,130,{role:"listbox","aria-label":"Input unit"});
const axis=new Elem(a,"div",55,70,100,25,{role:"option"},"Private text never emitted");
const z=new Elem(wrapper,"div",420,50,310,130,{role:"listbox","aria-label":"Output unit"});
const item=new Elem(z,"div",430,75,100,25,{role:"option"},"Result name");
const input=text(card,45,253,"number"),output=text(card,450,253,"number");output.readOnly=true;
const swap=new Elem(card,"button",280,249,85,32,{"aria-label":"Swap units"},"↔");
const good=scope([axis,item,input,output,swap]);
z.attrs["aria-label"]="Input unit";
const bad=scope([axis,item,input,output,swap]);
out([good,bad]);
""")
        self.assertEqual(result[0],["choice:0/0"]*5)
        self.assertEqual(result[1],[""]*5)


if __name__=="__main__":
    unittest.main()
