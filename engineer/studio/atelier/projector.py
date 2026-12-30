"""Frame-accurate delivery of actual CDP frames into an isolated canvas program."""

from record import *
import io, base64, bisect, math, shutil
from PIL import Image, ImageStat, ImageChops


class Reader:
    def __init__(self, f):
        self.f = f
        self.info = load(f / "time.json")
        self.file = (f / "video.bin").open("rb")
        self.times = []
        self.pos = []
        p = 0
        for stamp, n in self.info["frames"]:
            self.times.append(stamp)
            self.pos.append([p, n])
            p += n
        assert self.file.seek(0, 2) == p

    def index(self, t):
        return max(0, bisect.bisect_right(self.times, t) - 1)

    def data(self, i):
        p, n = self.pos[i]
        self.file.seek(p)
        return self.file.read(n)


def join_windows(plan,paths):
    """Map overlapping handles once, keeping the filmed gesture and reply on their frames."""
    events={e["begin"]:e for scene in plan["scenes"] for e in scene["events"]}
    joins=[]
    for left,right in zip(plan["clips"],plan["clips"][1:]):
        a,cut,s,end=left[:4]
        start,b,lo,hi=right[:4]
        prev,nxt=events.get(a),events.get(start)
        if (not prev or not nxt or cut!=start or not s<lo<end<hi
                or prev["id"]>=nxt["id"] or prev["stop"]!=cut or nxt["stop"]!=b):
            continue
        turn=paths.get(str(prev["id"]),{}).get("turn")
        if not isinstance(turn,(int,float)) or not math.isfinite(turn):
            continue
        first=math.ceil(max(turn,30*prev["time"]))
        last=math.floor(30*nxt["time"])
        if not a<=first<cut<=last<b:
            continue
        t0=s+(end-s)*(first-a)/(cut-a)
        t1=lo+(hi-lo)*(last-start)/(b-start)
        if t0>=t1:
            continue
        joins.append(dict(cut=cut,first=first,last=last,source=[t0,t1],
                          events=[prev["id"],nxt["id"]]))
    plan["sourceJoins"]=joins
    return joins


def at(plan, i):
    for seam in plan.get("sourceJoins",()):
        a,b=seam["first"],seam["last"]
        if a<i<b:
            s,e=seam["source"]
            return s+(e-s)*(i-a)/(b-a)
    for clip in plan["clips"]:
        a, b, s, e = clip[:4]
        if a <= i < b:
            return s + (e - s) * (i - a) / (b - a)
    return plan["clips"][0][2] if i < plan["clips"][0][0] else plan["clips"][-1][3]


def setup(v, f, plan, js):
    if plan.get("actorTracks"):
        from plates import embed_assets

        plan = dict(
            plan, textures=embed_assets(plan, f / plan["layerFolder"] / "layers")
        )
    doc = f / "program.html"
    body = (
        "const plan="
        + J(plan)
        + ";\n"
        + (HERE / "stage.js").read_text("utf8")
        + "\n"
        + js
    )
    doc.write_text(
        "<!doctype html><meta charset=utf-8><script>"
        + re.sub("</script", lambda x: "<\\/script", body, flags=re.I)
        + "</script>",
        "utf8",
    )
    v.upload(doc, "/tmp/shot.html")
    v.shell("chmod 644 /tmp/shot.html")
    a = op(v, "cinema")
    if not a["ready"]:
        raise ValueError(str(a)[:650])


def samples(v, reader, plan, indices, width):
    from reading import ResultProbe
    probe = ResultProbe(plan,reader,at)
    last = -1
    for i in indices:
        src = at(plan, i)
        j = reader.index(src)
        data = "" if last == j else base64.b64encode(reader.data(j)).decode()
        scene = next((s["id"] for s in plan.get("scenes",[]) if s["start"]<=i<s["end"]), None)
        try:
            r = op(v, "expose", idx=j, data=data, width=width, i=i)["values"]
            if len(r[0]) > 3466668:
                raise ValueError("frame too large")
            raw = base64.b64decode(r[0])
            if len(raw)>2600000:
                raise ValueError("frame too large")
        except (ValueError, TimeoutError, RuntimeError) as exc:
            if scene is None or "SCENE=" in str(exc):
                raise
            raise ValueError(f"SCENE={scene} frame {i} {type(exc).__name__} {str(exc)[:400]}") from exc
        last = j
        measured = probe.measure(scene,i,raw,r[2])
        yield (
            raw,
            dict(
                i=i, time=src, media=j, used=r[1], marks=r[2], text=r[3], objects=r[4],
                **({"resultMatch":measured} if measured is not None else {})
            ),
        )


def cuts(plan):
    points = sorted(
        {0, plan["frames"]}
        | {int(a) for clip in plan["clips"] for a in clip[:2]}
        | set(range(0, plan["frames"], 90))
    )
    return list(zip(points, points[1:]))


def preview(v, reader, plan, f, name="preview"):
    n = plan["frames"]
    idx = sorted(
        set(
            [round((n - 1) * i / 27) for i in range(28)]
            + [
                max(0, min(n - 1, i + dt))
                for c in plan["clips"]
                for i in c[:2]
                for dt in [-1, 0]
            ]
        )
    )
    board = Image.new("RGB", (1200, 169 * math.ceil(len(idx) / 4)), (36, 36, 36))
    logs = []
    prev = None
    for k, (raw, r) in enumerate(samples(v, reader, plan, idx, 640)):
        a = Image.open(io.BytesIO(raw)).convert("RGB").resize((300, 169))
        board.paste(a, (k % 4 * 300, k // 4 * 169))
        r["sigma"] = round(ImageStat.Stat(a.convert("L")).stddev[0], 1)
        if prev:
            r["delta"] = round(
                sum(ImageStat.Stat(ImageChops.difference(a, prev)).mean) / 3, 2
            )
        prev = a
        logs.append(r)
    board.save(f / (name + ".jpg"), quality=94)
    save(f / (name + ".json"), logs)
    if not any(r["used"] for r in logs):
        raise ValueError("no operation used")
    return logs


def scene_key(plan, scene, program, raw, width=1920):
    """Cache exactly the scene and the cross-cut inputs its renderer reads."""
    start,end=scene["start"],scene["end"]
    joins=[j for j in plan.get("sourceJoins",[]) if j["first"]<end and j["last"]>start]
    ids={e["id"] for e in scene["events"]}
    ids.update(i for j in joins for i in j["events"])
    projections=[(e["id"],e.get("splitBySpace"),plan.get("paths",{}).get(str(e["id"])),
                  plan.get("details",{}).get(str(e["id"])),e["id"] in plan.get("sync",[]))
                 for s in plan["scenes"] for e in s["events"] if e["id"] in ids]
    actors=[tr for tr in plan.get("actorTracks",[]) if tr["end"]>=start and tr["start"]<end]
    clips=[clip for clip in plan["clips"] if clip[1]>start and clip[0]<end]
    treatments=plan.get("treatments") or []
    idx=scene["id"]
    engines={file:sha(HERE/file) for file in ("stage.js","motionkit.js","typeset.js",
             "handover.js","surface.js","follow.js","framing.py","picture.py","composition.py",
             "choreography.py","projector.py","reading.py")}
    shared={k:plan.get(k) for k in ("brand","bpm","frames","cues","titleReview","seed","fonts")}
    return digest([program,raw,width,30,engines,scene,shared,clips,actors,joins,projections,
                   plan.get("typeMap",{}).get(str(idx)),treatments[max(0,idx-1):idx+1]])


def cached_range(movie,trace,lo,hi,width,identity=None):
    if not movie.is_file() or not trace.is_file():
        return False
    try:
        data=load(trace)
        frames=data["frames"]
        return (data.get("renderer")==identity and data["width"]==width and len(frames)==hi-lo
                and all(row["i"]==i for i,row in enumerate(frames,lo))
                and data["logHash"]==digest(frames) and data["sha"]==sha(movie))
    except (ValueError,KeyError,TypeError,OSError):
        return False


def encode_range(v, reader, f, plan, lo, hi, key, width=1920):
    d = f / "cache"
    d.mkdir(exist_ok=True)
    mp4 = d / (key + ".mp4")
    trace = d / (key + ".json")
    if not getattr(v,"render_identity",None):
        v.render_identity=op(v,"renderIdentity")
    identity=v.render_identity
    if cached_range(mp4,trace,lo,hi,width,identity):
        return mp4
    part = mp4.with_suffix(".tmp.mp4")
    cmd = [
        FF,
        "-loglevel",
        "error",
        "-y",
        "-f",
        "image2pipe",
        "-framerate",
        "30",
        "-vcodec",
        "mjpeg",
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-threads",
        "4",
        "-preset",
        "veryfast",
        "-crf",
        "15",
        "-video_track_timescale",
        "90000",
        str(part),
    ]
    proc = sp.Popen(cmd, stdin=sp.PIPE)
    records = []
    try:
        for raw, r in samples(v, reader, plan, range(lo, hi), width):
            proc.stdin.write(raw)
            records.append(r)
    finally:
        proc.stdin.close()
        ret = proc.wait()
    if ret or len(records) != hi - lo:
        raise ValueError("encode")
    part.replace(mp4)
    save(trace, dict(sha=sha(mp4), width=width, renderer=identity, logHash=digest(records), frames=records))
    return mp4


def mux(f, files, audio, target, duration, offset=0, *, disclosure=""):
    lst = f / "concat.txt"
    lst.write_text("".join("file 'cache/" + p.name + "'\n" for p in files), "utf8")
    sp.run(
        [
            FF,
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "1",
            "-i",
            str(lst),
            "-ss",
            str(offset),
            "-i",
            str(audio),
            "-t",
            str(duration),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            *(["-metadata","comment="+disclosure] if disclosure else []),
            "-movflags",
            "+faststart",
            str(target),
        ],
        check=True,
    )


def project(f, plan, program, mode="final", source="first", subset=None, tag="feature"):
    reader = Reader(f / source)
    files = []
    try:
        with vm(1380) as v:
            setup(v, f, plan, program)
            if mode == "preview":
                return preview(v, reader, plan, f, tag)
            if mode == "internal":
                subset = [(0, min(plan["frames"], 270))]
            segments = subset or cuts(plan)
            for lo, hi in segments:
                key = digest(
                    [
                        sha(HERE / "stage.js"),
                        plan,
                        program,
                        lo,
                        hi,
                        sha(f / source / "video.bin"),
                        1920,
                        30,
                    ]
                )
                files.append(encode_range(v, reader, f, plan, lo, hi, key))
            save(
                f / (tag + "-parts.json"),
                [
                    dict(file=p.name, sha=sha(p), start=a, end=b, source=source)
                    for p, (a, b) in zip(files, segments)
                ],
            )
            mux(
                f,
                files,
                f / (plan.get("track", "master") + plan["score"] + ".wav"),
                f / (tag + ".mp4"),
                (segments[-1][1] - segments[0][0]) / 30,
                segments[0][0] / 30,
            )
    finally:
        reader.file.close()
