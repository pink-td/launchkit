"""Publish immutable local review bundles. Keep API keys and all rehearsal code out."""

from audit import *
from html import escape


def bundle(repo):
    f = area(repo)
    q = certify(repo)
    if not q["verified"]:
        raise ValueError("unapproved file")
    use = "master"
    target = "spot.mp4"
    if (f / "repair-report.json").exists():
        repair = load(f / "repair-report.json")
        parts = load(f / "recut-parts.json")
        pickup = verify_take(f / "retake")
        assert repair["after"] == pickup["info"]["digest"]
        assert all(sha(f / "cache" / r["file"]) == r["sha"] for r in parts)
        a = read_metrics(f / "revised.mp4")
        assert (
            not a["flat"]
            and a["frames"] == q["approvedFrames"]
            and a["fullHD"]
            and float(a["truePeak"]) <= -1
        )
        q.update(
            pickup=pickup,
            partial=repair,
            media=a,
            comparison=q["sha"],
            sha=sha(f / "revised.mp4"),
        )
        l = Ledger(f)
        q["version"] = l.put("recut", q["sha"], ["spot", "retake"])
        l.db.close()
        target = "revised.mp4"
        use = "retake"
    out = ROOT / "review" / f.name / q["sha"][:14]
    out.mkdir(parents=True, exist_ok=True)

    def register(p, name):
        dst = out / name
        if not dst.exists():
            part = dst.with_suffix(".part")
            shutil.copyfile(p, part)
            part.replace(dst)
        assert sha(p) == sha(dst)

    register(f / target, "spot.mp4")
    for k in ["master", "safety", *(["retake"] if use == "retake" else [])]:
        for name in ["operation.mp4", "measure.json", "proof.json"]:
            register(f / k / name, k + "-" + name)
    for name in ["masterA.wav", "masterB.wav", "foley.wav", "selection.jpg"]:
        register(f / name, name)
    if use == "retake":
        for name in ["original-excerpt.mp4", "revised-excerpt.mp4"]:
            register(f / name, name)
    control = ROOT / "_qualification" / f.name
    if (control / "safety/proof.json").exists():
        q["independent"] = [verify_take(control / k) for k in ("master", "safety")]
        for k in ("master", "safety"):
            register(control / k / "operation.mp4", "control-" + k + ".mp4")
            register(control / k / "proof.json", "control-" + k + ".json")
    q["mainCapture"] = use + "-operation.mp4"
    save(out / "report.json", q)
    save(
        f / "review-pointer.json",
        dict(
            code=q["sha"][:14],
            hash=q["sha"],
            version=q["version"],
            source=use,
            target=target,
        ),
    )
    return out, q


def gallery(repos):
    d = ROOT / "review"
    items = []
    for r in repos:
        out, q = bundle(r)
        base = out.relative_to(d).as_posix() + "/"
        print(r, base, q["media"]["lufs"])
        choices = [
            ("spot.mp4", "成片"),
            (q["mainCapture"], "原始连续录像"),
            ("safety-operation.mp4", "独立重演"),
            ("control-master.mp4", "指定业务测试"),
            ("control-safety.mp4", "指定业务重演"),
            ("original-excerpt.mp4", "补拍前"),
            ("revised-excerpt.mp4", "补拍后"),
            ("masterA.wav", "配乐 A"),
            ("masterB.wav", "配乐 B"),
        ]
        items.append(
            dict(
                title=r,
                info="%g 秒 · 1080p · %s LUFS"
                % (q["media"]["frames"] / 30, q["media"]["lufs"]),
                items=[[base + k, n] for k, n in choices if (out / k).exists()],
                report=base + "report.json",
            )
        )
    data = J(items).replace("<", r"\u003c")
    html = """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LaunchKit · 本地试映</title><style>
 body{margin:0 auto;max-width:1100px;padding:24px 4vw 72px;background:#101113;color:#fafbf9;font:15px/1.6 "Microsoft YaHei",sans-serif}header,.row,nav{display:flex;align-items:center;gap:10px;flex-wrap:wrap}header,.row{justify-content:space-between}header{padding-bottom:17px;border-bottom:1px solid #303235}b{font:800 26px Arial;letter-spacing:-1px}span,p{color:#aab0b6}h1{font-size:clamp(21px,3vw,36px);margin:13px 0}video{aspect-ratio:16/9;display:block;width:100%;border-radius:12px;background:#000}button,a{color:#bbbfc6;background:#212227;border:0;font:inherit;font-size:14px;cursor:pointer;padding:10px 15px;border-radius:30px;text-decoration:none}button.on,a:hover{background:#e8fbdc;color:#182602}nav{margin-top:18px}audio{width:100%;margin-top:16px}p{font-size:13px}a{font-size:12px}</style>
 <header><b>LaunchKit</b><div id="list"></div></header><div class="row"><h1></h1><span id="info"></span></div><video controls playsinline preload="metadata"></video><nav></nav><audio controls hidden></audio>
 <div class="row"><p>前端来自原项目，服务和数据为本地模拟。指定业务测试与无提示创作分开记录。</p><a>查看核验记录 ↗</a></div>
 <script>const data=DATA_VALUE,$=q=>document.querySelector(q),v=$('video'),a=$('audio');
 function choose(el){for(let s of el.parentNode.children)s.className='';el.className='on'}
 function button(where,name,fn){let b=document.createElement('button');b.textContent=name;b.onclick=()=>{choose(b);fn()};$(where).append(b);return b}
 for(let p of data)button('#list',p.title.split('/').pop(),()=>{$('h1').textContent=p.title;$('#info').textContent=p.info;$('nav').replaceChildren();$('a').href=p.report;
 for(let [path,label] of p.items)button('nav',label,()=>{v.pause();a.pause();let music=path.endsWith('.wav');a.hidden=!music;(music?a:v).src=path});$('nav button').click()});
 $('#list button').click()</script></html>"""
    (d / "index.html").write_text(html.replace("DATA_VALUE", data), "utf8")


if __name__ == "__main__":
    gallery(sys.argv[1:])
