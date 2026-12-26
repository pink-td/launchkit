"""Recompute earlier exports and retain the two URL-only sample pins."""

from hub import *
import platform, subprocess as sp, shutil


def freeze(ioe):
    base = ROOT.parent / "films" / "council"
    d = ROOT / "_baseline"
    d.mkdir(exist_ok=True)
    out = []
    for obj in load(base / "screening" / "audit.json"):
        f = base / obj["repo"].replace("/", "--")
        db = sqlite3.connect(f.as_uri() + "/events.db?mode=ro", uri=True)
        blocked = [
            (x, y, json.loads(b))
            for x, y, b in db.execute(
                "select sender,target,body from events where kind='limit'"
            )
        ]
        done = set(db.execute("select src,dst,goal from work"))
        db.close()
        p = base / "screening" / obj["name"]
        q = d / p.name
        if not q.exists():
            shutil.copyfile(p, q)
        a = load(f / "timeline.json")
        out.append(
            dict(
                name=p.name,
                digest=sha(q),
                planned=a["seconds"],
                actual=obj["frames"] / 30,
                removed=sum(b - a for a, b in obj["removedRanges"]) / 30,
                limit=len(blocked),
                unmatched=len(set(blocked) - done),
                timeline=a,
            )
        )
    target = d / "reference.mp4"
    if not target.exists():
        shutil.copyfile(ioe, target)
    guide = [
        "第一次看完，产品是给谁用的，解决什么问题？",
        "你看到了什么具体变化？",
        "第几秒愿意继续看或想划走？",
        "静音、只听声音、完整观看，哪一处节奏或画面不对？",
        "将随机编号的两版排序并说明原因。",
    ]
    manifest = dict(
        machine=platform.platform(),
        python=platform.python_version(),
        model=settings()[2],
        git=sp.check_output(["git", "-C", str(DATA.parent), "rev-parse", "HEAD"])
        .decode()
        .strip(),
        refs=out,
        ioe=sha(target),
        questions=guide,
        sources=[load(p) for p in ROOT.glob("*--*/source.json")],
    )
    save(d / "baseline.json", manifest)
    print(
        [
            (x["name"], x["planned"], round(x["actual"], 2), x["limit"], x["unmatched"])
            for x in out
        ]
    )


if __name__ == "__main__":
    freeze(Path(sys.argv[1]))
