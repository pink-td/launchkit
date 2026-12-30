"""Make a local review print from an existing, versioned rehearsal. Never approves a cut."""

import json, sqlite3, re, sys, shutil
from pathlib import Path
from hub import save, load, digest, sha
from projector import vm, setup, Reader, encode_range, mux, HERE
from choreography import package
from composition import change_bands
from audit import read_metrics
from rhythm import profile
from picture import check_frames


def disputed(report):
    flagged = set()
    for row in report.get("issues", []):
        if not isinstance(row, dict):
            continue
        flagged.update(int(n) for n in re.findall(r"\d+", str(row.get("scene", ""))))
    return flagged


def fetch_version(db, key):
    x = db.execute(
        "select content,parents from versions where hash=?", (key,)
    ).fetchone()
    if not x:
        raise ValueError("missing source revision")
    return json.loads(x[0]), json.loads(x[1])


def linked_input(db,links,name):
    """Walk only parents of the selected version, never current project heads."""
    pending=list(links.values())
    seen=set()
    found=set()
    while pending:
        key=pending.pop()
        if key in seen:
            continue
        seen.add(key)
        row=db.execute("select scope,parents from versions where hash=?",(key,)).fetchone()
        if not row:
            raise ValueError("missing source revision")
        if row[0]==name:
            found.add(key)
        else:
            pending.extend(json.loads(row[1]).values())
    if len(found)>1:
        raise ValueError("ambiguous archived "+name)
    return fetch_version(db,found.pop())[0] if found else {}


def restore_framing(media,p,bands,coverage):
    from framing import study,bind_regions
    from picture import measure_responses
    from projector import join_windows
    for scene in p["scenes"]:
        for event in scene["events"]:
            event["bands"]=bands.get(event["id"],[])
    if "paths" in p:
        p["coverage"]={str(x["id"]):x for x in coverage.get("events",[])}
        join_windows(p,p["paths"])
        p["details"]=study(media,p)
        bind_regions(p)
        measure_responses(media,p)


def review(f, dest):
    dest.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect((f / "ledger.db").as_uri() + "?mode=ro", uri=True)
    assembly = db.execute(
        "select hash from versions where scope='assembly' order by ts desc limit 1"
    ).fetchone()[0]
    a, links = fetch_version(db, assembly)
    p, refs = fetch_version(db, links["cut"])
    if "assets" in refs:
        assets, raw = fetch_version(db, refs["assets"])
        take, _ = fetch_version(db, raw["take"])
    else:
        assets=linked_input(db,links,"assets")
        take=linked_input(db,links,"take")
        if not assets or not take:
            raise ValueError("unbound archived capture")
        known={e["id"]:e for e in assets["events"]}
        for scene in p["scenes"]:
            for event in scene["events"]:
                original=known.get(event["id"])
                if not original or any(event.get(k)!=original.get(k) for k in
                                       ("op","x","y","x2","y2","transitionKey")):
                    raise ValueError("archived cut does not match its capture")
    sound, buses = fetch_version(db, links["soundLock"])
    tag = sound["choose"]
    bus, mix_inputs = fetch_version(db, buses["mix" + tag])
    if "concert" in mix_inputs:
        from phrasing import conform
        if mix_inputs["cut"] != links["cut"]:
            raise ValueError("score and picture use different edits")
        meeting, _ = fetch_version(db, mix_inputs["concert"])
        p = conform(p, meeting)
        p["sync"] = meeting["brief"]["hits"]
        p["treatments"] = meeting["shots"]
        if "blocking" in mix_inputs:
            camera, _ = fetch_version(db, mix_inputs["blocking"])
            p["paths"] = camera["tracks"]
            for scene, treatment in camera.get("treatments", {}).items():
                p["treatments"][int(scene)]["treatment"] = treatment
    text, _ = fetch_version(db, links["typeMap"])
    p.update(
        bpm=bus["bpm"], score=tag, cues=bus["cue"], typeMap=text.get("typeMap", {})
    )
    if not take.get("folder"):
        raise ValueError("no capture in assembly")
    media = f / take["folder"]
    for k, c in [
        ("video.bin", take["raw"]),
        ("time.json", take["events"]),
        ("operation.mp4", take["measure"]["digest"]),
    ]:
        if sha(media / k) != c:
            raise ValueError("capture mismatch")
    score = f / ("master" + tag + ".wav")
    mix = "original"
    archived = f / "tracks" / (bus["hash"] + ".wav")
    if archived.is_file() and sha(archived) == bus["hash"]:
        score = archived
    if not score.exists() or sha(score) != bus["hash"]:
        score = f / a["file"]
        if sha(score) != a["hash"]:
            raise ValueError("no matching audio")
        mix = "archived rehearsal audio"
    audit = load(f / "audit.json")
    objections = set()
    for kind, content, parents in db.execute(
        "select scope,content,parents from versions where scope in ('visualRead','critique')"
    ):
        if json.loads(parents).get("assembly") != assembly:
            continue
        v = json.loads(content)
        if kind == "visualRead":
            objections.update(disputed(v.get("report", {})))
        elif v.get("returnTo") != "none":
            objections.add(v["scene"])
    if audit.get("approval", {}).get("assembly") == assembly:
        objections.update(disputed(audit.get("finalFrameRead", {}).get("report", {})))
    bands = change_bands(media, assets["events"])
    restore_framing(media,p,bands,linked_input(db,links,"coverageMap") if "paths" in p else {})
    srcs = []
    removed = []
    for s in p["scenes"]:
        i = s["id"]
        meta, _ = fetch_version(db, links["scene." + str(i)])
        file = f / (meta["hash"] + ".js")
        js = file.read_text("utf8")
        if digest(js) != meta["hash"]:
            raise ValueError("script mismatch")
        srcs.append(js)
        from picture import apply_caption
        apply_caption(s,text)
        if not s["events"]:
            continue
        # Keep the introduction. Withhold disputed and unsupported result captions.
        if i > 0 and (i in objections or not audit.get("finalFrameRead")):
            removed.append(i)
            s["words"] = ""
    db.close()
    script = package(srcs)
    rd = Reader(media)
    print(
        f.name,
        "review only",
        p["frames"],
        "frames",
        mix,
        "suppressed",
        removed,
        flush=True,
    )
    files = []
    log = []
    try:
        with vm(1400) as v:
            setup(v, dest, p, script)
            for s, js in zip(p["scenes"], srcs):
                from projector import scene_key
                key = scene_key(p,s,js,take.get("raw"))
                out = encode_range(v, rd, dest, p, s["start"], s["end"], key)
                files.append(out)
                log.extend(load(out.with_suffix(".json"))["frames"])
    finally:
        rd.file.close()
    shots = check_frames(p, log)
    if any(item["missing"] for item in shots):
        raise ValueError("missing footage")
    movie = dest / "review.mp4"
    mux(dest, files, score, movie, p["frames"] / 30)
    stats = read_metrics(movie)
    if (
        stats["frames"] != p["frames"]
        or not stats["fullHD"]
        or not stats["fps30"]
        or not -25 < float(stats["lufs"]) < -10
        or float(stats["truePeak"]) >= 0
    ):
        raise ValueError(stats)
    shutil.copyfile(media / "operation.mp4", dest / "operation.mp4")
    save(
        dest / "review.json",
        dict(
            assembly=assembly,
            movie=sha(movie),
            audio=mix,
            source=take["folder"],
            sourceHash=take["raw"],
            stats=stats,
            profile=profile(movie),
            shots=shots,
            captionOmissions=removed,
            release=False,
        ),
    )
    print(f.name, stats["frames"], stats["lufs"], flush=True)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        src = Path(path).resolve()
        review(src, src / "review-print")
