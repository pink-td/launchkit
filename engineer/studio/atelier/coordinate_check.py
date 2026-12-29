"""Replay the archived gesture calibration through the actual crop and cursor renderer."""
from projector import Reader, setup, samples, vm, op, pull, load, save, HERE
from sequence import geometry
from pathlib import Path
from PIL import Image
import io, os
import numpy as np


def check_locked_capture(source, nested, movie):
    """Check the calibration page against both source pixels and delivered frames."""
    import subprocess
    from record import FF
    click = [e for e in load(nested/"time.json")["events"] if "input" in e][-1]
    frame = click["before"]["frames"][0]
    assert frame["point"] == [200,200] and frame["scroll"] == [0,240]
    with (nested/"video.bin").open("rb") as stream:
        for _, size in load(nested/"time.json")["frames"]:
            last = stream.read(size)
        with Image.open(io.BytesIO(last)) as im:
            pixel = im.convert("RGB").getpixel((round(310*im.width/1536), round(330*im.height/864)))
            assert pixel[0] > 200 and max(pixel[1:]) < 80

    events = geometry(source)["events"]
    rows = load(movie.with_suffix(".json"))["frames"]
    reader = Reader(source)
    traces, matrices, errors, delays = [], set(), [], []
    cancelled = 0
    try:
        inputs = [e for e in reader.info["events"] if "input" in e]
        assert inputs[0]["after"]["scroll"] == [0,600]
        assert inputs[1]["after"]["focus"] == ["BUTTON","start"]
        for i,row in enumerate(rows):
            j = row["media"]
            assert row["i"] == i and row["used"] and reader.index(i/30) == j
            marks = [m for m in row["marks"] if isinstance(m,dict)]
            projection, = [m for m in marks if "projection" in m]
            a,b,c,d,x,y = projection["matrix"]
            matrices.add(tuple(projection["matrix"]))
            e = events[projection["projection"]]
            assert round(e["at"]*30) <= i or e["op"] == "scroll"
            pointers = [m for m in marks if "inside" in m]
            if e["op"] == "scroll":
                assert not pointers
                continue
            if j >= e.get("cancelFrame",float("inf")):
                assert not pointers
                cancelled += 1
                continue
            marker, = pointers
            assert marker["inside"] and marker["frame"] == j
            if e["op"] == "click":
                px,py = e["x"],e["y"]
                assert any(l[3]<=px<=l[3]+l[5] and l[4]<=py<=l[4]+l[6] for l in events[0]["layers"])
            else:
                with Image.open(io.BytesIO(reader.data(j))) as im:
                    rgb = np.asarray(im.resize((768,432)))
                yy,xx = np.where((rgb[:,:,0]>205)&(rgb[:,:,1]<190)&(rgb[:,:,2]<115))
                px,py = xx.min()+xx.max()+1, yy.min()+yy.max()+1
                delays.append(marker["lag"] or 0)
            target = [a*px+c*py+x,b*px+d*py+y]
            errors.append(float(np.linalg.norm(np.subtract(target,marker["point"]))))
            assert all(0 <= v <= limit for v,limit in zip(marker["point"],[1920,1080]))
        assert len(matrices) == 1 and cancelled and min(delays)>=0 and max(delays)<.1 and max(errors)<4
        decoded = subprocess.check_output([FF,"-loglevel","error","-xerror","-i",str(movie),
                                           "-vf","scale=384:216","-pix_fmt","rgb24","-f","rawvideo","-"])
        frames = np.frombuffer(decoded,np.uint8).reshape(-1,216,384,3)
        assert len(frames) == len(rows)
        mask = (frames[:,:,:,0]>205)&(frames[:,:,:,1]<190)&(frames[:,:,:,2]<115)
        for g,e in zip(reader.info["gestures"],events[2:]):
            lo,hi = round(g["start"]*30),round(g["end"]*30)
            path = []
            for pixels in mask[lo-2:hi+6]:
                cols = np.flatnonzero(pixels.sum(axis=0)>6)
                path.append(int(2*(cols[0]+cols[-1]+1)))
            dest = e["x"] if e.get("cancel") else e["x2"]
            assert len(set(path[2:-5]))>=5 and any(600<v<840 for v in path)
            assert abs(path[0]-e["x"])<6 and abs(path[-1]-dest)<6
            traces.append(path)
        assert len(traces) == 2
        return dict(frames=len(rows),pointers=len(errors),cancelled=cancelled,maxError=max(errors),
                    maxLag=max(delays),paths=traces)
    finally:
        reader.file.close()


def render_locked_capture(r, out):
    from projector import Reader,setup,vm,encode_range
    from choreography import package
    from hub import digest
    from source import load,save,sha
    from sequence import geometry
    out.mkdir(exist_ok=True,parents=True)
    t=load(r/'time.json')
    es=geometry(r)['events']
    n=round((t['end']-t['start'])*30)
    for i,e in enumerate(es):
     e.update(begin=round(e['at']*30) if i else 0,stop=round(es[i+1]['at']*30) if i+1<len(es) else n,time=e["at"])
    s=dict(id=0,start=0,end=n,seconds=n/30,events=es,words='',layers=[e.get("layers",[]) for e in es])
    p=dict(frames=n,clips=[[0,n,0,n/30]],scenes=[s],events=es,paths={str(e['id']):dict(camera='locked') for e in es},treatments=[dict(treatment='native',base='#ffffff',light='#eeeeee',x=.5,y=.5,reveal=.5)],brand='Demo',bpm=110,sync=[],details={},typeMap={},actorTracks=[])
    script=package(["function shot(s,u,t,beat,D){fill('#fff');D.take(0,0,W,H)}"])
    rd=Reader(r)
    try:
        with vm(1360) as v:
         setup(v,out,p,script)
         path=encode_range(v,rd,out,p,0,n,digest([script,p,sha(r/'video.bin')]),960)

    finally:
        rd.file.close()
    save(out/'check.json',dict(path=path.name,plan=p,source=sha(r/'video.bin')))
    result=check_locked_capture(r,r.parent/'_frame_check',path)
    save(out/'mapping.json',result)
    return result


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
