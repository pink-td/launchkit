"""Test recording timing in a disposable guest on a moving local test pattern."""

from record import *


def run():
    d = ROOT / "_calibration"
    d.mkdir(parents=True, exist_ok=True)
    html = d / "index.html"
    html.write_text(
        """<!doctype html><body style="background:#182340"><div id="p" style="position:absolute;left:10px;top:150px;width:200px;height:200px;background:#ff5030">MOVE</div><script>onmousemove=e=>p.style.left=e.pageX+'px';onmouseup=e=>p.textContent='DONE';</script>""",
        "utf8",
    )
    with vm(960) as v:
        v.upload(html, "/tmp/index.html")
        v.shell("cd /tmp;python3 -m http.server 8090", 2, True)
        op(v, "init")
        op(v, "startCamera")
        op(
            v,
            "step",
            actions=[
                dict(op="drag", x=30, y=210, x2=1400, y2=210),
                dict(op="click", x=360, y=210),
            ],
        )
        print(op(v, "stopCamera"))
        for k in ("time.json", "video.bin"):
            pull(v, k, d / k)
    encode(d)
    print(load(d / "measure.json"))


if __name__ == "__main__":
    run()
