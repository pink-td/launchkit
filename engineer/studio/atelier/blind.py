"""Register a hold-out batch before any generation. Never import this list in production."""

from build import *
import sys

SEEDS = [
    ("应用面板", "Lissy93/dashy"),
    ("搜索", "benbusby/whoogle-search"),
    ("日志管理", "amir20/dozzle"),
    ("开发工具", "CorentinTh/it-tools"),
    ("知识库", "jackyzha0/quartz"),
]


def freeze():
    f = ROOT / "_blind"
    f.mkdir(exist_ok=True)
    prev = {r[1].lower() for name in ["cohort", "probe"] for r in listing(name)}

    def one(pair):
        group, repo = pair
        row = dict(
            group=group,
            repo=repo,
            prompt="",
            known=repo.lower() in prev,
            sha=None,
            attempts=[],
        )
        try:
            a = httpx.get(
                "https://api.github.com/repos/" + repo + "/commits/HEAD",
                headers={"Accept": "application/vnd.github.sha"},
                trust_env=False,
                timeout=20,
            )
            a.raise_for_status()
            ref = (
                a.text.strip()
                if re.fullmatch("[a-f0-9]{40}", a.text.strip())
                else a.json()["sha"]
            )
            assert re.fullmatch("[a-f0-9]{40}", ref)
            row["sha"] = ref
        except Exception as ex:
            row["error"] = str(ex)[:180]
        return row

    if not (f / "pins.json").exists():
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            save(f / "pins.json", list(pool.map(one, SEEDS)))
    print(
        [
            (r["repo"], (r["sha"] or "")[:8], r["known"], r.get("error", "")[:52])
            for r in load(f / "pins.json")
        ]
    )


if __name__ == "__main__":
    freeze()


def survey():
    from hub import Team, J, asyncio

    f = ROOT / "_blind"

    async def assess(r):
        repo = r["repo"]
        path = f / repo.replace("/", "--")
        path.mkdir(exist_ok=True)
        try:
            if not r["sha"] or r["known"]:
                raise ValueError("not eligible")
            p = await asyncio.to_thread(get, ("holdout", repo, r["sha"]))
            if not (p / "source.zip").exists():
                raise RuntimeError(str(load(p / "info.json")["errors"])[:170])
            t = Team("https://github.com/" + repo, path, p / "source.zip")
            try:
                a = await t.ask(
                    "builder",
                    "无产品提示。阅读项目入口、README和依赖，规划值得拍摄的核心主张、原生操作和证据链。只预检，不执行。列出首选运行路线和失败转向。只输出 JSON 包含 runtime、action、blocker、fallback、files。"
                    + J(sorted(t.files, key=len)[:90]),
                    turns=4,
                )
                row = dict(
                    **r, stage="preflight", strategy=a, source=load(p / "info.json")
                )
            finally:
                t.db.close()
                t.z.close()
                await t.client.aclose()
        except Exception as ex:
            row = dict(**r, stage="failed", reason=str(ex)[:250])
        save(path / "survey.json", row)
        return row

    async def run():
        rows = await asyncio.gather(*(assess(r) for r in load(f / "pins.json")))
        save(f / "survey.json", rows)
        print([(q["repo"], q["stage"]) for q in rows])

    asyncio.run(run())


if __name__ == "__main__" and "--survey" in sys.argv:
    survey()
