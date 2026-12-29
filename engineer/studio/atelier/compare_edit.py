"""Same-input comparison with independent new commissions. Does not publish or reset budgets."""

import argparse, os, asyncio, sqlite3, shutil, json
from pathlib import Path
from premiere import Crew, register, valid_take, output, shots, plan_for
from hub import digest


def same_input(current, archived):
    # The historical download log is not source identity. Ignore that field only.
    required = {"repo", "ref", "bytes", "hash"}
    if not all(isinstance(row, dict) and required.issubset(row) for row in (current,archived)):
        return False
    def identity(row):
        return {k:v for k,v in row.items() if k != "errors"}
    return identity(current) == identity(archived)


def start_trial(t, source):
    # No executable project code is loaded on the host. Reuse immutable records and sandbox programs.
    keys = [
        "repository",
        "request",
        "understanding",
        "position",
        "take",
        "assets",
        "inspection",
        "design",
        "soundBrief",
        "plates",
        "cut",
        "typeMap",
        "artDirection",
        "story",
    ]
    base = sqlite3.connect(
        (source / "ledger.db").resolve().as_uri() + "?mode=ro", uri=True
    )
    items = {
        k: (h, json.loads(v))
        for k, h, v in base.execute(
            "select h.scope,h.hash,v.content from heads h join versions v on v.hash=h.hash where h.state='current'"
        )
    }
    base.close()
    if (
        not same_input(t.snapshot("repository"),items["repository"][1])
        or t.brief != items["request"][1]
    ):
        raise ValueError("different source or user brief")
    pin = t.snapshot("comparison")
    if pin:
        if pin["cut"] != items["cut"][0]:
            raise ValueError("scope changed")
        return
    take = items["take"][1]
    if (
        not take.get("folder")
        or Path(take["folder"]).name != take["folder"]
        or not take["folder"].startswith("raw-")
    ):
        raise ValueError("missing take")
    to = t.path / take["folder"]
    if not to.exists():
        shutil.copytree(source / take["folder"], to)
    if not valid_take(t, take):
        raise ValueError("raw hash changed")
    for scene in items["cut"][1]["scenes"]:
        k = "scene." + str(scene["id"])
        h = items[k][1]["hash"]
        if (
            not isinstance(h, str)
            or len(h) != 64
            or not all(j in "0123456789abcdef" for j in h)
        ):
            raise ValueError("script digest")
        js = source / (h + ".js")
        if digest(js.read_text("utf8")) != h:
            raise ValueError("modified program")
        shutil.copyfile(js, t.path / js.name)
        keys.append(k)
    for key in keys:
        if key not in ("request", "repository"):
            t.ledger.put(key, items[key][1])
    t.ledger.put("comparison", {k: items[k][0] for k in keys})


async def settle(*tasks):
    for r in await asyncio.gather(*tasks, return_exceptions=True):
        if isinstance(r, BaseException):
            raise r


async def run(args):
    t = Crew(args.repo)
    try:
        if t.path.resolve() == args.source.resolve():
            raise ValueError("separate output required")
        if not t.snapshot("comparison") and t.ledger.head("take"):
            raise ValueError("use a new comparison directory")
        start_trial(t, args.source)
        if args.offline_score:
            if not t.snapshot("concert") or not t.snapshot("scorePolicy"):
                raise ValueError("no frozen meeting")
        else:
            from score import register_audio

            register_audio(t)
            await t.execute("coverageMap")
            await settle(
                *(
                    t.execute("offer." + k, "director")
                    for k in ("motion", "builder", "music")
                )
            )
            await t.execute("concert")
        if args.stage == "concert":
            return
        if not args.offline_score:
            await t.execute("blocking", "music")
        if args.stage == "blocking":
            return
        if args.offline_score:
            from source import load, sha

            if not os.getenv("LK_OFFLINE") == "1":
                raise ValueError("requires offline mode")
            evidence = load(t.path / "listening" / "comparison.json")
            for tag in "AB":
                rec = evidence[tag]["audio"]
                track = t.path / "listening" / ("master" + tag + ".wav")
                if sha(track) != rec["hash"]:
                    raise ValueError("track mismatch")
                shutil.copyfile(track, t.path / track.name)
                t.ledger.put(
                    "mix" + tag, rec, ["cut", "soundBrief", "scorePolicy", "concert"]
                )
            t.ledger.put(
                "soundLock",
                dict(
                    choose=args.offline_score,
                    reason="comparison with existing composition, no release approval",
                ),
                ["mixA", "mixB"],
            )
        else:
            await settle(*(t.execute("mix" + k, "director") for k in "AB"))
            await t.execute("soundLock")
        if args.stage == "sound":
            return
        if args.motion_proposal:
            proposal = t.snapshot("offer.motion")
            if not proposal:
                raise ValueError("motion proposal missing")
            t.ledger.put(
                "viewChoice",
                dict(choice="proposal", shots=proposal["shots"]),
                ["concert"],
            )
        else:
            t.ledger.put("viewChoice", dict(choice="director"), ["concert"])
        from build import HERE
        from source import sha

        t.ledger.put(
            "renderer",
            dict(core=sha(HERE / "stage.js"), kit=sha(HERE / "motionkit.js")),
        )
        ids = shots(t)
        await t.execute("assembly", "review")
        print(t.snapshot("assembly")["file"])
        if args.stage == "export":
            print(output(t, diagnostic=True)["full"])
    finally:
        await t.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--motion-proposal", action="store_true")
    p.add_argument("--offline-score", choices=["A", "B"])
    p.add_argument("repo")
    p.add_argument("source", type=Path)
    p.add_argument("stage", choices=["concert", "blocking", "sound", "preview", "export"])
    asyncio.run(run(p.parse_args()))
