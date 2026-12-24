"""Synthetic JPEG and pure tool contracts for reopened native records."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
import unittest

from PIL import Image, ImageDraw, ImageFont
from tools import nested_record_proof as proof

OWNER="0/2"
TITLE="Workspace notes"
HASH=sha256(TITLE.encode()).hexdigest()
PROBE="Pack color swatches"
ROI=[347,270,211,24]


def jpeg(with_title=False):
    im=Image.new("RGB",(1600,1000),(245,243,239))
    dr=ImageDraw.Draw(im)
    dr.rectangle((330,255,614,308),fill=(252,250,244))
    if with_title:dr.text((351,270),PROBE,font=ImageFont.load_default(size=19),fill=(29,35,45))
    b=BytesIO()
    im.save(b,format="JPEG",quality=92)
    return b.getvalue()


def ob(time, present=False, moved=False):
    roi=([v+120 if i==0 else v for i,v in enumerate(ROI)] if moved else list(ROI))
    return dict(ownerKey=OWNER,titleHash=HASH,probe=PROBE,stamp=str(time),kind="native-ul-li",
                box=[320+(120 if moved else 0),100,410,740],count=int(present),
                row=dict(roi=roi,box=[330+(120 if moved else 0),255,285,53],nativeLi=True) if present else None,
                empty=None if present else [350,223,185,24])


def case():
    blank,added=jpeg(),jpeg(True)
    n,a,b=1710000000100,1710000000200,1710000000300
    q=[]
    for i,clock in enumerate((n,a,b)):
        q.append(dict(recordObservations=[ob(clock,bool(i and j)) for j in range(3)],
                      surfaceFrames=[(0.,blank),(.6,added if i else blank),(1.,added if i else blank)],
                      recordRetained=ob(clock+5,True,moved=True) if i else None))
    return q+[dict(ownerKey=OWNER,titleHash=HASH,probe=PROBE,controlBoxes=[[730,470,95,30]])]


class NestedRecord(unittest.TestCase):
    def test_actual_glyph_and_fresh_reopened_offset(self):
        q=case()
        found,n=proof.verify(*q)
        self.assertIsNotNone(found)
        self.assertGreater(n,45)
        s=found["surface"]
        self.assertEqual(s["scope"],proof.SCOPE)
        self.assertEqual((s["beforeCount"],s["afterCount"]),(0,1))
        self.assertEqual(proof.state_at(q[1]["recordRetained"],s),s["afterSig"])
        self.assertEqual(proof.state_at(q[0]["recordObservations"][2],s),s["beforeSig"])

    def test_refuses_missing_native_empty_or_persisted_proof(self):
        q=case()
        for label,fn in (
            ("lost",lambda x:x[1].update(recordRetained=ob(1710000000205))),
            ("unfresh",lambda x:x[1]["recordRetained"].update(stamp=x[1]["recordObservations"][0]["stamp"])),
            ("swapped owner",lambda x:x[2]["recordRetained"].update(ownerKey="0/3")),
            ("swapped title",lambda x:x[2]["recordRetained"].update(titleHash="8"*64)),
            ("only DOM",lambda x:x[2].update(surfaceFrames=x[0]["surfaceFrames"])),
            ("mixed document",lambda x:x[2]["recordObservations"][2].update(stamp="1710000000224")),
            ("overlap control",lambda x:x[3].update(controlBoxes=[ROI])),
            ("no genuine empty state",lambda x:x[0]["recordObservations"][0].update(empty=None)),
            ("duplicate row",lambda x:x[2]["recordObservations"][2].update(count=2)),
            ("fake row",lambda x:x[2]["recordObservations"][2]["row"].update(nativeLi=False)),
            ("missing negative",lambda x:x[0]["recordObservations"].pop(2)),
        ):
            with self.subTest(label=label):
                p=deepcopy(q);fn(p)
                self.assertIsNone(proof.verify(*p)[0])

    def test_browser_entry_rejects_unbound_title_without_evaluation(self):
        class P:
            def evaluate(self, js, payload):
                self.payload=payload;return "called"
        p=P()
        self.assertIsNone(proof.inspect(p,PROBE,dict(ownerKey=OWNER,title=TITLE,titleHash="1"*64)))
        self.assertFalse(hasattr(p,"payload"))
        self.assertEqual(proof.inspect(p,PROBE,dict(ownerKey=OWNER,title=TITLE,titleHash=HASH)),"called")
        self.assertEqual(p.payload,dict(ownerKey=OWNER,title=TITLE,titleHash=HASH,probe=PROBE))

    def test_parser_and_fixed_probe(self):
        node=Path(__file__).resolve().parents[1]/".runtime/playwright/driver/node.exe"
        if not node.is_file():self.skipTest("Pinned local JavaScript parser unavailable")
        script="globalThis.document={body:{}}; const f=("+proof.OBSERVE_JS+");\nf({}).then(v=>{if(v!==null)throw Error('proof accepted');});"
        p=subprocess.run([str(node),"-"],input=script.encode(),capture_output=True,timeout=5)
        self.assertEqual(p.returncode,0,p.stderr.decode("utf8","replace"))

    def test_single_owned_inert_li_qualifies_but_activity_or_query_does_not(self):
        node=Path(__file__).resolve().parents[1]/".runtime/playwright/driver/node.exe"
        if not node.is_file():self.skipTest("Pinned local JavaScript parser unavailable")
        driver=r"""
globalThis.crypto=require('node:crypto').webcrypto;
globalThis.innerWidth=1600;globalThis.innerHeight=1000;
globalThis.NodeFilter={SHOW_TEXT:4};
globalThis.getComputedStyle=()=>({display:'block',visibility:'visible',opacity:1});
const rect=(x,y,width,height)=>({x,y,left:x,top:y,width,height,right:x+width,bottom:y+height});
class E{
 constructor(tag,parent,box,text=''){
  this.tagName=tag.toUpperCase();this.parentElement=parent;this.children=[];this.box=box;
  this.attributes=[];this.type='text';this.innerText=text;
  this.childNodes=text?[{nodeType:3,nodeValue:text,parentElement:this}]:[];
  if(parent)parent.children.push(this);
 }
 matches(s){return s.split(',').some(x=>x===this.tagName.toLowerCase());}
 closest(s){for(let e=this;e;e=e.parentElement)if(e.matches(s))return e;return null;}
 querySelectorAll(s){return this.children.flatMap(e=>[...(e.matches(s)?[e]:[]),...e.querySelectorAll(s)]);}
 querySelector(s){return this.querySelectorAll(s)[0]||null;}
 getAttribute(){return null;}
 getBoundingClientRect(){return this.box;}
 contains(b){for(let e=b;e;e=e.parentElement)if(e===this)return true;return false;}
}
const body=new E('body',null,rect(0,0,1600,1000));
const owner=new E('section',body,rect(25,25,500,560));
new E('h2',owner,rect(45,45,110,25),'Workspace notes');
new E('input',owner,rect(45,110,130,25));
const list=new E('ul',owner,rect(40,160,300,125));
const li=new E('li',list,rect(47,168,280,24),'No items yet \u2014 add some below!');
function hit(e,x,y){
 const b=e.box;
 if(x<b.left||x>b.right||y<b.top||y>b.bottom)return null;
 for(const ch of e.children){const q=hit(ch,x,y);if(q)return q;}
 return e;
}
globalThis.document={body,elementFromPoint:(x,y)=>hit(body,x,y),createTreeWalker(e){
 const xs=[];function go(n){xs.push(...n.childNodes);n.children.forEach(go);}go(e);
 return {nextNode:()=>xs.shift()||null};
}};
async function run(){
 const title='Workspace notes', titleHash=require('node:crypto').createHash('sha256').update(title).digest('hex');
 const args={ownerKey:'0',title,titleHash,probe:'Pack color swatches'};
 let q=await observe(args);
 if(!q||q.count!==0||q.row!==null||!q.empty)throw Error('owned empty LI rejected');
 li.attributes=[{name:'onclick'}];
 if(await observe(args)!==null)throw Error('active LI was treated as empty');
 li.attributes=[];
 const text=li.innerText;li.innerText=text+' your query';
 if(await observe(args)!==null)throw Error('query suffix was treated as empty');
 li.innerText=text;
 new E('li',list,rect(47,210,270,24),'A real item');
 if(await observe(args)!==null)throw Error('placeholder alongside a record was accepted');
}
run().catch(e=>{console.error(e);process.exit(1);});
"""
        script=("const observe=("+proof.OBSERVE_JS+");\n"+driver).encode()
        p=subprocess.run([str(node),"-"],input=script,capture_output=True,timeout=5)
        self.assertEqual(p.returncode,0,p.stderr.decode("utf8","replace"))


if __name__=="__main__":
    unittest.main()
