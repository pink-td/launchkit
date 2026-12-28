"""Offline VM regression. Run explicitly with the normal studio runtime."""
from picture import Blank
from projector import vm, setup, samples
from pathlib import Path
import tempfile
from picture import check_frames,validate_preview
plan=dict(frames=8,clips=[[0,8,0,1]],scenes=[dict(id=i,start=i,end=i+1,events=[dict(id=4,begin=4,stop=5)] if i==4 else []) for i in range(8)])
js="""function paint(t){
fill('#abc');
switch(Math.round(t*30)){
case 0:C.fillStyle='not-a-color';break;
case 1:fill(missingVariable);break;
case 2:C.translate(NaN,1);break;
case 3:for(let i=0;i<52000;i++)C.fillRect(0,0,1,1);break;
case 5:disk(50,50,20,grad(0,0,30,30,'#ff0','#fff'));break;
case 6:{const end=performance.now()+3500;while(performance.now()<end){}break}
case 7:rect(21,21,100,100,'#fff',5);break
}
}"""
with tempfile.TemporaryDirectory() as f, vm(1320) as v:
 setup(v,Path(f),plan,js)
 for i in range(8):
  try:
   raw,log=next(samples(v,Blank(),plan,[i],640))
   if i==4: validate_preview(dict(scenes=check_frames(dict(scenes=[plan["scenes"][i]]),[log])))
   assert i in (5,7) and raw, i
  except ValueError as ex:
   reason={0:"invalid color",1:"missingVariable",2:"invalid geometry",3:"drawing budget",4:"missing live",6:"timeout"}
   assert f"SCENE={i} " in str(ex) and reason[i] in str(ex), (i,ex)
print("six faults located, both intact scenes rendered")
