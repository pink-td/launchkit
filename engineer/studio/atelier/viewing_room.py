"""Offline inspection page. Never register a blocked historical version as a published film."""

from pathlib import Path
import sqlite3, html, os, json, sys
from source import sha, load, save
from audit import read_metrics


def gallery(root, items):
    rows = []
    cards = []
    for project, note in items:
        d = project / "review-print"
        q = load(d / "review.json")
        assert q["movie"] == sha(d / "review.mp4")
        metrics = read_metrics(d / "review.mp4")
        assert (
            metrics["frames"] == q["stats"]["frames"]
            and metrics["fullHD"]
            and metrics["fps30"]
        )
        video = d / "operation.mp4"
        src = project / q["source"]
        assert sha(video) == sha(src / "operation.mp4")
        with sqlite3.connect(
            (project / "ledger.db").as_uri() + "?mode=ro", uri=True
        ) as db:

            def latest(k):
                return json.loads(
                    db.execute(
                        "select content from versions where scope=? order by ts desc limit 1",
                        (k,),
                    ).fetchone()[0]
                )

            new = latest("take")["folder"]
            repo = latest("repository")["repo"]
            request = latest("request")
            assert not request
            take = next(
                v
                for v in (
                    json.loads(c)
                    for (c,) in db.execute(
                        "select content from versions where scope='take'"
                    )
                )
                if v.get("folder") == q["source"]
            )
        with sqlite3.connect(
            (project / "events.db").as_uri() + "?mode=ro", uri=True
        ) as db:
            count, tokens = db.execute(
                "select count(*),sum(json_extract(body,'$[1]')) from events where kind='usage'"
            ).fetchone()

        def link(x):
            return html.escape(x.relative_to(root).as_posix(), quote=True)

        title = html.escape(repo.split("/")[-1])
        old = new != q["source"]
        label = "早期剪辑 · 补拍版未完成" if old else "审片稿"
        raw = load(src / "measure.json")
        detail = dict(
            repo=repo,
            archived=old,
            review=q["movie"],
            source=q["source"],
            route=take["route"],
            originalSeconds=raw["seconds"],
            frames=metrics["frames"],
            seconds=metrics["frames"] / 30,
            flat=metrics["flat"],
            lufs=metrics["lufs"],
            truePeak=metrics["truePeak"],
            blankPrompt=True,
            registeredCalls=count,
            registeredTokens=tokens,
            release=False,
        )
        rows.append(detail)
        options = [(d / "review.mp4", "播放审片稿"), (video, "连续实录")]
        if old:
            options.append((project / new / "operation.mp4", "查看后续补拍"))
        if (d / "dry.mp4").is_file():
            options.append((d / "dry.mp4", "对比混音前"))
        buttons = "".join(
            f'<button data-src="{link(x)}">{text}</button>' for x, text in options
        )
        cards.append(f"""<article><header><div><a href="https://github.com/{html.escape(repo)}">{title} ↗</a><small>{label}</small></div><b>{detail["seconds"]:g} s</b></header>
        <video playsinline controls preload="metadata" src="{link(d / "review.mp4")}#t=0.55"></video>
        <nav>{buttons}</nav><p>{html.escape(note)}</p><footer>1080p · 30 fps　原始录制 {raw["seconds"]:.1f} s　 {metrics["lufs"]} LUFS</footer></article>""")
    page = (
        """<!doctype html><html lang=zh-CN><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>LaunchKit · 审片室</title>
<style>*{box-sizing:border-box}body{font:15px/1.6 system-ui,'Microsoft YaHei';background:#0d0e11;color:#eef1f8;margin:0 auto;padding:42px 4vw 60px;max-width:1660px}h1{font-size:clamp(28px,4vw,55px);font-weight:650;margin:6px 0;letter-spacing:-1.5px}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(520px,100%),1fr));gap:26px}article{background:#191b20;border:1px solid #32343d;border-radius:18px;padding:20px}header,header div,nav{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header{justify-content:space-between}a{color:white;font-size:23px;text-decoration:none;font-weight:600}video{display:block;width:100%;margin:18px auto;border-radius:9px;background:black;aspect-ratio:16/9}small,b{font-size:12px;font-weight:500;color:#a9c5ff}p,footer{color:#b6bbc8}footer{font-size:13px}button{cursor:pointer;color:white;border-radius:26px;background:#2e3139;border:0;padding:9px 14px}button:hover,button.active{background:#b6ceff;color:#151920}body>p{margin:8px 0 36px}</style>
<small>LAUNCHKIT　 /　 LOCAL REVIEW</small><h1>看成片，也看它拍到了什么。</h1><p>四个仓库均未填写用户提示词。实拍包含原应用页面、官方示例及组件挂载。下列版本供对照审片，尚未通过商业发布验收。</p><section>"""
        + "".join(cards)
        + """</section><script>
for(const a of document.querySelectorAll('article')){
const v=a.querySelector('video'),buttons=a.querySelectorAll('button');buttons[0].className='active';
v.onplay=()=>{for(const other of document.querySelectorAll('video'))if(v!==other)other.pause()};
for(const b of buttons)b.onclick=()=>{const t=v.currentTime;const match=b.textContent.includes('混音')||a.querySelector('.active').textContent.includes('混音');buttons.forEach(k=>k.classList.toggle('active',k===b));v.src=b.dataset.src;v.currentTime=match?t:0;v.play()}}
</script></html>"""
    )
    (root / "screening.html").write_text(page, "utf8")
    save(root / "screening.json", rows)
    print([(r["repo"], r["seconds"], r["route"]["path"]) for r in rows])
    print(
        "logged",
        sum(r["registeredCalls"] for r in rows),
        sum(r["registeredTokens"] for r in rows),
    )


if __name__ == "__main__":
    root = Path(os.environ["LK_FILMS"])
    pairs = zip(sys.argv[1::2], sys.argv[2::2])
    gallery(root, [(Path(d), note) for d, note in pairs])
