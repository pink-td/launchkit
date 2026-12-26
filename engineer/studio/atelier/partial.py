"""Conform a real pickup, recompose only the selected range and compare the handles."""

from revision import *


def splice(f):
    a = load(f / "campaign-lock.json")
    js = (f / "picture.js").read_text("utf8")
    old = load(f / "spot-parts.json")
    j = a["clips"][1][0]
    k = a["clips"][-1][0]
    times = [
        x["time"]
        for x in load(f / "retake/time.json")["events"]
        if "input" in x and x["input"]["op"] not in ["wait", "reload"]
    ]
    hits = times[-len(a["events"]) :]
    timeline = [max(0, hits[0] - 0.62)] + hits + [hits[-1] + 0.48]
    z = dict(
        a,
        clips=[a["clips"][0]]
        + [
            [s[0], s[1], x, y]
            for s, x, y in zip(a["clips"][1:-1], timeline, timeline[1:])
        ]
        + [a["clips"][-1]],
    )
    assert len(z["clips"]) == len(a["clips"])
    interval = [
        (r["start"], r["end"]) for r in old if r["start"] >= j and r["end"] <= k
    ]
    project(f, z, js, "pickup", "retake", interval, "repair")
    parts = load(f / "repair-parts.json")
    mapping = {r["start"]: r for r in parts}
    new = [mapping.get(r["start"], r) for r in old]
    save(f / "recut-parts.json", new)
    assert all(sha(f / "cache" / r["file"]) == r["sha"] for r in new)
    lo = max(0, j - 31)
    hi = min(k + 40, a["frames"])
    for name, entries in [("original", old), ("revised", new)]:
        mux(
            f,
            [f / "cache" / r["file"] for r in entries],
            f / ("master" + a["score"] + ".wav"),
            f / (name + ".mp4"),
            a["frames"] / 30,
        )
        sp.run(
            [
                FF,
                "-y",
                "-loglevel",
                "error",
                "-ss",
                str(lo / 30),
                "-i",
                str(f / (name + ".mp4")),
                "-t",
                str((hi - lo) / 30),
                "-c:v",
                "libx264",
                "-threads",
                "3",
                "-crf",
                "16",
                "-c:a",
                "aac",
                str(f / (name + "-excerpt.mp4")),
            ],
            check=True,
        )
    keep = [i for i, (x, y) in enumerate(zip(old, new)) if x["sha"] == y["sha"]]
    save(
        f / "repair-report.json",
        dict(
            issue=load(f / "retake-decision.json"),
            prior=sha(f / "master/operation.mp4"),
            after=sha(f / "retake/operation.mp4"),
            interval=[j, k],
            retained=keep,
            total=len(old),
            seconds=(hi - lo) / 30,
        ),
    )
    print(f.name, len(keep), len(old), hi - lo)


if __name__ == "__main__":
    splice(area(sys.argv[1]))
