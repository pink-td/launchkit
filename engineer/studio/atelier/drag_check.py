"""Calibration fixture only. Runs the archived sorting library in an offline guest."""

from record import *


def run():
    d = ROOT / "_drag"
    d.mkdir(exist_ok=True, parents=True)
    archive = pinned("SortableJS/Sortable")
    with zipfile.ZipFile(archive) as z:
        (d / "fixture.js").write_bytes(
            z.read(
                next(
                    x
                    for x in z.namelist()
                    if x.count("/") == 1 and x.endswith("/Sortable.min.js")
                )
            )
        )
    (d / "index.html").write_text(
        """<!doctype html><style>body{background:#eee;font:42px sans-serif}section{margin:100px auto;width:700px}div{padding:12px 48px;background:white;border-bottom:2px solid #ddd;line-height:90px} .ghost{background:#95dffe}</style><section id=list><div>Alpha</div><div>Beta</div><div>Gamma</div><div>Delta</div></section><script src=fixture.js></script><script>new Sortable(list,{forceFallback:true,animation:150,ghostClass:'ghost'})</script>""",
        "utf8",
    )
    with vm(1150) as v:
        for x in ["index.html", "fixture.js"]:
            v.upload(d / x, "/tmp/" + x)
        v.shell("cd /tmp;python3 -m http.server 8090", 2, True)
        initial = op(v, "init")["state"]["text"]
        op(v, "startCamera")
        r = op(v, "step", actions=[dict(op="drag", x=552, y=142, x2=556, y2=498)])[
            "state"
        ]["text"]
        c = op(v, "step", actions=[dict(op="drag", x=532, y=151, x2=690, y2=158)])[
            "state"
        ]["text"]
        op(v, "stopCamera")
        for k in ("time.json", "video.bin"):
            pull(v, k, d / k)
    encode(d)
    a = load(d / "time.json")
    hits = []
    for ev in a["events"]:
        if "input" not in ev:
            continue
        t = ev["time"]
        pts = [s for s, n in a["frames"] if t - 0.01 <= s < t + 0.4]
        hits.append(
            dict(
                frame=round(t * 30),
                time=t,
                pts=pts,
                max_gap=max([round(b - a, 5) for a, b in zip(pts, pts[1:])] or [None]),
            )
        )
    result = dict(
        initial=initial,
        moved=r,
        same_slot=c,
        passed=r != initial and c == r and all(len(x["pts"]) >= 2 for x in hits),
        hits=hits,
        archive=sha(archive),
    )
    save(d / "test.json", result)
    print(result["passed"], [x["max_gap"] for x in hits], r)


if __name__ == "__main__":
    run()
