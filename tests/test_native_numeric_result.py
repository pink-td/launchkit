import io
import json
import shutil
import subprocess
import unittest

from PIL import Image,ImageDraw
from tools import native_numeric_result as N

K='id:results'
B=[530,130,400,260]
R=[(550,176,110,29),(550,224,104,26)]


class NativeNumericTest(unittest.TestCase):
    def test_confirm_native_values_no_echo_or_global_recolor(self):
        node=shutil.which('node')
        if node:
            fixture=r"""
function fixture(mode){
 const rect=(x,y,w,h)=>({x,y,width:w,height:h,right:x+w,bottom:y+h});
 const all=[],body={isConnected:true};
 function leaf(tag,txt,x,y){
   const b={tag,children:[],innerText:txt,closest:()=>null,contains:z=>z===b,
    matches:s=>s.includes(tag),getBoundingClientRect:()=>rect(x,y,100,20)};
   b.childNodes=[{nodeType:3,nodeValue:txt,owner:b}];all.push(b);
   return b;
 }
 const head=leaf('h2',mode==='bad'?'Bill Payment Summary':'Monthly Cost Summary',550,140);
 const label1=leaf('p','Monthly Payment',550,180), amount1=leaf('p','$128.20',710,180);
 const label2=leaf('p','Total Payment',550,220), amount2=leaf('p',mode==='plain'?'1,821.11':mode==='integer'?'82111':'$821.11',710,220);
 amount1.previousElementSibling=label1;amount2.previousElementSibling=label2;
 amount1.parentElement=label1.parentElement={};amount2.parentElement=label2.parentElement={};
 label1.id='label1'; amount1.id='value1'; label2.id='label2'; amount2.id='value2';
 const e={id:'summary',children:[head],matches:s=>s==='div',getAttribute:()=>null,closest:()=>null,
  getBoundingClientRect:()=>rect(530,130,410,260),contains:z=>all.includes(z),
  querySelector:()=>mode==='active'?{}:null,querySelectorAll:()=>[amount1,amount2]};
 global.location={origin:'https://preview.invalid'};global.innerWidth=1600;global.innerHeight=1000;global.visualViewport={scale:1};
 global.getComputedStyle=()=>({display:'block',visibility:'visible',opacity:'1'});
 global.document={body,querySelectorAll:()=>[e],getElementById:id=>id==='summary'?e:all.find(q=>q.id===id),
  elementFromPoint:(x,y)=>all.find(z=>{const q=z.getBoundingClientRect();return q.x<=x&&q.right>=x&&q.y<=y&&q.bottom>=y;})||e,
  createRange:()=>{let n;return {setStart:k=>n=k,setEnd:()=>{},getClientRects:()=>[{}],getBoundingClientRect:()=>n.owner.getBoundingClientRect()};}};
 return observed().length;
}
console.log(JSON.stringify(['ok','bad','plain','integer','active'].map(fixture)));
"""
            value=subprocess.run([node],input=('const observed='+N.OBSERVE_JS+';'+fixture).encode(),check=True,
                                 capture_output=True,timeout=5)
            self.assertEqual(json.loads(value.stdout),[1,0,1,0,0])
        def im(mode):
            a=Image.new('L',(1600,1000),255)
            if mode=='tint':
                ImageDraw.Draw(a).rectangle((525,150,650,258),fill=10)
            else:
                draw=ImageDraw.Draw(a)
                for x,y,w,h in R:
                    for j in range(6,w-6,12):
                        if mode=='after':
                            draw.rectangle((x+j,y+5,x+j+4,y+h-6),fill=15)
                            draw.rectangle((x+j,y+h//2,x+j+8,y+h//2+2),fill=15)
                        else:
                            draw.rectangle((x+j,y+4,x+j+7,y+10),fill=15)
            o=io.BytesIO();a.save(o,'PNG');return o.getvalue()
        blank,after,tint=map(im,('before','after','tint'))
        def result(stamp,vals):
            initial=vals==('$0.00','0%')
            return dict(kind=N.KIND,key=K,stamp=stamp,box=B,
                        rows=[dict(slot=i,label=l,value=v,textKey='id:value'+str(i),
                                   box=(b[0]+24,b[1],b[2]-24,b[3]) if initial else b,
                                   labelKey='id:label'+str(i),labelBox=[700,b[1],97,b[3]])
                              for i,(l,v,b) in enumerate(zip(('Total Payment','Rate estimate'),vals,R))])
        def run(stamp,active,values=('128.42','21.2%'),shot=after):
            ini=result(stamp,('$0.00','0%'));end=result(stamp,values) if active else ini
            return dict(surfaces=[[ini],[end],[end]],frames=[(0,blank),(1,shot if active else blank),(2,shot if active else blank)])
        def plan(inputs=('43.20','59')):
            return [dict(value='numeric:a',numericInputs=list(inputs),
                         row=dict(numericPanelKey=K,numericSlot=0,box=[60,80,130,25]))]
        neg,a,b=run(1,False),run(2,True),run(3,True)
        proof,count=N.verify(neg,a,b,plan())
        self.assertGreater(count,0)
        self.assertFalse(proof['surface']['arithmeticCertified'])
        self.assertEqual(proof['matched'],['128.42'])
        self.assertEqual(proof['surface']['textKey'],'id:value0')
        self.assertEqual(proof['surface']['labelROI'],N.M._roi([[700,176,97,29]]))
        wrong=run(3,True)
        wrong['surfaces'][1][0]['rows'][0]['textKey']='id:replacement'
        self.assertEqual(N.verify(neg,a,wrong,plan()),(None,0))
        moved=run(3,True)
        moved['surfaces'][1][0]['rows'][0]['box']=[570,178,112,28]
        self.assertEqual(N.verify(neg,a,moved,plan()),(None,0))
        self.assertTrue(N.preserved(b['surfaces'][1],b['surfaces'][2],proof))
        field_plan=[dict(plan()[0],numericFieldBoxes=[[50,160,120,40],[50,240,120,40]])]
        self.assertGreater(N.verify(neg,a,b,field_plan)[1],0)
        for first,second,ask in (
            (a,b,plan(('128.42',))),
            (a,run(3,True,shot=tint),plan()),
            (a,run(3,True,values=('128.43','21.2%')),plan()),
            (a,a,plan()),
            (a,b,plan(())),
            (a,b,[dict(plan()[0],numericFieldBoxes=[[560,175,80,30],[50,160,120,40]])]),
            (a,b,[dict(plan()[0],numericFieldBoxes=[[50,160,120,40]])]),
        ):
            self.assertEqual(N.verify(neg,first,second,ask),(None,0))
