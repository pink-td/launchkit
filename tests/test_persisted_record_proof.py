"""Memory-only native record verification and observer syntax tests."""
import copy
import io
from pathlib import Path
import subprocess
import unittest

from PIL import Image, ImageDraw, ImageFont

from tools import persisted_record_proof as proof


PROBE = "Draft launch checklist"
OWNER = "0/2"
AREA = [348, 270, 211, 24]


def frame(title=False, paint_only=False):
    im = Image.new("RGB", (1600,1000), (245,243,239))
    draw=ImageDraw.Draw(im)
    draw.rectangle((330,255,614,308),fill=(252,250,244))
    if title:
        draw.text((351,270),PROBE,font=ImageFont.load_default(size=19),fill=(29,35,45))
    if paint_only:
        draw.rectangle((347,270,558,293),fill=(65,65,65))
    out=io.BytesIO()
    im.save(out,format="JPEG",quality=92)
    return out.getvalue()


def observation(stamp, active=False):
    layout=["div:span", "div:span"]
    if active:layout.insert(1,"div:span")
    return dict(ownerKey=OWNER,probe=PROBE,headingHash="1"*64,contentKey=OWNER+"/1",count=len(layout),structure=layout,
                target=dict(slot=1,roi=list(AREA)) if active else None,stamp=str(stamp),box=[320,100,410,740])


def case():
    base=frame(); new=frame(title=True)
    n,a,b=1710000000100,1710000000200,1710000000300
    states=[]
    for i,stamp in enumerate((n,a,b)):
        o=[observation(stamp,active=i>0 and j>0) for j in range(3)]
        f=[(0.,base),(.6,new if i else base),(1.,new if i else base)]
        states.append(dict(recordObservations=o,surfaceFrames=f,
                           recordRetained=observation(stamp+2,active=True) if i else None))
    return states+ [dict(ownerKey=OWNER,probe=PROBE,controlBoxes=[[730,470,95,30]])]


class RetainedRecordTests(unittest.TestCase):
    def test_native_glyph_persists_after_two_reopens(self):
        vals=case()
        result,count=proof.verify(*vals)
        self.assertIsNotNone(result)
        self.assertGreater(count,45)
        s=result["surface"]
        self.assertEqual(result["matched"],[PROBE])
        self.assertEqual(s["kind"],proof.KIND)
        self.assertEqual(s["beforeCount"]+1,s["afterCount"])
        self.assertEqual(s["separateReopenWitnesses"],2)
        self.assertEqual(proof.state_at(vals[1]["recordRetained"],s),s["afterSig"])
        self.assertEqual(proof.state_at(vals[0]["recordObservations"][0],s),s["beforeSig"])

    def test_false_states_are_rejected(self):
        for name, change in (
            ("wrong-owner",lambda p:p[2]["recordRetained"].update(ownerKey="0/5")),
            ("same-document-reopen",lambda p:p[2]["recordRetained"].update(stamp=p[2]["recordObservations"][0]["stamp"])),
            ("same-document-replay",lambda p:[q.update(stamp=p[1]["recordObservations"][0]["stamp"]) for q in p[2]["recordObservations"]]),
            ("not-retained",lambda p:p[1]["recordRetained"].update(target=None)),
            ("cancel-created",lambda p:p[0]["recordObservations"][2].update(target=dict(slot=0,roi=AREA))),
            ("substitution",lambda p:p[1]["recordObservations"][1].update(structure=["div:p"]*3)),
            ("different-probe",lambda p:p[1]["recordObservations"][1].update(probe="Pack color swatches")),
            ("nearby-result-overlap",lambda p:p[3].update(controlBoxes=[AREA])),
            ("floating-outside-result",lambda p:p[2]["recordObservations"][1]["target"].update(roi=[5,5,211,24])),
            ("small-unreadable",lambda p:p[2]["recordObservations"][1]["target"].update(roi=[348,270,4,4])),
            ("unbound-doc",lambda p:p[0]["recordObservations"][0].update(headingHash="3"*64)),
            ("hidden-after",lambda p:p[2].update(surfaceFrames=p[0]["surfaceFrames"])),
            ("paint-not-glyph",lambda p:[x.update(surfaceFrames=[x["surfaceFrames"][0],(.6,frame(paint_only=True)),(1.,frame(paint_only=True))]) for x in p[1:3]]),
        ):
            with self.subTest(name=name):
                vals=copy.deepcopy(case())
                change(vals)
                self.assertIsNone(proof.verify(*vals)[0])

    def test_javascript_parses_and_rejects_unbounded_probe(self):
        node=Path(__file__).resolve().parents[1]/".runtime"/"playwright"/"driver"/"node.exe"
        if not node.is_file():self.skipTest("approved local syntax parser unavailable")
        script=("const observe=("+proof.OBSERVE_JS+");\n"
                "observe({ownerKey:'0/2',probe:'unapproved'}).then(result=>{if(result!==null)process.exit(1);});")
        p=subprocess.run([str(node),"-"],input=script.encode("utf8"),capture_output=True,timeout=5)
        self.assertEqual(p.returncode,0,p.stderr.decode("utf8","replace"))

    def test_observer_accepts_bounded_original_collection_only(self):
        node=Path(__file__).resolve().parents[1]/".runtime"/"playwright"/"driver"/"node.exe"
        if not node.is_file():self.skipTest("approved local syntax parser unavailable")
        driver=r"""
globalThis.crypto=require('node:crypto').webcrypto;
globalThis.innerWidth=1600;globalThis.innerHeight=1000;globalThis.NodeFilter={SHOW_TEXT:4};
globalThis.getComputedStyle=()=>({display:'block',visibility:'visible',opacity:1,contentVisibility:'visible'});
function match(e,s) {
 s=s.trim();
 let yes=true;
 s=s.replace(/:not\(([^()]*)\)/g,(_,other)=>{if(match(e,other))yes=false;return '';});
 s=s.replace(/\[([a-z-]+)(?:=([^]]+))?\]/g,(_,k,v)=>{
   if(!(k in e.attrs)||v!==undefined&&e.attrs[k]!==v.replaceAll('"',''))yes=false;
   return '';
 });
 return yes&&(!s||s===e.tagName.toLowerCase());
}
function r(x,y,w,h){return {x,y,width:w,height:h,left:x,top:y,right:x+w,bottom:y+h};}
class E{
 constructor(tag,parent,box,attrs={},text='') {
  this.tagName=tag.toUpperCase();this.parentElement=parent;this.children=[];this.attrs=attrs;this.text=text;this.box=r(...box);
  if(parent)parent.children.push(this);
 }
 matches(cs){return cs.split(',').some(s=>match(this,s));}
 closest(cs){for(let a=this;a;a=a.parentElement)if(a.matches(cs))return a;return null;}
 contains(e){for(let a=e;a;a=a.parentElement)if(a===this)return true;return false;}
 querySelectorAll(cs){return this.children.flatMap(e=>[...(e.matches(cs)?[e]:[]),...e.querySelectorAll(cs)]);}
 querySelector(cs){return this.querySelectorAll(cs)[0]||null;}
 getClientRects(){return [this.box];}
 getBoundingClientRect(){return this.box;}
 getAttribute(k){return this.attrs[k]||null;}
 get innerText(){return this.text+this.children.map(x=>x.innerText).join("");}
}
const body=new E('body',null,[0,0,1600,1000]);
const main=new E('main',body,[25,30,1500,900]);
const owner=new E('section',main,[60,60,550,850]);
new E('h2',owner,[90,81,130,23],{},'Public lane');
const list=new E('div',owner,[90,150,425,640]);
const first=new E('div',list,[95,162,420,92],{draggable:'true'});
new E('span',first,[104,183,132,22],{},'Private record that must never be emitted');
const second=new E('div',list,[95,267,420,92],{draggable:'true'});
const title=new E('span',second,[105,286,178,21],{},'Draft launch checklist');
const elsewhere=new E('aside',main,[700,90,350,600]);
function deep(p,x,y){
 for(const c of [...p.children].reverse()){
  if(c.attrs.hidden)continue;
  const q=c.box;if(x>=q.left&&x<=q.right&&y>=q.top&&y<=q.bottom)return deep(c,x,y);
 }
 return p;
}
globalThis.document={
 body,
 elementFromPoint:(x,y)=>deep(body,x,y),
 createTreeWalker(root){
   const rows=[];
   function walk(p){
    if(p.text)rows.push({nodeValue:p.text,parentElement:p});
    for(const c of p.children)walk(c);
   }
   walk(root);
   return { nextNode:()=>rows.shift()||null };
 },
 createRange(){return {setStart(n){this.el=n.parentElement;},setEnd(){},getClientRects(){return [this.el.box];}};}
};
async function run(){
 const input={ownerKey:'0/0',probe:'Draft launch checklist'};
 const positive=await observe(input);
 if (!positive||positive.target.slot!==1||positive.count!==2||positive.contentKey!=='0/0/1') throw Error('failed positive');
 if(/Public lane|Private record/.test(JSON.stringify(positive)))throw Error('unbounded disclosure');
 title.text='Another existing record';
 const before=await observe(input);
 if (!before||before.target!==null)throw Error('failed baseline');
 title.text=input.probe;
 const dupe=new E('span',elsewhere,[710,110,178,21],{},input.probe);
 if (await observe(input)!==null)throw Error('outside duplicate');
 dupe.text='No duplicate';
 second.attrs.draggable='false';
 if (await observe(input)!==null)throw Error('unbound local row');
 second.attrs.draggable='true';
 const overlay=new E('div',main,[60,60,550,850],{'aria-modal':'true'});
 if (await observe(input)!==null)throw Error('visible overlay must obscure native proof');
}
run().catch(e=>{console.error(e);process.exit(1);});
"""
        p=subprocess.run([str(node),"-"],input=("const observe=("+proof.OBSERVE_JS+");\n"+driver).encode("utf8"),
                         capture_output=True,timeout=5)
        self.assertEqual(p.returncode,0,p.stderr.decode("utf8","replace"))


if __name__=="__main__":
    unittest.main()
