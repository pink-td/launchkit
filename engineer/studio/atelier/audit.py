"""Technical evidence. Deliberately independent of creative and audience approval."""

from projector import *
import numpy as np


def read_metrics(path):
    cmd = [
        FF,
        "-nostdin",
        "-hide_banner",
        "-i",
        str(path),
        "-fps_mode",
        "passthrough",
        "-vf",
        "scale=96:54,format=gray",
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
    raw = sp.run(cmd, capture_output=True, check=True)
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
    return dict(
        frames=len(frames),
        lufs=meter["input_i"],
        truePeak=meter["input_tp"],
        range=meter["input_lra"],
        flat=empty.tolist(),
        holds=still,
        fullHD="1920x1080" in text,
        fps30="30 fps" in text,
    )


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
