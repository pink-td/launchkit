from pathlib import Path
import json
import subprocess
import unittest

from tools import native_svg_series as s
from tests.test_native_action_scope import SHIM


ROOT=Path(__file__).resolve().parents[1]
NODE=ROOT/".runtime"/"playwright"/"driver"/"node.exe"


class SVGSeriesTests(unittest.TestCase):
    def test_optional_discovery_never_evaluates_on_ineligible_url(self):
        class Page:
            url = ''
            def evaluate(self,*args):
                raise AssertionError('ineligible optional probe must not evaluate')
        page=Page()
        for url in ('https://preview.invalid/index.html#local-state',
                    'https://preview.invalid/index.html?different=query',
                    'https://another.invalid/index.html'):
            page.url=url
            self.assertEqual(s.candidate_rows(page),[])
            self.assertEqual(s.observe(page),[])
            with self.assertRaises(s.Rejected):
                s.perform(page,dict(i=s.INDEX,tag=s.TAG),s.PROBE)

    def test_native_geometry_separate_label_and_ambiguity(self):
        if not NODE.is_file():self.skipTest("local Node driver unavailable")
        source=SHIM+"\nconst obs=("+s.DOM_JS+");\n"+r"""
global.location={origin:"https://preview.invalid",href:"https://preview.invalid/"};
global.crypto=require("node:crypto").webcrypto;
Object.defineProperty(globalThis,"performance",{value:{timeOrigin:1234567890123},configurable:true});
global.getComputedStyle=e=>({display:"block",visibility:"visible",opacity:"1",strokeOpacity:"1",
  stroke:e.paint?"rgb(18, 59, 112)":"none",strokeWidth:"2px",strokeDasharray:"none"});
const b=build(),main=new Elem(b,"main",20,20,1300,920);
const toolbar=new Elem(main,"div",30,30,600,50,{role:"toolbar"});
const go=new Elem(toolbar,"button",45,37,90,28,{title:"添加信号"},"+ Sig");
const ns="http://www.w3.org/2000/svg";
function svg(p,name,x,y,w,h){
  const e=new Elem(p,name,x,y,w,h);
  e.namespaceURI=ns;e.localName=name;return e;
}
const chart=svg(main,"svg",40,100,640,180),g=svg(chart,"g",42,105,620,155);
chart.viewBox={baseVal:{x:0,y:0,width:640,height:180}};
for(let i=0;i<2;i++){
   const row=svg(g,"g",46,120+i*45,590,30);
   const t=svg(row,"text",60,127+i*45,95,18);t.textContent="Signal "+(i+1);
   const trace=svg(row,"line",175,135+i*45,390,0);trace.paint=true;
   trace.getTotalLength=()=>390;
   trace.getPointAtLength=x=>({x,y:0});
   trace.getScreenCTM=()=>({a:1,b:0,c:0,d:1,e:175,f:135+i*45});
}
(async()=>{
 const cfg={url:location.href};
 const yes=await obs(cfg);
 const exact=await obs({...cfg,handle:true,expectedStamp:"1234567890123",buttonKey:yes.button.buttonKey});
 const drift=await obs({...cfg,handle:true,expectedStamp:"1234567890124"});
 const peer=new Elem(toolbar,"button",310,37,85,28,{title:"新建轨道"},"+ Trk");
 const peerResult=await obs(cfg);
 const dup=new Elem(toolbar,"button",195,37,95,28,{},"New Signal");
 const no=await obs(cfg);
 dup.disabled=true;
 go.attrs.title="Add Track";
 const mismatch=await obs({...cfg,buttonKey:yes.button.buttonKey});
 go.attrs.title="添加信号";
 const row=g.children[0];
 function fragment(x,w){
   const e=svg(row,"line",x,135,w,0);e.paint=true;e.getTotalLength=()=>w;
   e.getPointAtLength=t=>({x:t,y:0});e.getScreenCTM=()=>({a:1,b:0,c:0,d:1,e:x,f:135});
 }
 fragment(153,14);fragment(576,22);
 const segments=await obs(cfg);
 row.children.reverse();
 const permuted=await obs(cfg);
 out([yes,exact===go,drift,no,mismatch,peerResult,segments,permuted]);
})().catch(e=>{console.error(e);process.exit(2);});
"""
        run=subprocess.run([str(NODE),"-"],input=source.encode(),capture_output=True,cwd=ROOT,timeout=8)
        self.assertEqual(run.returncode,0,run.stderr.decode("utf-8","replace"))
        yes,exact,drift,no,mismatch,peer,segments,permuted=json.loads(run.stdout)
        self.assertEqual(peer,yes)
        self.assertEqual(segments,permuted)
        first=segments["chart"]["series"][0]
        self.assertEqual(first["strokeBox"],[175,135,390,0])
        self.assertEqual(len(first["siblingStrokes"]),2)
        self.assertEqual(yes["chart"]["series"][0]["siblingStrokes"],[])
        self.assertTrue(exact)
        self.assertEqual([drift,no,mismatch],[None]*3)
        chart=yes["chart"]
        self.assertEqual(chart["svgKey"],"0/1")
        self.assertEqual(chart["viewBox"],[0,0,640,180])
        self.assertEqual(len(chart["series"]),2)
        self.assertEqual(chart["series"][0]["strokeBox"],[175,135,390,0])
        self.assertEqual(chart["series"][0]["points"][0],[175,135])
        self.assertEqual(chart["series"][0]["strokeColor"],[18,59,112])
        self.assertNotIn("Signal 1",json.dumps(chart))

    def test_invalid_probe_never_uses_page(self):
        with self.assertRaisesRegex(s.Rejected,"not_approved"):
            s.perform(None,{"i":s.INDEX,"tag":s.TAG},"open-something")


if __name__=="__main__":
    unittest.main()
