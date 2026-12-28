"""Make an offline listening comparison from already rendered picture and original composition data."""

from pathlib import Path
import json, subprocess, sys, shutil, os
from score import session, check_score
from source import sha, load, save
from projector import FF
from audit import read_metrics
from rhythm import profile


def compare(path):
    report = load(path / "diagnostic.json")
    plan = report["plan"]
    source = path / report["technical"]["full"]
    if (
        source.parent.resolve() != path.resolve()
        or sha(source) != report["technical"]["sha"]
    ):
        raise ValueError("stale input movie")
    out = path / "listening"
    out.mkdir(exist_ok=True)
    evidence = {}
    for tag in "AB":
        data = load(path / ("composition" + tag + ".json"))
        check_score(data, len(plan["scenes"]))
        info = session(out, plan, data, tag)
        master = out / ("master" + tag + ".wav")
        target = out / ("listen-" + tag + ".mp4")
        subprocess.run(
            [
                FF,
                "-nostdin",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source),
                "-i",
                str(master),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "256k",
                "-t",
                str(plan["frames"] / 30),
                "-movflags",
                "+faststart",
                str(target),
            ],
            check=True,
        )
        stats = read_metrics(target)
        if (
            stats["frames"] != plan["frames"]
            or not -22 < float(stats["lufs"]) < -10
            or float(stats["truePeak"]) >= 0
        ):
            raise ValueError("timing or gain")
        evidence[tag] = dict(
            audio=info,
            file=target.name,
            source=sha(source),
            version=sha(target),
            media=stats,
            profile=profile(target),
            humanReview="pending",
        )
        print(tag, stats, flush=True)
    save(out / "comparison.json", evidence)


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
