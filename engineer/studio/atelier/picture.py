"""Full-bleed scene programs. Render only inside an offline worker."""

from score import *
from projector import setup, samples, vm, Image, io, sp, encode_range, mux, ImageStat
from audit import read_metrics
from rhythm import profile


def foreground(rgb):
    """Use a uniform perimeter as the background. Avoid guessing from the centre."""
    if not rgb.size:
        return None
    edge = np.concatenate((rgb[0],rgb[-1],rgb[1:-1,0],rgb[1:-1,-1])).astype("int16")
    background = np.median(edge,axis=0).astype("int16")
    if (np.abs(edge-background).max(axis=1)<=12).mean()<.90:
        return None
    return np.abs(rgb.astype("int16")-background).max(axis=2)>44


def visible_span(rgb):
    """Measure occupied columns, not the union of previous and current layouts."""
    dark = rgb.min(axis=2)
    ink = foreground(rgb)
    if ink is None:
        return None
    cols = np.flatnonzero(ink.mean(axis=0) > .06)
    if len(cols) < 8:
        return None
    colour = (rgb.max(axis=2) - dark > 60) & ink
    return [float(cols[0]/rgb.shape[1]), float((cols[-1]+1)/rgb.shape[1]),
            bool(colour.mean() > .08 and colour.sum() > .55*ink.sum())]


def response_path(frames):
    """Smoothed centre and extent of actual moving pixels, in source-band units."""
    samples = []
    for (i, before), (j, after) in zip(frames, frames[1:]):
        motion = np.max(np.abs(after.astype("int16")-before), axis=2) > 34
        mass = motion.mean(axis=0)
        if mass.mean()<.012:
            continue
        x = (np.arange(len(mass))+.5)/len(mass)
        center = float(np.average(x, weights=mass))
        spread = float(np.average((x-center)**2, weights=mass)**.5)
        samples.append([(i+j)*.5, center, spread, float(mass.mean())])
    if len(samples)<2:
        return []
    times, centers, spreads, weights = np.asarray(samples).T
    def point(t):
        gain = weights*np.exp(-.5*((times-t)/5.0)**2)
        return [t, float(np.average(centers, weights=gain)),
                float(np.average(spreads, weights=gain))]
    return [point(row[0]) for row in samples]


def study_regions(rgb, box):
    """Rectangular source fragments separated by actual blank gutters, never inferred layers."""
    x,y,w,h = box
    pixels = rgb[y:y+h,x:x+w]
    if pixels.shape[:2]!=(h,w) or min(w,h)<26 or max(w,h)<80:
        return []
    active = foreground(pixels)
    if active is None:
        return []

    def runs(mask):
        filled = np.flatnonzero(mask)
        if len(filled):
            for group in np.split(filled,np.flatnonzero(np.diff(filled)>4)+1):
                yield int(group[0]),int(group[-1])+1

    pieces = []
    for top,bottom in runs(active.any(axis=1)):
        if bottom-top<24:
            continue
        for left,right in runs(active[top:bottom].any(axis=0)):
            if left<2 or right>w-2 or right-left<24:
                continue
            for start,stop in runs(active[top:bottom,left:right].any(axis=1)):
                y0,y1 = top+start,top+stop
                if (y0<1 or y1>h-1 or y1-y0<24
                        or active[y0:y1,left:right].mean()<.45):
                    continue
                pieces.append([x+left,y+y0,right-left,y1-y0])
    return pieces[:24] if len(pieces)>=3 else []


def measure_responses(folder, plan):
    from projector import Reader, at
    events = []
    for scene in plan["scenes"]:
        scene.pop("study",None)
        for event in scene["events"]:
            event.pop("liveSpan",None)
            event.pop("responsePath",None)
            event.pop("resultBox",None)
            if event.get("splitBySpace") or (scene.get("attention") and len(event.get("bands",[]))==2):
                events.append(event)
    if not events:
        return
    reader = Reader(folder)
    try:
        opener = plan["scenes"][0]
        if (events[0].get("splitBySpace") and not opener["events"] and plan.get("clips") and list(plan["clips"][0][:2])==[0,opener["end"]]
                and plan["clips"][0][2]==plan["clips"][0][3]
                and events[0]["begin"]==opener["end"]):
            frame = reader.index(at(plan,0))
            with Image.open(io.BytesIO(reader.data(frame))) as image:
                pixels = np.asarray(image.convert("RGB").resize((1536,864)))
            boxes = study_regions(pixels,events[0]["bands"][1])
            if boxes:
                opener["study"] = dict(frame=frame,boxes=boxes,event=events[0]["id"])
        for event in events:
            x,y,w,h = event["bands"][1]
            endpoints = []
            for i in (event["begin"],event["stop"]-1):
                data = reader.data(reader.index(at(plan,i)))
                with Image.open(io.BytesIO(data)) as image:
                    endpoints.append(np.asarray(image.convert("RGB").resize((1536,864))))
            from reading import change_box
            box = change_box(*endpoints,event["bands"][1],event["bands"][0])
            if box:
                event["resultBox"] = box
            if not event.get("splitBySpace"):
                continue
            spans = [visible_span(frame[y:y+h,x:x+w]) for frame in endpoints]
            if all(spans):
                event["liveSpan"] = spans
                if (w>=5*h and event["stop"]-event["begin"]>=36
                        and all(span[2] for span in spans)):
                    frames = []
                    for i in range(event["begin"],event["stop"],4):
                        data = reader.data(reader.index(at(plan,i)))
                        with Image.open(io.BytesIO(data)) as image:
                            region = image.convert("RGB").resize((1536,864)).crop((x,y,x+w,y+h))
                            frames.append((i,np.asarray(region.resize((256,24)))))
                    event["responsePath"] = response_path(frames)
    finally:
        reader.file.close()


def plan_for(t):
    p = performed(t)
    take = t.snapshot("take")
    from framing import prepare_layers
    from projector import join_windows
    if take.get("folder"):
        join_windows(p,(t.snapshot("blocking") or {}).get("tracks",{}))
    prepare_layers(t, p)
    if take.get('folder'):
        measure_responses(t.path / take['folder'], p)
    from plates import tracks

    p["actorTracks"] = tracks(
        p, t.snapshot("plates") or {}, t.snapshot("artDirection") or {}, take=take
    )
    from intent import check_landings
    check_landings(p)
    if p["actorTracks"]:
        p["layerFolder"] = take["folder"]
    concert = t.snapshot("concert")
    if concert:
        comparison = t.snapshot("viewChoice") if t.snapshot("comparison") else None
        p["treatments"] = (comparison or {}).get("shots", concert["shots"])
        blocking = t.snapshot("blocking") or {}
        p["paths"] = dict(blocking.get("tracks",{}))
        if "direction" in p:
            from camera_repair import apply
            apply(p, t.snapshot("cameraRepair") or {})
        for scene, surface in blocking.get("treatments",{}).items():
            p["treatments"][int(scene)]["treatment"]=surface
        p["visualDecision"] = (comparison or {}).get("choice", "director")
        p["coverage"] = {str(x["id"]): x for x in t.snapshot("coverageMap")["events"]}
        p["sync"] = concert["brief"]["hits"]
    if concert:
        p["actorTracks"] = [
            tr for tr in p["actorTracks"] if tr["end"] <= p["frames"] - 32
        ]
    tag = t.snapshot("soundLock")["choose"]
    a = t.snapshot("mix" + tag)
    type_map = t.snapshot("typeMap") or {}
    for s in p["scenes"]:
        apply_caption(s,type_map)
    if concert and "direction" in p:
        from carry_track import prepare
        prepare(p,t.snapshot("plates") or {},t.snapshot("artDirection") or {},take,t.path)
        check_landings(p)
        if p["actorTracks"]:
            p["layerFolder"]=take["folder"]
    p.update(
        bpm=a["bpm"],
        score=tag,
        cues=a["cue"],
        typeMap=(t.snapshot("typeMap") or {}).get("typeMap", {}),
    )
    return p


def apply_caption(s,type_map):
    revisions = type_map.get("copy", {})
    if not s["events"] and str(s["id"]) in type_map.get("withdrawn", []):
        s["withdrawCopy"] = True
        s["words"] = ""
    if s["events"] and str(s["id"]) in revisions:
        s["words"] = revisions[str(s["id"])]
        if s["words"] and str(s["id"]) in type_map.get("copyAt",{}):
            s["copyAt"] = type_map["copyAt"][str(s["id"])]


class Blank:
    def __init__(self):
        self.file = io.BytesIO()
        Image.new("RGB", (2, 2)).save(self.file, "JPEG")

    def index(self, t):
        return 0

    def data(self, i):
        return self.file.getvalue()


def rough(f, source, plan, code, version):
    with vm(1320) as v:
        setup(v, f, plan, code)
        rd = Reader(f / source) if source else Blank()
        try:
            out = f / ("proof-" + version + ".mp4")
            pipe = sp.Popen(
                [
                    FF,
                    "-y",
                    "-loglevel",
                    "error",
                    "-f",
                    "image2pipe",
                    "-framerate",
                    "10",
                    "-vcodec",
                    "mjpeg",
                    "-i",
                    "-",
                    "-i",
                    str(f / ("master" + plan["score"] + ".wav")),
                    "-c:v",
                    "libx264",
                    "-threads",
                    "3",
                    "-pix_fmt",
                    "yuv420p",
                    "-preset",
                    "veryfast",
                    "-c:a",
                    "aac",
                    "-t",
                    str(plan["frames"] / 30),
                    str(out),
                ],
                stdin=sp.PIPE,
            )
            logs = []
            try:
                for raw, rec in samples(v, rd, plan, range(0, plan["frames"], 3), 640):
                    pipe.stdin.write(raw)
                    logs.append(rec)
            finally:
                pipe.stdin.close()
                status = pipe.wait()
            if status:
                raise ValueError("preview encoder")
            stats = check_frames(plan, logs, stride=3)
            save(f / ("trace-" + version + ".json"), logs)
            return dict(
                file=out.name, hash=sha(out), scenes=stats, profile=profile(out)
            )
        finally:
            rd.file.close()


def check_frames(plan, logs, stride=1):
    from reading import interval
    out = []
    for s in plan["scenes"]:
        rows = [r for r in logs if s["start"] <= r["i"] < s["end"]]
        missing = []
        camera = []
        for e in s["events"]:
            group = [r for r in rows if e["begin"] <= r["i"] < e["stop"]]
            if "direction" in plan:
                from camera_repair import movement
                camera.append(movement(e,group))
            if not any(r["used"] for r in group):
                missing.append(e["id"])
        words = list(dict.fromkeys(str(g[0]) for r in rows for g in r["text"] if g))
        result = interval(s,rows,stride)
        anchors = [m for r in rows for m in r["marks"] if isinstance(m, dict)]
        out.append(
            dict(
                scene=s["id"],
                **({"camera":camera} if camera else {}),
                **({"resultWindow":result} if result else {}),
                missing=missing,
                used=sum(bool(r["used"]) for r in rows),
                n=len(rows),
                words=words[:40],
                offscreenPointer=sum(m.get("inside") is False for m in anchors),
                tracked=sum("inside" in m for m in anchors),
            )
        )
    return out


def validate_preview(proof):
    if any(s["missing"] for s in proof["scenes"]):
        raise ValueError(
            "SCENE="
            + str(next(s["scene"] for s in proof["scenes"] if s["missing"]))
            + " missing live recorded actions "
            + J(proof["scenes"])[:700]
        )
    if max(proof["profile"]["motion"]) < 0.1:
        raise ValueError("static movie")


def register_picture(t):
    attach(t)
    register_audio(t)
    t.ledger.put("renderCore", sha(HERE / "stage.js"))
    t.ledger.put(
        "renderer",
        dict(
            kit=sha(HERE / "motionkit.js"), core=sha(HERE / "stage.js"), api="scene-v1"
        ),
    )
