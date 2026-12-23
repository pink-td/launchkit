import json
import shutil
import subprocess
import unittest
from tools import markup_proof as M

NODE=shutil.which('node')
DOM=r"""
function fixture(mode){
 const body={}, tree={}, edit=el('source',20,20,290,180,'Your text','textarea',null);
 const host=el('markdownPreview',340,20,390,190,'','section',null);
 const leaf=el('rendered-markdown',351,30,366,172,'','div',host);
 const extra=el('preview-two',746,30,320,171,'','div',null);
 const twoEd=el('source-two',20,225,290,180,'Your text','textarea',null);
 if(mode==='pair-empty'){
   leaf.clientHeight=0; leaf.getBoundingClientRect=()=>({x:351,y:30,width:366,height:0,right:717,bottom:30});
 }
 const nodes=[edit,host,leaf,...(mode==='multiple'?[twoEd]:[]),...(mode==='twopreviews'?[extra]:[])];
 function el(id,x,y,width,height,placeholder,tag,parent){
   const e={id,placeholder,tagName:tag,clientWidth:width,clientHeight:height,
    parentElement:null, children:[],getAttribute:k=>null,labels:[],value:'',
    contains:p=>p===e || e.children.some(q=>q.contains(p)),
    closest:q=>mode==='wrong-role' && id==='rendered-markdown' && q.includes('role=menu') ? e :
                mode==='wrong-role' && id==='markdownPreview' && q.includes('role=menu') ? e : null,
    querySelector:()=>null, querySelectorAll:()=>[],
    getBoundingClientRect:()=>({x,y,width,height,right:x+width,bottom:y+height})};
   if(parent)parent.children.push(e);
   tree[id]=e;
   return e;
 }
 if(mode==='overlap'){
   for(const e of [host,leaf])e.getBoundingClientRect=()=>({x:150,y:45,width:250,height:120,right:400,bottom:165});
 }
 global.location={origin:mode==='wrong-origin'?'https://external.invalid':'https://preview.invalid'};
 global.innerWidth=1600;global.innerHeight=1000;
 global.getComputedStyle=()=>({display:'block',visibility:'visible',opacity:'1'});
 global.document={documentElement:{},body,title:mode==='wrong-title'?'Markdown examples and guide':mode==='wrong-prefix'?'My Simple Markdown Previewer':'Simple Markdown Previewer',
   querySelector:()=>null,getElementById:id=>tree[id],
   querySelectorAll:s=>s==='textarea'?nodes.filter(i=>i.tagName==='textarea'):s.startsWith('h1')?[]:nodes.filter(i=>i.tagName!=='textarea'),
   elementFromPoint:(x,y)=>nodes.slice().reverse().find(e=>{const b=e.getBoundingClientRect();return b.height>0&&b.x<=x&&x<=b.right&&b.y<=y&&y<=b.bottom;})};
 return observe(null);
}
process.stdout.write(JSON.stringify(['pair','pair-empty','wrong-title','wrong-prefix','multiple','overlap','twopreviews','wrong-role','wrong-origin'].map(fixture)));
"""


@unittest.skipUnless(NODE,'Node unavailable')
class PairDiscoveryTest(unittest.TestCase):
    def test_strict_native_pair(self):
        proc=subprocess.run([NODE],input=('const observe='+M.OBSERVE_JS+';'+DOM).encode(),
                            capture_output=True,timeout=10,check=True)
        got=json.loads(proc.stdout)
        self.assertEqual(got[2:],[[]]*7)
        self.assertEqual(got[0],got[1])
        edit,preview=got[0]
        self.assertEqual(edit['basis'],'paired-live-preview')
        self.assertEqual(edit['previewId'],preview['id'])
        self.assertEqual(preview['id'],'id:markdownPreview')
        row={'tag':'textarea','markupId':edit['id'],'markupBasis':edit['basis'],'markupPreviewId':preview['id']}
        self.assertEqual(M.samples_for(row),tuple(M.SAMPLES))
        for bad in (dict(row,markupPreviewId=edit['id']),dict(row,markupPreviewId=''),dict(row,label='login')):
            self.assertEqual(M.samples_for(bad),())


class NativeEditorProofTest(unittest.TestCase):
    def test_same_preview_stamp_and_real_glyphs(self):
        import io
        from PIL import Image,ImageDraw
        key='id:editor'; preview='id:preview'; sample='markup:heading'
        eb=[50,100,360,360]; pb=[450,100,450,360]
        boxes=[[470,115,118,28],[470,169,121,25]]
        marks=[dict(tag=tag,text=text,box=b) for (tag,text),b in zip(M._MARKS[sample],boxes)]
        def frame(active):
            im=Image.new('L',(1600,1000),255)
            if active:
                draw=ImageDraw.Draw(im)
                for x,y,w,h in boxes:
                    for q in range(9,w-9,12):
                        draw.rectangle((x+q,y+5,x+q+4,y+h-6),fill=15)
                        draw.rectangle((x+q,y+h//2,x+q+7,y+h//2+2),fill=15)
            o=io.BytesIO(); im.save(o,'PNG'); return o.getvalue()
        before,after=map(frame,(False,True))
        def run(stamp,active,wrong=None):
            states=[]
            for i in range(3):
                result=bool(i and active)
                native=dict(kind='native-markdown-editor',key=key,previewKey=preview,stamp=stamp,box=eb,
                            previewBox=pb,empty=not result,demo=False,matchedSample=sample if result else None)
                if i==2 and wrong:native.update(wrong)
                states.append([native,dict(kind='markup-preview',id=preview,box=pb,nodes=marks if result else [])])
            return dict(surfaces=states,frames=[(0,before),(1,after if active else before),(2,after if active else before)])
        row={'tag':'native-markup-surface','type':'native-markup-surface','markupKey':key,'markupPreviewKey':preview}
        plan=[dict(op='fill_native_markup',row=row,value=sample)]
        negative,one,two=run(1,False),run(2,True),run(3,True)
        verified,n=M.verify(negative,one,two,plan)
        self.assertGreater(n,0)
        self.assertEqual(verified['surface']['inputKind'],'native-codemirror-markdown-editor')
        for state in (dict(stamp=8),dict(previewKey='id:other'),dict(matchedSample='markup:list')):
            self.assertEqual(M.verify(negative,one,run(3,True,state),plan),(None,0))
        self.assertEqual(M.verify(negative,one,one,plan),(None,0))
        self.assertEqual(M.verify(negative,one,dict(two,frames=negative['frames']),plan),(None,0))
        self.assertEqual(M.verify(run(1,True),one,two,plan),(None,0))
