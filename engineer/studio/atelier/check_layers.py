from pathlib import Path
from explorer import vm,op
from showcase import launch,await_sample
from plates import extract,require_identity
from zipfile import ZipFile
from source import save
import argparse
from PIL import Image,ImageChops
parser=argparse.ArgumentParser(description="Run the offline object and plate matrix in a disposable worker")
parser.add_argument("output",type=Path)
root=parser.parse_args().output
root.mkdir(parents=True,exist_ok=True)
html="""<!doctype html><style>
body{margin:0;background:#edeef0;font:14px Arial}
#list{position:absolute;left:70px;top:110px;transform:translate(2px,4px)}
.item{width:220px;height:68px;display:block;margin:12px;color:#fff;background:#346ad6db;border:0;border-radius:12px;box-shadow:0 3px 5px #12151f33}
.item:hover{background:#6b34ccee}
#overlay{position:absolute;left:239px;top:123px;background:#152043dd;border-radius:6px;color:white;width:100px;height:55px;line-height:55px;text-align:center}
nav button{width:100px;height:40px;padding:0;border:0}
</style><nav><button onclick="list.append(list.firstElementChild)">order</button><button onclick="list.firstElementChild.dataset.key='new'">reuse</button><button onclick="list.innerHTML=list.innerHTML">mount</button><button onclick="overlay.hidden=!overlay.hidden">overlay</button><button onclick="list.append(list.firstElementChild.cloneNode(true))">duplicate</button></nav>
<section id=list><button class=item data-key=red>Original small text 12</button><button class=item data-key=blue>Other row 24</button></section><aside hidden id=overlay role=tooltip>Details</aside><output id=feedback style="position:absolute;left:470px;top:150px">24 saved changes</output>
<div id=virtual style="position:absolute;left:480px;top:350px;width:320px;height:130px;overflow:auto">
<div style="height:900px"><button id=cell data-key=row0 style="position:sticky;top:0;width:150px;height:40px">Row</button></div></div>
<div id=route style="position:absolute;left:860px;top:420px"><button data-key=save>Save form</button></div>
<dialog id=modal><button data-key=save>Save form</button></dialog>
<nav style="position:absolute;left:0;top:50px"><button onclick="modal.showModal()">modal</button><button onclick="location.hash='other';route.innerHTML=route.innerHTML">route</button><button onclick="location.hash='';route.innerHTML=route.innerHTML">back</button></nav>
<script>document.getElementById('virtual').onscroll=e=>{cell.dataset.key='row'+Math.floor(e.target.scrollTop/40)};modal.onclick=()=>modal.close()</script>"""
with ZipFile(root/"fixture.zip","w") as z:z.writestr("source/index.html",html)
with vm(1500) as v:
 v.serve()
 assert v.load(root/"fixture.zip")['status']==0
 op(v,'init')
 cmd,url=launch('index.html')
 assert v.shell(cmd,3,True)['status']=='running'
 await_sample(v,dict(page='index.html'))
 def state(**a):return op(v,"step",actions=[a])["state"]
 def row(s,name):
  return [x for x in s['identities'] if name in x['identity']]
 def capture(s,k,slot=0):
  obj=extract(v,root,[140,150],slot,k)
  if obj:
   require_identity(obj['meta'],s,s)
   print(k,obj['mae'],obj['bounds'],bool(obj['foreground']),flush=True)
   save(root/(k+'.json'),obj)
  return obj
 state(op="open",url=url)
 first=state(op="hover",x=140,y=150)
 a,=row(first,"data-key=red")
 base=capture(first,"hover")
 assert base
 parent=capture(first,"parent",1)
 result=capture(first,"result",2)
 assert parent and result
 assert base["source"]==parent["source"]==result["source"]
 second=state(op="click",x=50,y=20)
 b,=row(second,"data-key=red")
 assert a["identity"]==b["identity"] and a["box"]!=b["box"]
 third=state(op="click",x=150,y=20)
 assert not row(third,"data-key=blue") and row(third,"data-key=new")
 fourth=state(op="click",x=250,y=20)
 assert row(third,"data-key=new")==row(fourth,"data-key=new")
 state(op="click",x=350,y=20)
 fifth=state(op="hover",x=140,y=150)
 cover=capture(fifth,"occluded")
 assert cover and cover["foreground"]
 last=state(op="click",x=450,y=20)
 assert not row(last,'data-key=new')
 assert not capture(last,"ambiguous")
 save(root/"matrix.json",dict(reordered=True,recycled=True,remounted=True,occluded=True,ambiguousRejected=True))
 assert base["meta"]["hover"] and cover["meta"]["front"]
 with Image.open(root/"hover/plate.png") as plate,Image.open(root/"hover/subject.png") as subject:
  assert subject.getchannel("A").getextrema()[0]==0
  assert sum(subject.getchannel("A").histogram()[1:255])>0
  # The fixture uses an uninterrupted, solid backing; no old glyph or shadow may remain.
  assert all(lo==hi for lo,hi in plate.crop(tuple(base["bounds"])).convert("RGB").getextrema())
  assert base["moveRange"][2]>400
  moved=plate.convert("RGBA")
  moved.alpha_composite(subject.convert("RGBA"),dest=(400,0))
  assert not ImageChops.difference(moved.convert("RGB"),plate.convert("RGB")).crop(tuple(base["bounds"])).getbbox()
  assert ImageChops.difference(moved.convert("RGB"),plate.convert("RGB")).getbbox()
 assert row(last,'data-key=row0')
 scroll=state(op="scroll",y=240)
 assert not row(scroll,'data-key=row0') and row(scroll,'data-key=row')
 state(op="scroll",y=-240)
 modal=state(op="click",x=50,y=70)
 assert len(row(modal,'data-key=save'))==2
 button=next(entry for entry in row(modal,'data-key=save') if 'modal' in entry['identity'])
 x,y,r,b=button["box"]
 state(op="click",x=(x+r)/2,y=(y+b)/2)
 changed=state(op="click",x=150,y=70)
 assert row(changed,"data-key=save")[0]["identity"]!=row(first,"data-key=save")[0]["identity"]
 back=state(op="click",x=250,y=70)
 assert row(back,"data-key=save")==row(first,"data-key=save")
 save(root/"verified.json",dict(scroll=True,route=True,dialog=True,cleanPlate=True,relocation=True))
 print("OK")