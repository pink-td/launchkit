"""Link the same entity across recorded UI, simulated service and decoded delivery."""
from io import BytesIO
import subprocess
import numpy as np
from PIL import Image

from projector import FF, Reader, load, sha
from proof import changes


def cells(view, identity):
    nodes = [n for n in view["nodes"] if n[1] and n[4]>0 and n[5]>0]
    matches = [n for n in nodes if n[1].strip()==str(identity)]
    if len(matches)!=1:
        raise ValueError("ambiguous entity in UI")
    anchor, = matches
    return anchor, sorted((n for n in nodes if abs(n[3]-anchor[3])<4), key=lambda n:n[2])


def cell_box(node):
    _,_,x,y,w,h = node
    # Compare actual text, not a large region of empty cell background.
    return [int(x-w/2),int(y-h/2),int(x+w/2),int(y+h/2)]


def button(view, action):
    if action["op"] not in ("click","button"):
        return ""
    def normalize(label):
        # Component libraries often add typographic spaces between two Han glyphs.
        import re
        return re.sub(r"(?<=[一-鿿])\s+(?=[一-鿿])","",label.strip().lower())
    return next((normalize(label) for tag,label,x,y,w,h in view["nodes"]
                 if tag=="BUTTON" and ((action.get("text") and label==action["text"])
                  or (abs(action.get("x",-999)-x)<=w/2 and abs(action.get("y",-999)-y)<=h/2))),"")


def matches(value, text):
    if isinstance(value,bool):
        return text.strip().lower() in ({"true","yes","是","启用","开启","1"} if value
                                        else {"false","no","否","禁用","关闭","0"})
    return str(value)==text.strip()


def chain(evidence, timing, transition):
    inputs = [r for r in timing["events"] if "input" in r]
    views = evidence["views"]
    if len(views)!=len(inputs)+1:
        raise ValueError("unpaired UI state")
    def at(i):
        return timing["start"]+inputs[i]["time"]
    hit = transition
    writes = [i for i in range(len(inputs)) if at(i)<=hit["stamp"]]
    if not writes:
        raise ValueError("write outside take")
    action = writes[-1]
    refresh = next((i for i in range(action+1,len(inputs))
                    if inputs[i]["input"]["op"]=="reload" and at(i)<hit["again"]),None)
    if refresh is None or hit["again"]>timing["end"]:
        raise ValueError("no clean reload after write")
    if sum(r["path"]==hit["write"] and r["method"] in ("POST","PUT","PATCH")
           for r in evidence["requests"])!=1:
        raise ValueError("ambiguous write")
    cancelled = [i for i in range(action) if at(i)>hit["prior"]
                 and button(views[i],inputs[i]["input"]) in {"取消","cancel","放弃","discard"}]
    if not cancelled:
        raise ValueError("no recorded cancellation")
    cancel = cancelled[-1]
    if (not button(views[action],inputs[action]["input"])
            or button(views[action],inputs[action]["input"])==button(views[cancel],inputs[cancel]["input"])):
        raise ValueError("unidentified submit action")
    # The cancelled and committed attempts must operate the same form.
    def signature(i):
        return [(n[0],n[1],n[2],n[3]) for n in views[i]["nodes"]
                if n[0] in ("BUTTON","INPUT","SELECT","TEXTAREA")]
    attempt = action-cancel-1
    if (signature(cancel)!=signature(action) or attempt<2 or cancel<attempt
            or [r["input"] for r in inputs[cancel-attempt:cancel]]
            != [r["input"] for r in inputs[cancel+1:action]]):
        raise ValueError("different cancellation form")
    prior = next((i for i in range(0,cancel+1) if at(i)<hit["prior"]<=at(i+1)),None)
    if prior is None or prior>=cancel-attempt:
        raise ValueError("missing baseline")
    indices = [prior+1,cancel+1,action+1,refresh+1]
    def labels(nodes):
        return [n[1] for n in nodes]
    controls = [labels(cells(views[i],hit["control"])[1]) for i in indices]
    if not all(row==controls[0] for row in controls):
        raise ValueError("control changed in UI")
    identity, after = cells(views[action+1],hit["id"])
    before, negative, result, readback = [cells(views[i],hit["id"])[1] for i in indices]
    if (labels(before)!=labels(negative) or labels(result)!=labels(readback)
            or len(before)!=len(after)):
        raise ValueError("cancel or reload differs")
    changed = [b for a,b in zip(before,after) if a[1]!=b[1]
               and matches(hit["old"],a[1]) and matches(hit["new"],b[1])]
    if len(changed)!=1:
        raise ValueError("UI change not attributable to field")
    regions = [cell_box(identity),cell_box(changed[0])]
    for row in (before,readback):
        if ([cell_box(row[after.index(n)]) for n in (identity,changed[0])]!=regions):
            raise ValueError("result row moved between states")
    return dict(action=action, before=prior, cancelled=cancel, reload=refresh,
                baseline=at(cancel-attempt)-timing["start"]-.025,
                reloaded=at(refresh+1)-timing["start"]-.025 if refresh+1<len(inputs)
                    else timing["end"]-timing["start"],
                entity=hit["id"], key=hit["key"], control=hit["control"],
                field=hit["field"], old=hit["old"], new=hit["new"],
                write=hit["stamp"]-timing["start"], readback=hit["again"]-timing["start"],
                regions=regions)


def transitions(evidence,timing):
    try:
        hits = changes(evidence)
    except ValueError as exc:
        return [],[str(exc)]
    rows, gaps = [],[]
    for hit in hits:
        try:
            rows.append(chain(evidence,timing,hit))
        except (ValueError,IndexError,KeyError,TypeError) as exc:
            gaps.append(str(exc))
    return rows,gaps


def readable(source, output, mark, regions):
    a,b,c,d,x,y = mark["matrix"]
    left,top,w,h = mark["crop"]
    for l,t,r,u in regions:
        if not (left<=l<r<=left+w and top<=t<u<=top+h and np.hypot(c,d)*(u-t)>=21):
            return False
        for sx in (l,r):
            for sy in (t,u):
                if not (0<=a*sx+c*sy+x<1920 and 0<=b*sx+d*sy+y<1080):
                    return False
        # PIL inverse-samples the delivered pixels back into source coordinates.
        sample = output.transform((r-l,u-t), Image.Transform.AFFINE,
                (a,c,a*l+c*t+x,b,d,b*l+d*t+y), Image.Resampling.BILINEAR)
        original = np.asarray(source.crop((l,t,r,u)),dtype=float)
        observed = np.asarray(sample,dtype=float)
        ink = np.max(abs(original-np.median(original,axis=(0,1))),axis=2)>32
        if ink.sum()<18 or abs(original-observed)[ink].mean()>32:
            return False
        if not np.isfinite(observed).all():
            return False
    return True


def visible_frames(movie, reader, clip, logs, proof, minimum=9):
    first = clip["time"]+.18
    def capture(stamp):
        with Image.open(BytesIO(reader.data(reader.index(stamp)))) as src:
            return src.convert("RGB").resize((1536,864))
    reference = capture(proof["reloaded"])
    baseline = capture(proof["baseline"])
    if reader.times[reader.index(proof["reloaded"])]<proof["readback"]:
        return []
    region = proof["regions"][1]
    final = np.asarray(reference.crop(region),dtype=float)
    old = np.asarray(baseline.crop(region),dtype=float)
    changed = np.max(abs(final-old),axis=2)>35
    if changed.sum()<18:
        return []
    group = [r for r in logs if clip["begin"]<=r["i"]<clip["stop"]
             and r["i"]/30>=first and r["used"] and r["time"]>=proof["write"]]
    if len(group)<minimum:
        return []
    rows = group[-minimum:]
    if any(row["i"]!=rows[0]["i"]+i for i,row in enumerate(rows)):
        return []
    cmd = [FF,"-nostdin","-loglevel","error","-ss",str(rows[0]["i"]/30),
           "-i",str(movie),"-frames:v",str(minimum),"-an","-pix_fmt","rgb24","-f","rawvideo","pipe:1"]
    size = 1920*1080*3
    # Keep memory bounded for longer reading intervals.
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as decoder:
        try:
            for row in rows:
                pixels = decoder.stdout.read(size)
                if len(pixels)!=size:
                    return []
                j = reader.index(row["time"])
                if j!=row["media"] or reader.times[j]<proof["write"]:
                    return []
                source = capture(row["time"])
                actual = np.asarray(source.crop(region),dtype=float)
                if abs(actual-final)[changed].mean()>=abs(actual-old)[changed].mean():
                    return []
                output = Image.frombytes("RGB",(1920,1080),pixels)
                if not any(readable(reference,output,m,proof["regions"]) for m in row["marks"]
                           if isinstance(m,dict) and m.get("projection")==clip["id"]
                           and m.get("frame")==j):
                    return []
            if decoder.wait():
                return []
        finally:
            if decoder.poll() is None:
                decoder.kill()
    return [rows[0]["i"],rows[-1]["i"]]


def bundle(root, take, plan, logs, shots, movie):
    changes, gaps, reader = [],[],None
    if take.get("mode")=="stateful" and take.get("folder"):
        folder = root/take["folder"]
        changes,gaps = transitions(load(folder/"evidence.json"),load(folder/"time.json"))
        if changes:
            reader = Reader(folder)
    scenes = []
    try:
        for scene,shot in zip(plan["scenes"],shots,strict=True):
            detail = dict(scene=scene["id"],source=shot["provenance"],actions=[],mutations=[])
            for clip in scene["events"]:
                group = [r for r in logs if clip["begin"]<=r["i"]<clip["stop"] and r["used"]]
                shown = [r["media"] for r in group]
                detail["actions"].append(dict(id=clip["id"],op=clip["op"],
                    at=clip["time"], first=shown[0] if shown else None,
                    last=shown[-1] if shown else None,distinct=len(set(shown))))
                for change in changes:
                    if clip["id"]!=change["action"]:
                        continue
                    # A multi-action scene has no per-result allocation.
                    minimum = 9
                    if clip["id"] == scene["events"][-1]["id"]:
                        minimum = max(minimum,scene.get("attention",{}).get("readFrames",0))
                    frames = visible_frames(movie,reader,clip,logs,change,minimum)
                    detail["mutations"].append(dict(change,visible=frames,requiredFrames=minimum,
                        verified=bool(frames),returnTo=None if frames else "motion"))
            scenes.append(detail)
    finally:
        if reader:reader.file.close()
    omitted = [c["action"] for c in changes if not any(
        m["action"]==c["action"] for s in scenes for m in s["mutations"])]
    return dict(schema="EvidenceBundle/1",media=sha(movie),raw=take.get("raw"),clock=take.get("events"),
                evidence=take.get("viewHash"),scenes=scenes,
                sourceGaps=gaps,omitted=omitted,
                returnTo=("builder" if gaps else "director" if omitted else
                    "motion" if any(not m["verified"] for s in scenes for m in s["mutations"]) else None))
