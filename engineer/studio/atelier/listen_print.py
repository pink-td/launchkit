"""Make an offline listening comparison from already rendered picture and original composition data."""

from pathlib import Path
import sys, tempfile
from score import session, check_score
from source import sha, load, save
from listening_review import export_pair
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
        evidence[tag] = info
    masters = {tag:out / ("master"+tag+".wav") for tag in "AB"}
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        pair = Path(tmp)/"matched"
        rows = export_pair(source,masters,pair,plan["frames"])
        for tag in "AB":
            (pair/tag/"listen.mp4").replace(out/("listen-"+tag+".mp4"))
    for tag in "AB":
        info = evidence[tag]
        target = out / ("listen-" + tag + ".mp4")
        stats = read_metrics(target)
        if (
            stats["frames"] != plan["frames"]
            or not -22 < float(stats["lufs"]) < -10
            or float(stats["truePeak"]) >= 0
        ):
            raise ValueError("timing or gain")
        evidence[tag] = dict(
            audio=info,
            listeningGainDb=rows[tag]["gain"],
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
