"""Technical evidence. Deliberately independent of creative and audience approval."""

from projector import *
import numpy as np
import re
from tempfile import TemporaryDirectory


def frame_clock(report, count):
    entries = re.findall(r"^frame:(\d+)\s+pts:\s*-?\d+\s+pts_time:\s*([-+0-9.eE]+)\s*$",
                         report, flags=re.MULTILINE)
    return count > 0 and len(entries)==count and all(
        int(index)==i and abs(float(t)-i/30)<.001 for i,(index,t) in enumerate(entries))


def read_metrics(path):
    cmd = [
        FF,
        "-nostdin",
        "-hide_banner", "-nostats", "-xerror",
        "-i",
        str(Path(path).resolve()),
        "-fps_mode",
        "passthrough",
        "-vf",
        "scale=96:54,format=gray,metadata=mode=add:key=lkclock:value=1,"
        "metadata=mode=print:key=lkclock:file=clock.txt",
        "-an",
        "-f",
        "rawvideo",
        "pipe:1",
        "-map",
        "0:a:0",
        "-af",
        "loudnorm=I=-16:TP=-1:LRA=9:print_format=json",
        "-f",
        "null",
        "-",
    ]
    # Keep decoder timestamps separate from concurrent audio and muxer diagnostics.
    with TemporaryDirectory() as tmp:
        raw = sp.run(cmd, cwd=tmp, capture_output=True, check=True)
        report = (Path(tmp)/"clock.txt").read_text("ascii")
    frames = np.frombuffer(raw.stdout, np.uint8).reshape(-1, 54, 96)
    text = raw.stderr.decode(errors="replace")
    meter = json.loads(text[text.rfind("{") : text.rfind("}") + 1])
    empty = np.nonzero(frames.std((1, 2)) < 2.2)[0]
    diff = np.abs(np.diff(frames.astype(float), axis=0)).mean((1, 2))
    still = []
    start = 0
    for i in list(np.nonzero(diff > 0.48)[0]) + [len(frames) - 1]:
        if i - start >= 23:
            still.append([int(start), int(i)])
        start = i + 1
    info = text.partition("Stream mapping:")[0]
    video = next((line for line in info.splitlines() if "Video:" in line),"")
    sound = next((line for line in info.splitlines() if "Audio:" in line),"")
    return dict(
        frames=len(frames),
        black=np.flatnonzero(frames.max(axis=(1,2))<=8).tolist(),
        stereo="48000 Hz, stereo" in sound,
        clock=frame_clock(report,len(frames)),
        lufs=meter["input_i"],
        truePeak=meter["input_tp"],
        range=meter["input_lra"],
        flat=empty.tolist(),
        holds=still,
        fullHD="1920x1080" in video,
        fps30="30 fps" in video,
    )


def check_delivery(path, master, count):
    """Verify the decoded MP4 against the approved PCM, including AAC padding."""
    try:
        metrics = read_metrics(path)
    except sp.CalledProcessError as error:
        raise ValueError("video/audio decode failed") from error
    if metrics["frames"]!=count or not all(metrics[k] for k in ("clock","fullHD","fps30","stereo")):
        raise ValueError("delivery timing or stream format mismatch: "+str(metrics)[:360])
    if metrics["black"]:
        raise ValueError("black frames: "+str(metrics["black"][:10]))

    def decode(file):
        data = sp.check_output([FF,"-nostdin","-loglevel","error","-xerror","-i",str(file),
            "-map","0:a:0","-af","aresample=48000:async=1:first_pts=0",
            "-ac","2","-f","f32le","-"])
        return np.frombuffer(data,"<f4").reshape(-1,2)

    expected, played = decode(master),decode(path)
    length=count*1600
    if abs(len(expected)-length)>1 or not length-1<=len(played)<length+1024:
        raise ValueError("audio duration mismatch")
    # Per-window comparison catches a local substitution hidden by a loud passage.
    n=min(len(expected),len(played))
    worst=0.
    for i in range(0,n,12000):
        a,b=expected[i:min(n,i+12000)],played[i:min(n,i+12000)]
        rms=float(np.mean(a*a)**.5)
        diff=float(np.mean((a-b)**2)**.5)
        if not np.isfinite(diff) or diff>max(.0025,rms*.25):
            raise ValueError("soundtrack differs at %.3fs"%(i/48000))
        worst=max(worst,diff)
    return dict(metrics,audioSamples=len(played),maxWindowError=round(worst,6),master=sha(master))


def verify_take(f):
    proof = load(f / "proof.json")
    a = load(f / "time.json")
    m = load(f / "measure.json")
    if sha(f / "operation.mp4") != proof["hash"] or not all(proof["checks"].values()):
        raise ValueError("invalid evidence")
    stamps = [x[0] for x in a["frames"]]
    hits = []
    for x in a["events"]:
        if x.get("input", {}).get("op") not in (
            "click",
            "fill",
            "button",
            "reload",
            "drag",
        ):
            continue
        t = x["time"]
        active = [s for s in stamps if t <= s < t + 0.4]
        hits.append(
            dict(
                time=t,
                op=x["input"]["op"],
                samples=len(active),
                first=round(active[0] - t, 4) if active else None,
                maxGap=max(
                    [round(v - u, 4) for u, v in zip(active, active[1:])] or [0]
                ),
            )
        )
    return dict(
        info=m,
        checks=proof["checks"],
        field=proof["identity"]["field"],
        delta=proof["delta"],
        actionSampling=hits,
        inspectGaps=sum(
            x["maxGap"] > 0.1 or x["first"] == None or x["first"] > 0.1 for x in hits
        ),
    )


def certify(r):
    f = area(r)
    plan = load(f / "campaign-lock.json")
    data = [verify_take(f / k) for k in ("master", "safety")]
    media = read_metrics(f / "spot.mp4")
    l = Ledger(f)
    parts = load(f / "spot-parts.json")
    used = [
        r
        for x in parts
        for r in load(f / "cache" / Path(x["file"]).with_suffix(".json"))["frames"]
        if r["used"]
    ]
    frames = set(i["i"] for i in used)
    db = sqlite3.connect(f / "events.db")
    units = [
        tuple(x)
        for x in db.execute(
            "select sender,count(*),sum(json_extract(body,'$[1]')) from events where kind='usage' group by sender"
        )
    ]
    db.close()
    v = l.head("spot")
    good = bool(
        v
        and json.loads(
            l.db.execute("select content from versions where hash=?", (v,)).fetchone()[
                0
            ]
        )
        == sha(f / "spot.mp4")
        and media["frames"]
        == plan["frames"]
        == sum(x["end"] - x["start"] for x in parts)
        and all(round(e["time"] * 30) in frames for e in plan["events"])
        and media["fullHD"]
        and media["fps30"]
        and data[0]["delta"] == data[1]["delta"]
        and not media["flat"]
        and -19 < float(media["lufs"]) < -13
        and float(media["truePeak"]) <= -1
    )
    info = load(f / "source.json")
    report = dict(
        repo=r,
        source=info["source"],
        client=info["client"],
        prompt=info["prompt"],
        runtime="B: original client, isolated simulated service",
        proof=data,
        version=v,
        media=media,
        sha=sha(f / "spot.mp4"),
        approvedFrames=plan["frames"],
        framesWithUI=len(frames),
        sourceFramesUsed=len(set(i["media"] for i in used)),
        score=plan["score"],
        usage=units,
        intents=[
            tuple(x)
            for x in l.db.execute("select status,count(*) from intents group by status")
        ],
        verified=good,
        visualApproval=None,
        audience=[],
        notes="B证据核对与媒体检查。采样间隙待区分静止与掉帧，非审美签收。",
    )
    save(f / "audit.json", report)
    l.db.close()
    return report


if __name__ == "__main__":
    for r in sys.argv[1:]:
        x = certify(r)
        print(
            r,
            x["verified"],
            x["media"],
            x["framesWithUI"],
            x["sourceFramesUsed"],
            [a["inspectGaps"] for a in x["proof"]],
        )
