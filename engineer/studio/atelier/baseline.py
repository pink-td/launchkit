"""Pin a job's inputs before the first model call. Never follow HEAD on resume."""
import json
import sqlite3
from contextlib import closing
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from source import load, save, sha, safe
import machine


def checked(folder, repo, revision=None):
    archive = folder / "source.zip"
    meta = load(folder / "info.json")
    ref = meta.get("ref", "")
    if (meta.get("repo") != repo or not re.fullmatch("[0-9a-f]{40}", ref)
            or revision not in (None, "HEAD", ref) or meta.get("hash") != sha(archive)):
        raise ValueError("frozen source mismatch")
    with zipfile.ZipFile(archive) as z:
        if z.comment != ref.encode("ascii"):
            raise ValueError("archive revision mismatch")
    return archive


def revision(repo):
    return os.getenv("LK_REV") if os.getenv("LK_REPOSITORY") == repo else None


def policy():
    value = os.getenv("LK_DIRECTION", "legacy")
    if value not in ("legacy", "director"):
        raise ValueError("invalid LK_DIRECTION")
    return value


def runtime():
    here = Path(__file__).resolve().parent
    files = [p for p in here.iterdir() if p.suffix in (".py", ".js")
             and not p.name.startswith(("test_", "check_"))]
    return {p.name: sha(p) for p in sorted(files)}


def freeze(folder, repo, resolve, prompt, model):
    safe(repo)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "baseline"
    ledger = folder / "ledger.db"
    prior = None
    if ledger.exists():
        with closing(sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            prior = db.execute("select v.content from heads h join versions v on h.hash=v.hash "
                               "where h.scope='baseline' and h.state='current'").fetchone()
    if not target.exists():
        if ledger.exists():
            raise ValueError("legacy job: restore with its original engine or start a new revision")
        original = resolve(repo)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            stage = Path(tmp) / "inputs"
            stage.mkdir()
            shutil.copyfile(original, stage / "source.zip")
            meta = load(original.parent / "info.json")
            source = {k: meta[k] for k in ("repo", "ref", "hash", "bytes")}
            save(stage / "info.json", source)
            checked(stage, repo, revision(repo))
            save(stage / "manifest.json", dict(
                schema=1, url="https://github.com/" + repo, source=source, prompt=prompt,
                model=model, image=machine.IMAGE, fps=30, engine=runtime(),
                direction=policy(), aesthetic=1, camera=1, production=1,
                calls=int(os.getenv("LK_CALL_LIMIT", "160")),
                tokens=int(os.getenv("LK_TOKEN_LIMIT", "0"))))
            stage.rename(target)
    manifest = load(target / "manifest.json")
    if prior and json.loads(prior[0]) != manifest:
        raise ValueError("baseline differs from original ledger")
    if (manifest.get("schema") != 1 or manifest.get("fps") != 30
            or manifest.get("source") != load(target / "info.json")
            or manifest.get("url") != "https://github.com/" + repo
            or manifest.get("prompt") != prompt or manifest.get("model") != model
            or manifest.get("direction") not in ("legacy", "director")
            or os.getenv("LK_DIRECTION", manifest["direction"]) != manifest["direction"]
            or manifest.get("engine") != runtime() or manifest.get("image") != machine.IMAGE):
        raise ValueError("changed job inputs: restore frozen configuration or create a new revision")
    return checked(target, repo, revision(repo)), manifest
