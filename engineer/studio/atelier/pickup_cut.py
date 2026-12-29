"""Internal pickup checks. Bind a replacement to a single existing input and its neighbours."""
from copy import deepcopy
from urllib.parse import urlsplit
from hub import digest
from source import load,sha
from projector import at


def state(view):
    url=urlsplit(view["url"])
    if view.get("error"):
        raise ValueError("browser error at splice")
    return digest([url.path,url.query,url.fragment,view["text"],view["inputs"],view["layers"]])


def match_inputs(before,after):
    if not before or not after:
        raise ValueError("missing action")
    if len(after)==1:
        if before!=after[0]:
            raise ValueError("changed action")
        return
    if (before.get("op")!="type" or any(a.get("op")!="type" or not a.get("text")
                                      or set(a)!={"op","text"} for a in after)
            or "".join(a["text"] for a in after)!=before.get("text")):
        raise ValueError("replacement input mismatch")


def bind(plan,index,original,replacement,source,start,count):
    scene=plan["scenes"][index]
    if len(scene["events"])!=1 or count<1 or start<0:
        raise ValueError("expected one filmed action")
    event=scene["events"][0]
    first,last=scene["start"],scene["end"]
    if any(tr["start"]<last and tr["end"]>=first for tr in plan.get("actorTracks",())):
        raise ValueError("recapture detached layers before rebinding")
    proof=load(replacement/"source-proof.json")
    new_hash=sha(replacement/"video.bin")
    trace=load(replacement/"recipe.json")["activity"]
    if (proof["archive"]!=source or trace["video"]!=new_hash or not proof["scripts"]
            or any(s not in trace["active"]["scripts"] for s in proof["scripts"])):
        raise ValueError("unverified source or recording")
    def inputs(folder):
        return [x for x in load(folder/"time.json")["events"] if "input" in x]
    old,new=inputs(original),inputs(replacement)
    i=event["id"]
    if start+count>=len(new) or not 0<=i<len(old)-1:
        raise ValueError("missing following action")
    match_inputs(old[i]["input"],[r["input"] for r in new[start:start+count]])
    if old[i]["input"]["op"]!=event["op"] or old[i+1]["input"]!=new[start+count]["input"]:
        raise ValueError("wrong edit boundary")
    a,b=[load(folder/"evidence.json") for folder in (original,replacement)]
    edges=[state(a[i]),state(a[i+1])]
    if edges!=[state(b[start]),state(b[start+count])] or edges[0]==edges[1]:
        raise ValueError("unmatched product state")
    left=at(plan,first)
    right=at(plan,last)
    contact=old[i]["time"]
    begin=new[start]["time"]
    stop=new[start+count]["time"]
    if not left<contact<right<=old[i+1]["time"] or not begin<stop:
        raise ValueError("unsupported source clock")
    timing=[(left,begin-(contact-left)),(contact,begin),
            (right,stop-(old[i+1]["time"]-right))]
    if timing[0][1]<0 or timing[-1][1]<=new[start+count-1]["time"]:
        raise ValueError("insufficient footage")
    cues=[row for row in plan["cues"] if len(row)==3 and row[2]==i]
    if not cues or any(abs(row[0]-event["time"])>1/30 for row in cues):
        raise ValueError("missing synchronized cue")
    joins=[j for j in plan.get("sourceJoins",[]) if j["cut"] in (first,last)]
    if count>1 and (event["op"]!="type" or i in plan.get("sync",[])):
        raise ValueError("re-score a hard sync change before splicing")
    from projector import Reader
    original_reader=Reader(original)
    pickup_reader=Reader(replacement)
    try:
        old_pixels={original_reader.data(j) for j,t in enumerate(original_reader.times)
                    if contact<=t<right}
        changed=[]
        complete=None
        for frame in range(first,last):
            t=at(plan,frame)
            if t<contact:
                continue
            mapped=begin+(t-contact)*(timing[-1][1]-begin)/(right-contact)
            pixels=pickup_reader.data(pickup_reader.index(mapped))
            if pixels not in old_pixels:
                changed.append(frame)
            elif mapped>=new[start+count-1]["time"] and complete is None:
                complete=frame
        if complete is None or (count>1 and not any(x<complete for x in changed)):
            raise ValueError("no visual proof of replacement and original result")
    finally:
        original_reader.file.close()
        pickup_reader.file.close()
    if count>1 and count!=2:
        raise ValueError("only one additional contact is supported")
    return dict(planHash=digest(plan),raw=new_hash,completion=complete,intermediate=changed,original=sha(original/"video.bin"),archive=source,
                evidence=sha(replacement/"evidence.json"),clock=sha(replacement/"time.json"),
                event=i,scene=index,edges=edges,timing=timing,actions=[start,count],
                title=scene.get("words",""),typeMap=plan.get("typeMap",{}).get(str(index)),
                cues=cues,joins=joins,object=event.get("transitionKey"),diagnostic=True,
                verified=False,humanApproved=False)


def apply_pickup(plan,binding):
    if binding.get("planHash")!=digest(plan):
        raise ValueError("edit changed after pickup")
    updated=deepcopy(plan)
    scene=updated["scenes"][binding["scene"]]
    if (scene["events"][0]["id"]!=binding["event"] or scene.get("words","")!=binding["title"]
            or scene["events"][0].get("transitionKey")!=binding["object"]):
        raise ValueError("stale pickup")
    reading=scene.get("attention",{}).get("readFrames",0)
    if reading and scene["end"]-binding["completion"]<reading:
        raise ValueError("pickup would truncate approved result reading time")
    if binding["actions"][1]>1:
        path=updated["paths"][str(binding["event"])]
        path["turn"]=binding["completion"]
        scene["pickupCue"]=[binding["completion"]/30,"key",binding["event"]]
    scene["pickup"]=digest(binding)
    for j in updated.get("sourceJoins",[]):
        if j in binding["joins"]:
            j["pickup"]=scene["pickup"]
    return updated


class PickupReader:
    def __init__(self,reader,binding):
        self.reader=reader
        self.timing=binding["timing"]
        for name,key in [("video.bin","raw"),("time.json","clock"),("evidence.json","evidence")]:
            if sha(reader.f/name)!=binding[key]:
                raise ValueError("pickup changed")

    def index(self,t):
        for (a,x),(b,y) in zip(self.timing,self.timing[1:]):
            if a<=t<=b:
                return self.reader.index(x+(y-x)*(t-a)/(b-a))
        raise ValueError("outside the pickup")

    def data(self,i):
        return self.reader.data(i)


def pickup_sound(master,target,plan,binding):
    # Keep all score samples outside this contact unchanged.
    import wave
    import numpy as np
    from instruments import effect,SR
    scene=plan["scenes"][binding["scene"]]
    if scene.get("pickup")!=digest(binding):
        raise ValueError("stale sound binding")
    with wave.open(str(master),"rb") as src:
        params=src.getparams()
        if params[:3]!=(2,2,SR):
            raise ValueError("unexpected master format")
        pcm=np.frombuffer(src.readframes(params.nframes),dtype="<i2").reshape(-1,2).copy()
    if scene.get("pickupCue"):
        t,kind,eid=scene["pickupCue"]
        start=round(t*SR)
        cue=effect(kind,eid%6)
        stop=start+len(cue)
        if stop>min(len(pcm),round(scene["end"]*SR/30)):
            raise ValueError("cue tail crosses edit")
        result=pcm[start:stop].astype(float)+cue[:,None]*2400
        if np.abs(result).max()>=32767:
            raise ValueError("pickup mix clips")
        pcm[start:stop]=np.rint(result).astype("<i2")
    with wave.open(str(target),"wb") as out:
        out.setparams(params)
        out.writeframes(pcm.tobytes())
    return dict(master=sha(master),review=sha(target),cue=scene.get("pickupCue"))


def render_internal(v,folder,plan,script,original,replacement,binding,master,scenes,width=960):
    """Render an internal review window only. No delivery or approval records are written."""
    from contextlib import ExitStack
    from projector import Reader,scene_key,setup,encode_range,mux
    from audit import read_metrics
    from source import save

    revised=apply_pickup(plan,binding)
    group=[revised["scenes"][i] for i in scenes]
    if (not group or binding["scene"] not in scenes or
            any(b["start"]!=a["end"] for a,b in zip(group,group[1:]))):
        raise ValueError("select contiguous scenes including the pickup")
    lo,hi=group[0]["start"],group[-1]["end"]
    if not 180<=hi-lo<=360:
        raise ValueError("internal repair window must be 6 to 12 seconds")
    if sha(original/"video.bin")!=binding["original"]:
        raise ValueError("original changed")
    folder.mkdir(parents=True,exist_ok=True)
    sound=pickup_sound(master,folder/"internal.wav",revised,binding)
    setup(v,folder,revised,script)
    files=[]
    with ExitStack() as stack:
        old=Reader(original)
        stack.callback(old.file.close)
        new=Reader(replacement)
        stack.callback(new.file.close)
        reader=PickupReader(new,binding)
        for scene in group:
            key=scene_key(revised,scene,script,binding["original"],width)
            source=reader if scene["id"]==binding["scene"] else old
            files.append(encode_range(v,source,folder,revised,scene["start"],scene["end"],key,width))
    target=folder/"internal-only.mp4"
    mux(folder,files,folder/"internal.wav",target,(hi-lo)/30,lo/30)
    metrics=read_metrics(target)
    if not metrics["clock"] or metrics["frames"]!=hi-lo or metrics["black"]:
        raise ValueError("failed internal pickup clock or empty frames")
    result=dict(diagnostic=True,verified=False,humanApproved=False,source=binding,sound=sound,
                parts=[sha(x) for x in files],metrics=metrics,sha=sha(target))
    save(folder/"internal.json",result)
    return result
