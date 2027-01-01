"""Prove a reversible lift of a live control over successive recorded actions."""
from contextlib import closing
from io import BytesIO
import math

from PIL import Image, ImageChops, ImageStat
from source import sha


def pose(track, i):
    x,y,w,h = track["home"]
    a,b = track["depart"],track["land"]
    u = max(0,min(1,(i-a)/track["travel"],(b-i)/track["travel"]))
    eased = u*u*u*(10-15*u+6*u*u)
    grow = max(0,2*eased-1)
    gain = 1+(track["scale"]-1)*grow*grow*(3-2*grow)
    return [x,y+track["rise"]*eased,w*gain,h*gain]


def box(row):
    x,y,w,h = row
    return (math.floor(x-w/2),math.floor(y-h/2),math.ceil(x+w/2),math.ceil(y+h/2))


def clear(frame,home,dest,paper):
    region=frame.crop(dest)
    l,t,r,b=home
    region.paste(paper,(l-dest[0],t-dest[1],r-dest[0],b-dest[1]))
    return all(lo>=c-16 and hi<=c+16 for (lo,hi),c in zip(region.getextrema(),paper))


def prove(plan, obj, folder, reason, reader):
    from projector import at
    if obj.get("foreground") or not reason.strip():
        raise ValueError("missing clean layer or editorial reason")
    scenes=plan["scenes"]
    end=next((j for j,s in enumerate(scenes) if any(e["id"]==obj["event"] for e in s["events"])), -1)
    if end<2:
        raise ValueError("need two earlier scenes")
    group=scenes[end-2:end+1]
    if any(s.get("words") or not s["events"] for s in group):
        raise ValueError("cannot displace captions or titles")
    event=group[-1]["events"][0]
    if event["id"]!=obj["event"] or event["op"]!="click" or not event.get("changed"):
        raise ValueError("no recorded landing result")
    art=folder/"layers"/obj["id"]
    if sha(art/"plate.png")!=obj["plate"] or sha(art/"object.png")!=obj["subject"]:
        raise ValueError("stale plate")
    width,height=obj["imageSize"]
    if min(width,height)<=0 or obj.get("meta",{}).get("viewport")!=[1536,864]:
        raise ValueError("invalid source viewport")
    l,t,r,b=[round(x*1536/width) for x in obj["bounds"]]
    if width*9!=height*16 or not (l<=event["x"]<r and t<=event["y"]<b):
        raise ValueError("anchor outside control")
    with Image.open(art/"plate.png") as im:
        patch=im.convert("RGB").crop(obj["bounds"])
        if any(hi-lo>8 for lo,hi in patch.getextrema()):
            raise ValueError("complex backing")
        paper=patch.getpixel((0,0))
    a,m,z=group
    land=math.floor(30*event["time"])-1
    depart=max(a["end"]-18,math.ceil(a["events"][-1]["time"]*30)+10)
    if any(left["end"]!=right["start"] for left,right in zip(group,group[1:])):
        raise ValueError("discontinuous parent")
    if a["end"]-depart<8 or land-z["start"]<2 or not 44<=land-depart<=240:
        raise ValueError("insufficient handles")
    track=dict(id=obj["id"],source=obj["subject"],plate=obj["plate"],bounds=obj["bounds"],
               start=a["start"],end=z["end"]-1,cut=m["start"],crossScene=True,
               seams=[m["start"],z["start"]],depart=depart,land=land,travel=22,
               home=[(l+r)/2,(t+b)/2,r-l,b-t],scale=1.22,reason=reason,
               event=event["id"],paper=paper,mode="liveLift")
    def read(i):
        data=reader.data(reader.index(at(plan,i)))
        with Image.open(BytesIO(data)) as src:
            return src.convert("RGB").resize((1536,864))
    home=(l,t,r,b)
    if not (2<=l<r<=1534 and 2<=t<b<=862):
        raise ValueError("unclear mask margin")
    result=tuple(event["changed"])
    if len(result)!=4 or not (0<=result[0]<result[2]<=1536 and 0<=result[1]<result[3]<=864):
        raise ValueError("missing result bounds")
    reference=read(land)
    before_result=reference.crop(result)
    last=min(event["stop"]-1,z["end"]-1)
    change=ImageChops.difference(before_result,read(last).crop(result))
    if last<=land or max(ImageStat.Stat(change).mean)<2:
        raise ValueError("unchanged result")
    track["result"]=dict(frame=last,box=result,mean=ImageStat.Stat(change).mean)
    subject=reference.crop(home)
    if max(hi-lo for lo,hi in subject.getextrema())<32:
        raise ValueError("missing subject")
    with Image.open(art/"before.png") as before:
        expected=before.convert("RGB").crop(obj["bounds"]).resize(subject.size)
    if max(ImageStat.Stat(ImageChops.difference(expected,subject)).mean)>32:
        raise ValueError("different control at landing")
    # Select a direction only if the swept area is free in every actual frame.
    directions=[-1,1]
    for i in range(depart,land+1):
        frame=read(i)
        if max(ImageStat.Stat(ImageChops.difference(subject,frame.crop(home))).mean)>3:
            raise ValueError("actor changed or occluded")
        if not clear(frame,home,(l-2,t-2,r+2,b+2),paper):
            raise ValueError("mask covers adjacent pixels")
        for sign in directions[:]:
            dest=box(pose(dict(track,rise=sign*(b-t)*2),i))
            # A pointer belonging to another interaction must not cover the lift.
            conflict=any(e["id"]!=event["id"] and e["begin"]<=i<e["stop"]
                         and e.get("x") is not None and e.get("y") is not None
                         and dest[0]-28<=e["x"]<=dest[2]+6 and dest[1]-44<=e["y"]<=dest[3]+6
                         for scene in group for e in scene["events"])
            if (conflict or min(dest[:2])<0 or dest[2]>1536 or dest[3]>864 or
                    not clear(frame,home,dest,paper)):
                directions.remove(sign)
        if not directions:
            raise ValueError("occluded travel")
    track["rise"]=directions[0]*(b-t)*2
    track["poses"]=[pose(track,i) for i in range(depart,land+1)]
    return track


def prepare(plan, plates, direction, take, root):
    from projector import Reader
    choices=direction.get("carry",[])
    if not isinstance(choices,list) or not take.get("folder") or not take.get("raw") or plates.get("source")!=take["raw"]:
        return
    for choice in choices:
        if not isinstance(choice,dict) or choice.get("leadScenes")!=2 or not isinstance(choice.get("id"),str):
            continue
        rows=[o for o in plates.get("objects",[]) if o["id"]==choice.get("id")]
        if len(rows)!=1:
            continue
        folder=root/take["folder"]
        try:
            reader=Reader(folder)
            with closing(reader.file):
                tr=prove(plan,rows[0],folder,str(choice.get("reason") or ""),reader)
            if tr["end"]>plan["frames"]-32:
                raise ValueError("release overlaps closing")
            if any(plan.get("paths",{}).get(str(e["id"]),{}).get("camera")!="locked"
                   for e in plan["events"] if tr["start"]<=e["begin"]<=tr["end"]):
                raise ValueError("independent camera already assigned")
            if any(x["start"]<=tr["end"] and x["end"]>=tr["start"] for x in plan["actorTracks"]):
                raise ValueError("another actor active")
            plan["actorTracks"].append(tr)
        except (KeyError,ValueError,OSError,TypeError,AssertionError) as ex:
            plan.setdefault("carryCuts",[]).append(dict(id=choice["id"],reason=str(ex)[:160]))
