"""Build a local anonymous comparison from existing, independently levelled prints."""
import json
from pathlib import Path
import secrets
import shutil
import subprocess

from projector import FF
from source import load, save, sha


def validate(root):
    data = load(root / "listen.json")
    streams = set()
    levels = []
    if len(data) != 2:
        raise ValueError("need two versions")
    for name, row in data.items():
        if Path(name).name != name or name in (".",".."):
            raise ValueError("invalid revision")
        movie = root / name / "listen.mp4"
        if not movie.resolve().is_relative_to(root.resolve()) or sha(movie) != row["file"]:
            raise ValueError("modified print")
        streams.add(subprocess.check_output([FF, "-v", "error", "-i", str(movie),
                    "-map", "0:v:0", "-c:v", "copy", "-f", "hash", "-"]))
        report = subprocess.run([FF, "-hide_banner", "-i", str(movie), "-vn", "-af",
                    "ebur128=peak=true", "-f", "null", "-"], capture_output=True, check=True)
        import re
        summary = report.stderr.decode("utf8","replace").split("Summary:")[-1]
        loudness, peak = [float(re.search(k+r"\s+(-?\d+\.\d+)", summary)[1])
                          for k in ("I:", "Peak:")]
        if [loudness, peak] != row["levels"] or peak >= 0:
            raise ValueError("level record mismatch or clipping")
        levels.append(loudness)
    if len(streams) != 1 or abs(levels[0]-levels[1]) > .2:
        raise ValueError("picture or listening level changed")
    return data


def build(roots, out):
    if not roots:
        raise ValueError("no listening pairs")
    verified = [(r,validate(r)) for r in roots]
    out.mkdir(parents=True,exist_ok=False)
    key = {}
    playlist = []
    for root,data in verified:
        group = []
        for name, row in data.items():
            token = secrets.token_hex(8)
            target = out / (token + ".mp4")
            shutil.copyfile(root / name / "listen.mp4", target)
            if sha(target) != row["file"]:
                raise ValueError("copy mismatch")
            key[token] = dict(project=root.name,revision=name,sha=row["file"])
            group.append(token)
        secrets.SystemRandom().shuffle(group)
        playlist.append(group)
    save(out.parent / (out.name+"-key.json"), key)
    template = Path(__file__).with_name("listening_review.html").read_text("utf8")
    (out/"index.html").write_text(template.replace("__PAIRS__",json.dumps(playlist)), "utf8")


if __name__ == "__main__":
    import sys
    build([Path(p) for p in sys.argv[2:]],Path(sys.argv[1]))
