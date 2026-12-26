"""Replay adverse variants of actual request/response/view logs. No UI fabrication."""

from proof import *
import tempfile, shutil, copy


def challenge(f):
    k = f / "master"
    a = load(k / "evidence.json")
    p = load(k / "proof.json")["identity"]
    plan = load(f / "take.json")

    def unchanged(e):
        e["views"][-1] = e["views"][plan["focus"] - 1]

    def stale(e):
        e["requests"] = [
            r
            for r in e["requests"]
            if not (
                r["method"] == "GET" and r["path"] == p["read"] and r["ts"] > p["stamp"]
            )
        ]

    def duplicate(e):
        w = next(r for r in e["requests"] if r["ts"] == p["stamp"])
        e["requests"].append(w)

    def control(e):
        for r in e["requests"]:
            if r["method"] == "GET" and r["ts"] > p["stamp"]:
                for row in objects(r["result"]):
                    if row.get(p["key"]) != None and row.get(p["key"]) != p["id"]:
                        row["_test_unwanted_write"] = True

    def wrong(e):
        for r in e["requests"]:
            if r["ts"] == p["stamp"]:
                for row in objects(r["body"]):
                    if p["key"] in row:
                        row[p["key"]] = "invalid"

    def cancel(e):
        e["views"][plan["cancelStep"]] = e["views"][-1]

    out = {}
    with tempfile.TemporaryDirectory() as d:
        dest = Path(d)
        for name in ["time.json", "operation.mp4"]:
            shutil.copyfile(k / name, dest / name)
        for test in (unchanged, stale, duplicate, control, wrong, cancel):
            fake = copy.deepcopy(a)
            test(fake)
            save(dest / "evidence.json", fake)
            try:
                out[test.__name__] = not all(verify(dest, plan)["checks"].values())
            except ValueError:
                out[test.__name__] = True
    save(f / "challenge.json", out)
    print(f.parent.name, f.name, out)
    return all(out.values())


if __name__ == "__main__":
    scores = [
        challenge(p.parent.parent)
        for p in ROOT.glob("**/master/proof.json")
        if p.parent.parent.parent in (ROOT, ROOT / "_qualification")
    ]
    assert scores and all(scores), scores
