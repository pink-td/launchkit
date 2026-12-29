"""Offline T7 comparison of two decoded presentations of the same action."""
import subprocess
from pathlib import Path
from projector import FF, digest, load, save, sha


def compare(control, fixed):
    if not control or len(control) != len(fixed):
        raise ValueError("incomplete comparison")
    matrices = set()
    for offset, (a, b) in enumerate(zip(control, fixed)):
        if (a["i"] != control[0]["i"] + offset or not a["used"] or not b["used"]
                or any(a[k] != b[k] for k in ("i", "time", "media"))):
            raise ValueError("source clock or capture mismatch")
        marks = [m for m in b["marks"] if isinstance(m, dict)]
        if any(not m.get("inside", True) for m in marks):
            raise ValueError("pointer outside")
        views = [m for m in marks if "projection" in m]
        if not views or any(m["frame"] != b["media"] for m in views):
            raise ValueError("missing live projection")
        matrices.add(digest([(m["projection"],m["matrix"],m["crop"]) for m in views]))
    if len(matrices) != 1:
        raise ValueError("camera drift")
    source = len({b["media"] for b in fixed})
    if source < 2:
        raise ValueError("no source motion sample")
    return dict(frames=len(fixed), sourceFrames=source, views=len(views))


def check(folder):
    pair = load(folder / "pair.json")
    traces, sound = [], []
    for name in "AB":
        movie = folder / (name + ".mp4")
        version = pair["versions"][name]
        trace = load(folder / "cache" / (version["trace"] + ".json"))
        rows = trace["frames"]
        if (sha(movie) != version["movie"] or digest(rows) != trace["logHash"]
                or len(rows) != pair["hi"] - pair["lo"] or rows[0]["i"] != pair["lo"]):
            raise ValueError("mismatched pair")
        traces.append(rows)
        sound.append(subprocess.check_output(
            [FF,"-v","error","-i",str(movie),"-map","0:a:0","-f","hash","-"]).decode().strip())
    if sound[0] != sound[1]:
        raise ValueError("audio changed")
    result = dict(compare(*traces), audio=sound[0], pair=sha(folder / "pair.json"))
    save(folder / "verified.json", result)
    return result


if __name__ == "__main__":
    import sys
    for path in sys.argv[1:]:
        print(check(Path(path)))
