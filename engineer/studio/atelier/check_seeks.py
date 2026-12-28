"""Compare exact JPEG bytes and transform logs after seeking into each side of an object handover."""

from projector import setup, samples, vm, Reader, load, sha, save
from pathlib import Path
import hashlib, sys, random


def verify(folder, width=1920):
    m = load(folder / "diagnostic.json")
    p = m["plan"]
    t = m["source"]
    if sha(folder / t["folder"] / "video.bin") != t["raw"]:
        raise ValueError("source digest")
    script = (folder / m["script"]).read_text("utf8")
    anchors = sorted(
        {n for a in p.get("actorTracks", []) for n in (a["start"], a["cut"], a["end"])}
    )
    ids = sorted(
        {
            max(0, min(p["frames"] - 1, i + offset))
            for i in anchors + [s["start"] for s in p["scenes"]]
            for offset in (-2, -1, 0, 1, 2)
        }
    )
    shuffled = list(ids)
    random.Random(827).shuffle(shuffled)
    with vm(1250) as v:
        setup(v, folder, p, script)

        def render(indices):
            rd = Reader(folder / t["folder"])
            try:
                return {
                    meta["i"]: (hashlib.sha256(jpg).hexdigest(), meta)
                    for jpg, meta in samples(v, rd, p, indices, width)
                }
            finally:
                rd.file.close()

        first = render(ids)
        second = render(shuffled)
    missing = [i for i in ids if first[i] != second[i]]
    result = dict(
        movie=m["technical"]["sha"],
        width=width,
        frames=len(ids),
        missing=missing,
        samples=[
            dict(frame=i, jpeg=first[i][0], actors=first[i][1]["objects"]) for i in ids
        ],
    )
    save(folder / "seek-check.json", result)
    print("seeks", len(ids), "mismatched", len(missing))
    if missing:
        raise ValueError("seek dependent frames")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
