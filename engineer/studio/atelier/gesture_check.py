"""Offline calibration only. Exercise native inputs without model or repository access."""
from record import vm, op, pull, encode, save, load, FF, sp, Path
import os

PAGE = """<!doctype html><style>
body{margin:0;height:2400px;font:32px Arial;background:#172134;color:white}
section{position:absolute;top:850px;width:500px;height:440px;background:#305073}
#left{left:150px}#right{left:850px}
#item{position:absolute;left:200px;top:990px;width:240px;height:90px;background:#ff973b;color:black}
button{position:absolute;top:760px;left:240px;font-size:36px}
</style><button id="start">Ready</button><section id="left">Source</section>
<section id="right">Destination</section><div tabindex="0" id="item">Drag</div>
<script>
let down=false,x,y;
start.onclick=()=>start.textContent='Started';
item.onpointerdown=e=>{down=true;x=item.offsetLeft;y=item.offsetTop;
 item.setPointerCapture(e.pointerId);item.textContent='Pressed'};
item.onpointermove=e=>{if(down){item.style.left=e.pageX-120+'px';item.style.top=e.pageY-45+'px'}};
item.onpointerup=e=>{if(down){down=false;item.textContent=e.pageX>850?'Dropped':'Returned'}};
onkeydown=e=>{if(e.key==='Escape'&&down){down=false;item.style.left=x+'px';item.style.top=y+'px';
 item.textContent='Cancelled'}};
</script>"""


def verify_playback(folder):
    import numpy as np
    timing=load(folder/"time.json")
    inputs=[e for e in timing["events"] if "input" in e]
    assert inputs[0]["after"]["scroll"]==[0,600]
    assert inputs[1]["after"]["focus"]==["BUTTON","start"]
    decoded=sp.check_output([FF,"-loglevel","error","-xerror","-i",str(folder/"operation.mp4"),
                             "-vf","scale=384:216","-pix_fmt","rgb24","-f","rawvideo","-"])
    frames=np.frombuffer(decoded,np.uint8).reshape(-1,216,384,3)
    mask=(frames[:,:,:,0]>205)&(frames[:,:,:,1]<190)&(frames[:,:,:,2]<115)
    def center(row):
        cols=np.flatnonzero(row.sum(axis=0)>6)
        return int(2*(cols[0]+cols[-1]+1)) if len(cols) else None
    path=[center(row) for row in mask]
    result=[]
    for g,e in zip(timing["gestures"],inputs[2:]):
        a,b=round(g["start"]*30),round(g["end"]*30)
        pos=path[a:b+1]
        action=e["input"]
        dest=action["x"] if action.get("cancel") else action["x2"]
        assert len(set(pos))>=5 and abs(path[a-2]-action["x"])<6
        assert abs(path[b+5]-dest)<6 and any(600<x<840 for x in pos if x)
        result.append(dict(trajectory=pos,landed=path[b+5]))
    assert len(result)==2
    save(folder/"decoded.json",dict(frames=len(path),drags=result))
    print(result)


def run(folder):
    folder.mkdir(parents=True,exist_ok=True)
    (folder/"index.html").write_text(PAGE,encoding="utf8")
    steps=[dict(op="scroll",y=600),dict(op="click",x=296,y=182),
           dict(op="drag",x=320,y=435,x2=1100,y2=435),
           dict(op="drag",x=1100,y=435,x2=320,y2=435,cancel=True)]
    with vm(1450) as v:
        v.upload(folder/"index.html","/tmp/index.html")
        v.shell("cd /tmp && python3 -m http.server 8090",2,True)
        op(v,"init")
        op(v,"startCamera")
        states=[op(v,"step",actions=[step])["state"]["text"] for step in steps]
        op(v,"stopCamera")
        for k in ("video.bin","time.json"):
            pull(v,k,folder/k)
    save(folder/"states.json",states)
    assert "Started" in states[1] and "Dropped" in states[2] and "Cancelled" in states[3],states
    encode(folder)
    verify_playback(folder)
    print(load(folder/"measure.json")["health"])


if __name__=="__main__":
    run(Path(os.environ["LK_DATA"])/"atelier"/"_gesture_check")
