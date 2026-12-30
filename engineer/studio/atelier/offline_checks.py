"""No model calls. Summarize measured clips and optional replays of archived B fixtures."""

import json, sys, hashlib, sqlite3, argparse, subprocess
from pathlib import Path


def load_json(p):
    return json.loads(p.read_text("utf8"))


def base(root):
    from record import FF

    result = []
    for item in load_json(root / "_baseline" / "baseline.json")["refs"]:
        p = root / "_baseline" / item["name"]
        row = dict(
            file=p.name,
            planned=item["planned"],
            limit=item["limit"],
            unmatched=item["unmatched"],
        )
        if p.is_file():
            with p.open("rb") as stream:
                row["same"] = (
                    hashlib.file_digest(stream, "sha256").hexdigest() == item["digest"]
                )
            line = subprocess.check_output(
                [
                    FF,
                    "-nostdin",
                    "-loglevel",
                    "error",
                    "-i",
                    str(p),
                    "-map",
                    "0:v:0",
                    "-c",
                    "copy",
                    "-progress",
                    "pipe:1",
                    "-f",
                    "null",
                    "-",
                ],
                text=True,
            )
            frames = int(
                [x.split("=")[1] for x in line.splitlines() if x.startswith("frame=")][
                    -1
                ]
            )
            row.update(
                frames=frames,
                expected=round(30 * row["planned"]),
                missing=round(30 * row["planned"]) - frames,
            )
        else:
            row["missingFile"] = True
        result.append(row)
    return result


def paired(root, out):
    import shutil
    from record import replay, save
    from proof import verify

    outcomes = []
    for folder in sorted(root.iterdir()):
        if not (folder / "challenge.json").exists():
            continue
        target = out / folder.name
        target.mkdir(parents=True, exist_ok=False)
        for file in ["service.py", "take.json", "app.tgz", "projection.json"]:
            if (folder / file).is_file():
                shutil.copyfile(folder / file, target / file)
        try:
            recipe = load_json(target / "take.json")
            replay(target, recipe, "repeat")
            proof = verify(target / "repeat", recipe)
            result = dict(
                fixture=folder.name,
                checks=proof["checks"],
                passed=all(proof["checks"].values()),
            )
        except (
            ValueError,
            KeyError,
            OSError,
            StopIteration,
            IndexError,
            RuntimeError,
        ) as exc:
            result = dict(
                fixture=folder.name,
                passed=False,
                error=type(exc).__name__ + str(exc)[:120],
            )
        outcomes.append(result)
        save(target / "controls.json", result)
        print(result, flush=True)
    return outcomes


def measurement(folder):
    from contextlib import ExitStack, closing
    from costs import report, reconcile
    with ExitStack() as stack:
        def reader(name):
            path=(folder/name).resolve()
            conn=stack.enter_context(closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)))
            conn.row_factory=sqlite3.Row
            conn.execute("begin")
            return conn
        db=reader("ledger.db")
        events=reader("events.db") if (folder/"events.db").is_file() else None
        return dict(
            run=folder.name,
            requests=report(db),
            accounting=reconcile(db,events),
            total=db.execute("select sum(total) from requests").fetchone()[0],
            status=[dict(x) for x in db.execute(
                "select dst,state,count(*) n from jobs group by dst,state")],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=["baseline", "replay", "measure"])
    p.add_argument("root", type=Path)
    p.add_argument("--out", type=Path)
    opts = p.parse_args()
    if opts.kind == "replay" and (
        not opts.out or opts.out.resolve().is_relative_to(opts.root.resolve())
    ):
        p.error("provide a separate replay directory")
    print(
        json.dumps(
            base(opts.root)
            if opts.kind == "baseline"
            else paired(opts.root, opts.out)
            if opts.kind == "replay"
            else measurement(opts.root),
            ensure_ascii=False,
        )
    )
