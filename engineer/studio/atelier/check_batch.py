"""Evaluation-side provenance only. No production role reads the evaluation register."""
import argparse
import asyncio
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from zipfile import ZipFile

from integrity import approved_media
from source import load, sha
from working_set import inspect_entries, readable

KINDS = ("first", "pickup", "control", "development", "offline")


def readonly(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


async def request_sample(folder, db):
    """Recreate the research selector from its exact assignment and frozen file menu."""
    with readonly(folder / "events.db") as events:
        row = events.execute("""select body from events where kind='request' and sender='runtime'
            and target='research' order by id limit 1""").fetchone()
    first = db.execute("""select id,model,signature from requests where role='research'
        and task='understanding' order by ts,rowid limit 1""").fetchone()
    if not row or not first:
        raise ValueError("research input unavailable")
    sample = {}

    async def compare(role, messages, cap):
        body = dict(model=first[1], thinking={"type": "disabled"}, messages=messages,
                    max_tokens=cap, temperature=.36)
        raw = json.dumps(body, ensure_ascii=False, sort_keys=True).encode()
        if role != "research" or hashlib.sha256(raw).hexdigest() != first[2]:
            raise ValueError("research request changed")
        sample.update(request=first[0], signature=first[2], messages=messages)
        return dict(content="{}")

    with ZipFile(folder / "baseline/source.zip") as z:
        team = SimpleNamespace(files=readable(z.infolist()), z=z, llm=compare)
        await inspect_entries(team, None, json.loads(row[0]))
    if not sample:
        raise ValueError("no source selector")
    return sample


def check_first(registry, folder, repo):
    first = registry.execute("""select id,path,brief,state from projects
        where repo=? collate nocase order by rowid limit 1""", (repo,)).fetchone()
    if (not first or first[0] != folder.parent.name or Path(first[1]).resolve() != folder
            or first[2] or first[3] != "review"):
        raise ValueError("not original registered job")
    if registry.execute("select 1 from feedback where project=?", (first[0],)).fetchone():
        raise ValueError("feedback requires separate classification")


def inspect(folder, kind, show=False):
    folder = folder.resolve()
    base = load(folder / "baseline/manifest.json")
    source = base["source"]
    if sha(folder / "baseline/source.zip") != source["hash"]:
        raise ValueError("archive changed")
    offline = kind == "offline"
    report = load(folder / ("diagnostic.json" if offline else "manifest.json"))
    cut = report["technical"]
    version = cut["version"]
    name = ("diagnostic-" if offline else "cut-") + version[:16] + ".mp4"
    if (cut["diagnostic"] is not offline or cut["full"] != name or not cut["verified"]
            or report["sourceCode"] != source or sha(folder / name) != cut["sha"]):
        raise ValueError("unbound export")
    if not offline:
        audit = load(folder / "audit.json")
        if not approved_media(folder, audit) or any(audit.get(k) != cut[k] for k in ("sha", "version", "full", "approval")):
            raise ValueError("stale candidate")
    entry = load(folder.parent / "worker-entry.json")
    official = (entry.get("job") == folder.parent.name and entry.get("repo") == source["repo"]
                and Path(entry.get("folder", "")).resolve() == folder
                and all(entry.get(k) and entry[k] == base["engine"].get("studio/atelier/" + k + ".py")
                        for k in ("production", "premiere")))
    with readonly(folder / "ledger.db") as db:
        db.execute("begin")
        heads = dict(db.execute("select scope,hash from heads where state='current'"))
        for key, expected in (("baseline", base), ("request", base["prompt"]), ("repository", source)):
            current = db.execute("select content from versions where hash=?", (heads[key],)).fetchone()
            if not current or json.loads(current[0]) != expected:
                raise ValueError("manifest and ledger disagree")
        if version != heads["assembly" if offline else "candidate"]:
            raise ValueError("export version changed")
        versions = db.execute("select count(*) from versions where scope='candidate'").fetchone()[0]
        sample = None
        if kind == "first":
            if not official or base["prompt"] or versions != 1 or base["model"] == "offline":
                raise ValueError("not a first automatic trial")
            with readonly(folder.parents[2] / "registry.db") as registry:
                check_first(registry, folder, source["repo"])
            sample = asyncio.run(request_sample(folder, db))
            messages = sample.pop("messages")
            if show:
                print(json.dumps(messages, ensure_ascii=False))
    return dict(kind=kind, repo=source["repo"], source=source["hash"], version=version,
                batch=folder.parent.name, media=cut["sha"], baseline=heads["baseline"],
                prompt=bool(base["prompt"]), official=official, sample=sample)


def register(db, record, parent=None, edits=None):
    kind = record["kind"]
    if kind not in KINDS or (kind in ("pickup", "offline")) != bool(parent):
        raise ValueError("invalid run lineage")
    if kind == "first" and (not record["official"] or record["prompt"] or edits or not record["sample"]):
        raise ValueError("assisted first run")
    if kind in ("control", "development", "pickup") and not (edits or "").strip():
        raise ValueError("declare intervention")
    db.executescript("""
        create table if not exists runs(
            id integer primary key, repo text collate nocase, batch text, version text, media text,
            kind text, parent integer, receipt text, unique(batch,version));
        create unique index if not exists one_first on runs(repo) where kind='first';
    """)
    with db:
        db.execute("begin immediate")
        if parent:
            old = db.execute("select receipt from runs where id=?", (parent,)).fetchone()
            before = json.loads(old[0]) if old else {}
            if any(before.get(k) != record[k] for k in ("repo", "source")):
                raise ValueError("wrong parent project or source")
            if kind == "pickup" and before["media"] == record["media"]:
                raise ValueError("pickup must not reuse the parent film")
            if kind == "offline" and before["batch"] != record["batch"]:
                raise ValueError("offline export must use original batch")
        receipt = dict(record, parent=parent, edits=edits or "")
        return db.execute("insert into runs(repo,batch,version,media,kind,parent,receipt) values(?,?,?,?,?,?,?)",
            (record["repo"], record["batch"], record["version"], record["media"], kind, parent,
             json.dumps(receipt, ensure_ascii=False))).lastrowid


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("register", type=Path)
    cli.add_argument("folder", type=Path)
    cli.add_argument("kind", choices=KINDS)
    cli.add_argument("--parent", type=int)
    cli.add_argument("--edits")
    cli.add_argument("--show-input", action="store_true")
    args = cli.parse_args()
    if args.register.resolve().is_relative_to(args.folder.resolve().parent):
        cli.error("evaluation register must stay outside the job")
    evidence = inspect(args.folder, args.kind, args.show_input)
    with closing(sqlite3.connect(args.register)) as db:
        print(register(db, evidence, args.parent, args.edits), evidence)
