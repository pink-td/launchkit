"""Replay the archived gesture calibration through the actual crop and cursor renderer."""
from projector import Reader, setup, samples, vm, op, pull, load, save, HERE
from sequence import geometry
from pathlib import Path
from PIL import Image
import io, os
import numpy as np


def check(root):
    f=root/"_gesture_check"
    nested=root/"_frame_check"
    nested.mkdir(exist_ok=True)
    (nested/"index.html").write_text("""<style>body{margin:0;height:2000px}iframe{position:absolute;left:200px;top:780px;
      width:720px;height:450px;border:0;transform:scale(.75);transform-origin:0 0}</style>
      <iframe srcdoc="<body style='height:1500px'><button style='position:absolute;left:120px;top:400px;
      width:160px;height:80px' onclick='this.style.background=&quot;red&quot;'>test</button>
      <script>scrollTo(0,240)</script>"></iframe>""",encoding="utf8")
    reader=Reader(f)
    drags=[e for e in geometry(f)["events"] if e["op"]=="drag"]
    scenes,clips=[],[]
    for i,e in enumerate(drags):
        start=i*30
        e.update(begin=start,stop=start+30,time=start/30+.15)
        scenes.append(dict(id=i,start=start,end=start+30,events=[e]))
        clips.append([start,start+30,e["at"]-.1,e["at"]+.55])
    plan=dict(frames=60,bpm=100,scenes=scenes,clips=clips)
    script=(HERE/"motionkit.js").read_text("utf8")+"""
const overrides={};
function sequence(s,u,t){panel(s,t,[128,120,1280,720],[0,0,1920,1080],0,true)}
"""
    rows=[]
    try:
        with vm(1500) as v:
            v.upload(nested/"index.html","/tmp/index.html")
            v.shell("cd /tmp && python3 -m http.server 8090",2,True)
            op(v,"init")
            op(v,"startCamera")
            op(v,"step",actions=[dict(op="scroll",y=600)])
            op(v,"step",actions=[dict(op="click",x=350,y=330)])
            op(v,"stopCamera")
            for k in ("time.json","video.bin"):
                pull(v,k,nested/k)
            replay=Reader(nested)
            try:
                with Image.open(io.BytesIO(replay.data(len(replay.times)-1))) as frame:
                    pixel=frame.convert("RGB").getpixel((round(310*frame.width/1536),round(330*frame.height/864)))
                    assert pixel[0]>200 and max(pixel[1:])<80,pixel
            finally:
                replay.file.close()
            info=[r for r in load(nested/"time.json")["events"] if "input" in r][-1]
            print(info["before"],flush=True)
            setup(v,nested,plan,script)
            import hashlib
            hashes={}
            for jpeg,rec in samples(v,reader,plan,[*range(60),50,2,52,35,59,17],640):
                i=rec["i"]
                code=hashlib.sha256(jpeg).hexdigest()
                if i in hashes:
                    assert hashes[i]==code
                    continue
                hashes[i]=code
                idx=rec["media"]
                marker=next((m for m in rec["marks"] if isinstance(m,dict) and "inside" in m),None)
                if i>=30 and idx>=drags[1]["cancelFrame"]:
                    assert marker is None
                    rows.append(dict(i=i,cancelled=True))
                    continue
                assert marker["inside"]
                im=np.asarray(Image.open(io.BytesIO(reader.data(idx))).resize((768,432)))
                rgb=(im[:,:,0]>205)&(im[:,:,1]<190)&(im[:,:,2]<115)
                y,x=np.where(rgb)
                pos=np.array([x.min()+x.max()+1,y.min()+y.max()+1])
                error=np.linalg.norm((pos-[128,120])*1.5-marker["point"])
                rows.append(dict(i=rec["i"],target=pos.tolist(),marker=marker,error=round(float(error),2)))
    finally:
        reader.file.close()
    save(nested/"mapping.json",rows)
    frame=info["before"]["frames"][0]
    assert frame["point"]==[200,200] and frame["scroll"]==[0,240]
    shown=[row for row in rows if "marker" in row]
    assert len(rows)==60 and shown and len(shown)<60
    worst=max(r["error"] for r in shown)
    lag=max(r["marker"]["lag"] or 0 for r in shown)
    print(len(shown),worst,lag)
    assert worst<4 and lag<.1


if __name__=="__main__":
    check(Path(os.environ["LK_DATA"])/"atelier")
