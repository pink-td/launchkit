import json
import shutil
import subprocess
import unittest

from tools.visible_workspace import READY_JS,_preview


class WorkspaceTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'synthetic JS runner unavailable')
    def test_fixed_visible_child_not_body_height(self):
        source=r"""
function sample(mode){
 const bounds=(x,y,w,h)=>({x,y,right:x+w,bottom:y+h});
 const body={isConnected:true,getBoundingClientRect:()=>bounds(0,0,0,0),parentElement:null};
 const n={nodeType:3,nodeValue:mode==='template'?'{{ Demo product }}':'Visible status'};
 const child={isConnected:true,parentElement:body,childNodes:mode==='text'||mode==='template'?[n]:[],
   matches:s=>mode!=='decorative'&&mode!=='text'&&mode!=='template'&&s.startsWith('button,'),
   getAttribute:()=>null,closest:()=>mode==='hidden'?child:null,contains:z=>z===child,
   getBoundingClientRect:()=>mode==='tiny'?bounds(40,20,5,4):mode==='offscreen'?bounds(1900,20,160,70):bounds(40,20,160,70)};
 global.location={origin:mode==='other'?'https://preview.invalid.test':'https://preview.invalid'};
 global.innerWidth=1600;global.innerHeight=1000;
 global.getComputedStyle=x=>({display:'block',visibility:'visible',opacity:mode==='transparent'&&x===child?'0':'1'});
 global.document={body,documentElement:{isConnected:true},querySelectorAll:()=>[child],
   elementFromPoint:()=>mode==='covered'?body:child,
   createRange:()=>({selectNode:()=>{},getBoundingClientRect:()=>bounds(48,35,130,25)})};
 return ready();
}
console.log(JSON.stringify(['fixed','text','hidden','tiny','offscreen','other','covered','decorative','template','transparent'].map(sample)));
"""
        p=subprocess.run([shutil.which('node')],input=('const ready='+READY_JS+';'+source).encode(),
                         capture_output=True,check=True,timeout=5)
        self.assertEqual(json.loads(p.stdout),[True,True]+[False]*8)
        self.assertTrue(_preview('https://preview.invalid/sub/path'))
        self.assertFalse(_preview('https://preview.invalid.evil/'))
        self.assertFalse(_preview('https://preview.invalid@evil/'))
