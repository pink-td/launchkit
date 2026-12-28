"""Full-bleed scene programs. Render only inside an offline worker."""

from score import *
from projector import setup, samples, vm, Image, io, sp, encode_range, mux, ImageStat
from audit import read_metrics
from rhythm import profile


def visible_span(rgb):
    """Measure occupied columns, not the union of previous and current layouts."""
    dark = rgb.min(axis=2)
    ink = dark < 211
    cols = np.flatnonzero(ink.mean(axis=0) > .06)
    if len(cols) < 8:
        return None
    colour = (rgb.max(axis=2) - dark > 60) & ink
    return [float(cols[0]/rgb.shape[1]), float((cols[-1]+1)/rgb.shape[1]),
            bool(colour.mean() > .08 and colour.sum() > .55*ink.sum())]


def measure_responses(folder, plan):
    from projector import Reader, at
    events = [e for s in plan["scenes"] for e in s["events"] if e.get("splitBySpace")]
    if not events:
        return
    reader = Reader(folder)
    try:
        for event in events:
            x,y,w,h = event["bands"][1]
            spans = []
            for i in (event["begin"],event["stop"]-1):
                data = reader.data(reader.index(at(plan,i)))
                with Image.open(io.BytesIO(data)) as image:
                    spans.append(visible_span(np.asarray(image.convert("RGB").resize((1536,864)).crop((x,y,x+w,y+h)))))
            if all(spans):
                event["liveSpan"] = spans
    finally:
        reader.file.close()


def plan_for(t):
    p = performed(t)
    take = t.snapshot("take")
    from framing import prepare_layers
    prepare_layers(t, p)
    if take.get('folder'):
        measure_responses(t.path / take['folder'], p)
    from plates import tracks

    p["actorTracks"] = tracks(
        p, t.snapshot("plates") or {}, t.snapshot("artDirection") or {}
    )
    if p["actorTracks"]:
        p["layerFolder"] = take["folder"]
    concert = t.snapshot("concert")
    if concert:
        comparison = t.snapshot("viewChoice") if t.snapshot("comparison") else None
        p["treatments"] = (comparison or {}).get("shots", concert["shots"])
        blocking = t.snapshot("blocking") or {}
        p["paths"] = blocking.get("tracks",{})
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
    revisions = type_map.get("copy", {})
    for s in p["scenes"]:
        if not s["events"] and str(s["id"]) in type_map.get("withdrawn", []):
            s["withdrawCopy"] = True
            s["words"] = ""
        if s["events"] and str(s["id"]) in revisions:
            s["words"] = revisions[str(s["id"])]
    p.update(
        bpm=a["bpm"],
        score=tag,
        cues=a["cue"],
        typeMap=(t.snapshot("typeMap") or {}).get("typeMap", {}),
    )
    return p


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
            stats = check_frames(plan, logs)
            save(f / ("trace-" + version + ".json"), logs)
            return dict(
                file=out.name, hash=sha(out), scenes=stats, profile=profile(out)
            )
        finally:
            rd.file.close()


def check_frames(plan, logs):
    out = []
    for s in plan["scenes"]:
        rows = [r for r in logs if s["start"] <= r["i"] < s["end"]]
        missing = []
        for e in s["events"]:
            group = [r for r in rows if e["begin"] <= r["i"] < e["stop"]]
            if not any(r["used"] for r in group):
                missing.append(e["id"])
        words = list(dict.fromkeys(str(g[0]) for r in rows for g in r["text"] if g))
        anchors = [m for r in rows for m in r["marks"] if isinstance(m, dict)]
        out.append(
            dict(
                scene=s["id"],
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
